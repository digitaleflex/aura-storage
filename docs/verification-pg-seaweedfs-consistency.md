# Procédure de vérification — Cohérence PostgreSQL–SeaweedFS (#585)

**Date :** 2026-12-20
**Statut :** Procédure à exécuter sur VPS réel. Le code de réconciliation existe et est testé unitairement (10/10 reconciler, 6/10 consistency).
**Issue :** #585 (P0 — intégrité et disponibilité des données)

---

## 1. Objectif

Vérifier que la réconciliation entre PostgreSQL et SeaweedFS est idempotente, qu'aucun objet incomplet n'est publié, et qu'aucun objet valide n'est supprimé par erreur. Valider la reprise après crash.

## 2. État actuel du code

### Réconciliation implémentée (`api/lifecycle.py`)

| Fonction | Rôle | Idempotent |
|---|---|---|
| `reconcile_pending` | Expire les intents pending > grace period, supprime les bytes S3 | Oui (CAS version) |
| `reconcile_terminal` | Nettoie les bytes pour les rows terminal (failed/aborted/deleted/expired) | Oui |
| `reconcile_reverse` | Détecte les objets S3 orphelins (pas de row DB) | Oui (dry_run par défaut) |
| `reconcile_revisions` | Nettoie les révisions expirées | Oui |

### Mécanismes de sécurité

- **CAS (Compare-And-Swap)** : `set_status` utilise `expected_version` pour éviter les races
- **État `purging`** : verrou avant suppression S3, empêche un commit concurrent
- **Revert sur échec** : si la suppression S3 échoue, la row repasse à `pending`
- **`resume_purges`** : reprend les purges interrompues après crash

### Tests unitaires

```bash
# Reconciler tests
.venv/bin/python -m pytest tests/test_reconciler.py -q
# Consistency tests
.venv/bin/python -m pytest tests/test_consistency_c01_c10.py -q
```

## 3. Procédure de test sur VPS

### 3.1 Prérequis

- Accès root/sudo sur le VPS
- Accès à la base PostgreSQL (container aura-001-postgres)
- Accès à SeaweedFS (container aura-001-seaweed-filer)
- API AURA en fonctionnement (container aura-001-api)
- Token admin AURA (`AURA_API_ADMIN_PASSWORD`)

### 3.2 Test 1 : Réconciliation idempotente

**Objectif :** Vérifier que la réconciliation peut être exécutée plusieurs fois sans effet secondaire.

```bash
# 1. Capturer l'état initial
docker compose exec postgres psql -U aura -d aura -c "
  SELECT status, count(*) FROM objects GROUP BY status;
"

# 2. Exécuter la réconciliation via l'API admin
curl -s -X POST https://<APP_DOMAIN>/api/v1/admin/reconcile \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  | python3 -m json.tool

# 3. Capturer l'état après 1ère exécution
docker compose exec postgres psql -U aura -d aura -c "
  SELECT status, count(*) FROM objects GROUP BY status;
"

# 4. Ré-exécuter la réconciliation
curl -s -X POST https://<APP_DOMAIN>/api/v1/admin/reconcile \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  | python3 -m json.tool

# 5. Vérifier que les compteurs sont identiques (idempotence)
# Attendu : même nombre d'expired, storage_deletes, storage_failures
```

**Critère de succès :** Les compteurs de la 2ème exécution sont tous à 0 (aucun nouvel objet traité).

### 3.3 Test 2 : Injection de panne — crash avant commit

**Objectif :** Vérifier qu'un crash avant le commit DB ne laisse pas d'objet publié.

```bash
# 1. Créer un upload intent (via API)
# 2. Uploader le fichier vers S3
# 3. Simuler un crash AVANT le commit (kill l'API)
docker compose kill api
# 4. Vérifier que l'objet n'est PAS accessible (status pending, pas ready)
docker compose exec postgres psql -U aura -d aura -c "
  SELECT id, status, object_key FROM objects WHERE status = 'pending' ORDER BY created_at DESC LIMIT 5;
"
# 5. Redémarrer l'API
docker compose up -d api
# 6. Vérifier que la réconciliation expire l'intent
curl -s -X POST https://<APP_DOMAIN>/api/v1/admin/reconcile \
  -H "Authorization: Bearer <admin_token>"
# 7. Vérifier que l'objet est maintenant 'expired' et ses bytes supprimés
```

**Critère de succès :** L'objet passe de `pending` à `expired`, et les bytes S3 sont supprimés.

### 3.4 Test 3 : Injection de panne — crash pendant la suppression

**Objectif :** Vérifier que la reprise après crash ne supprime pas d'objet valide.

```bash
# 1. Créer un objet en état 'deleted' (soft-delete)
# 2. Lancer la réconciliation terminal (nettoie les bytes)
# 3. Simuler un crash PENDANT la suppression (kill l'API mid-operation)
# 4. Vérifier que l'objet est toujours référencé (row pas supprimée)
# 5. Redémarrer et ré-exécuter la réconciliation
# 6. Vérifier que l'objet est purgé correctement
```

**Critère de succès :** Aucun objet valide n'est supprimé. La réconciliation reprend et termine le purge.

### 3.5 Test 4 : Orphelins inverses (reverse reconciliation)

**Objectif :** Détecter les objets S3 sans métadonnée DB.

```bash
# 1. Lister les candidats orphelins (dry_run par défaut)
curl -s -X POST https://<APP_DOMAIN>/api/v1/admin/reconcile/reverse \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  -d '{"dry_run": true}' \
  | python3 -m json.tool

# 2. Vérifier que la liste est cohérente (pas de faux positifs)
# 3. Si des orphelins sont trouvés, les nettoyer avec dry_run=false
```

**Critère de succès :** La liste des orphelins est exacte (pas de faux positifs, pas de faux négatifs).

### 3.6 Test 5 : Reprise après redémarrage

**Objectif :** Vérifier que le système reprend correctement après un redémarrage complet.

```bash
# 1. Créer plusieurs objets dans différents états (pending, ready, deleted)
# 2. Redémarrer tout le stack
docker compose down && docker compose up -d
# 3. Attendre que tous les services soient healthy
docker compose ps
# 4. Exécuter la réconciliation
curl -s -X POST https://<APP_DOMAIN>/api/v1/admin/reconcile \
  -H "Authorization: Bearer <admin_token>"
# 5. Vérifier que tous les objets sont dans un état cohérent
docker compose exec postgres psql -U aura -d aura -c "
  SELECT status, count(*) FROM objects GROUP BY status;
"
```

**Critère de succès :** Tous les objets sont dans un état cohérent (ready, expired, ou deleted). Aucun objet incomplet n'est accessible.

## 4. Rapport de résultats

Pour chaque test, documenter :
- Date et heure d'exécution
- Résultat (succès/échec)
- Compteurs de réconciliation
- État des objets avant/après
- Logs pertinents (sans secrets)

## 5. Références

- `api/lifecycle.py` — réconciliation pending/terminal/reverse/revisions
- `api/reconciler.py` — worker périodique
- `api/storage_reconcile.py` — détection et suppression d'orphelins
- `api/scrubber.py` — scrub d'intégrité
- `tests/test_reconciler.py` — 10 tests unitaires
- `tests/test_consistency_c01_c10.py` — 6 tests de cohérence
- `docs/BACKUP-RESTORE.md` — procédure de backup/restore