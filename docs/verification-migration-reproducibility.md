# Procédure de vérification — Reproductibilité des migrations PostgreSQL (#587)

**Date :** 2026-12-20
**Statut :** Procédure à exécuter sur VPS réel. Un problème de données a été détecté (voir §3).
**Issue :** #587 (P1 — reproductibilité des migrations et stratégie de rollback)

---

## 1. Objectif

Vérifier que les migrations PostgreSQL sont reproductibles : exécuter les migrations sur une base vierge doit produire le même schéma et les mêmes données de seed que la base de production. Documenter la procédure de rollback.

## 2. État actuel

### Migrations

Le schéma est géré par `api/migrations.py` (monolithe) et `audiobook/migrations/*.sql` (audiobook). Les migrations sont appliquées au démarrage de l'API (`db.init_schema()`).

### Problème détecté sur le VPS

La base de production (`aura`) ne passe pas `test_pg_parity.py` :

```
TypeError: 'NoneType' object is not subscriptable
  bucket = repo.get_default_bucket(space_id)["name"]
```

**Cause :** Le space `default` (id `65e5748b`) n'a pas de bucket avec `is_default = 1`. Le bucket `aura` (is_default=1) est attaché à l'espace `Espace_init` (id `8114dd82`), pas au space `default`.

Cela indique que la base a été modifiée manuellement ou par une ancienne version des migrations.

### Données actuelles

| Table | État |
|---|---|
| applications | 1 row : `aura` |
| spaces | 4 rows : `Espace_init`, `default`, `lesaint-backup`, `audiobook` |
| buckets | 4 rows : `aura` (default, Espace_init), `lesaint-backup-2026` (default, lesaint-backup), `musiques` (non-default, Espace_init), `aura-audiobook-prod` (default, audiobook) |
| **Problème** | Le space `default` n'a pas de bucket par défaut |

## 3. Procédure de test sur VPS

### 3.1 Test 1 : Reproductibilité sur base vierge

**Objectif :** Créer une base vide et vérifier que les migrations produisent le même schéma.

```bash
# 1. Créer une base de test vierge
docker compose exec postgres psql -U aura -c "CREATE DATABASE aura_test_migration;"

# 2. Lancer l'API avec la base de test (sans données)
AURA_API_DB="postgresql://aura:<password>@postgres:5432/aura_test_migration" \
  docker compose run --rm api python -c "
from api.db_pg import Repository
repo = Repository('postgresql://aura:<password>@postgres:5432/aura_test_migration')
print('Schema initialized')
app_id, space_id = repo.default_scope()
print(f'Application: {app_id}')
print(f'Space: {space_id}')
bucket = repo.get_default_bucket(space_id)
print(f'Default bucket: {bucket}')
"

# 3. Vérifier que le schéma est identique
docker compose exec postgres pg_dump -U aura -s aura_test_migration > /tmp/schema_test.sql
docker compose exec postgres pg_dump -U aura -s aura > /tmp/schema_prod.sql
diff /tmp/schema_test.sql /tmp/schema_prod.sql | head -50

# 4. Nettoyer
docker compose exec postgres psql -U aura -c "DROP DATABASE aura_test_migration;"
```

**Critère de succès :** Le diff est vide (ou ne contient que des différences de timestamps/ids).

### 3.2 Test 2 : Vérification des seeds

**Objectif :** Vérifier que les migrations seed les données attendues.

```bash
# Sur la base de test vierge, vérifier :
docker compose exec postgres psql -U aura -d aura_test_migration -c "
  SELECT 'applications' as table_name, count(*) FROM applications
  UNION ALL
  SELECT 'spaces', count(*) FROM spaces
  UNION ALL
  SELECT 'buckets (default)', count(*) FROM buckets WHERE is_default = 1;
"
```

**Attendu :**
- 1 application (`aura`)
- 1 space (`default`)
- 1 bucket par défaut (`aura`, pour le space `default`)

### 3.3 Test 3 : Stratégie de rollback

**Objectif :** Vérifier qu'un rollback de migration est possible.

```bash
# 1. Sauvegarder la base actuelle
docker compose exec postgres pg_dump -U aura aura > /tmp/aura_backup_$(date +%Y%m%d).sql

# 2. Appliquer une migration de test (ajout d'une colonne)
docker compose exec postgres psql -U aura -d aura -c "
  ALTER TABLE objects ADD COLUMN IF NOT EXISTS test_rollback_col TEXT;
"

# 3. Vérifier que la colonne existe
docker compose exec postgres psql -U aura -d aura -c "
  SELECT column_name FROM information_schema.columns WHERE table_name = 'objects' AND column_name = 'test_rollback_col';
"

# 4. Rollback : supprimer la colonne
docker compose exec postgres psql -U aura -d aura -c "
  ALTER TABLE objects DROP COLUMN IF EXISTS test_rollback_col;
"

# 5. Vérifier que la colonne n'existe plus
docker compose exec postgres psql -U aura -d aura -c "
  SELECT column_name FROM information_schema.columns WHERE table_name = 'objects' AND column_name = 'test_rollback_col';
"
```

**Critère de succès :** Le rollback restaure l'état précédent sans perte de données.

### 3.4 Test 4 : Réparation de la base de production

**Objectif :** Corriger le problème du bucket manquant pour le space `default`.

```bash
# 1. Vérifier l'état actuel
docker compose exec postgres psql -U aura -d aura -c "
  SELECT s.id, s.name, b.name as bucket_name, b.is_default
  FROM spaces s
  LEFT JOIN buckets b ON b.space_id = s.id AND b.is_default = 1
  WHERE s.name = 'default';
"

# 2. Si le bucket est manquant, le créer
docker compose exec postgres psql -U aura -d aura -c "
  INSERT INTO buckets (id, space_id, name, is_default, created_at)
  SELECT gen_random_uuid(), s.id, 'aura', 1, EXTRACT(EPOCH FROM NOW())::bigint
  FROM spaces s
  WHERE s.name = 'default'
    AND NOT EXISTS (SELECT 1 FROM buckets b WHERE b.space_id = s.id AND b.is_default = 1);
"

# 3. Vérifier
docker compose exec postgres psql -U aura -d aura -c "
  SELECT s.id, s.name, b.name as bucket_name, b.is_default
  FROM spaces s
  LEFT JOIN buckets b ON b.space_id = s.id AND b.is_default = 1
  WHERE s.name = 'default';
"
```

**Critère de succès :** Le space `default` a maintenant un bucket par défaut nommé `aura`.

### 3.5 Test 5 : Vérification PG parity après réparation

```bash
# Ré-exécuter le test de parité
AURA_TEST_PG_DSN="postgresql://aura:<password>@172.32.0.2:5432/aura" \
  .venv/bin/python -m pytest tests/test_pg_parity.py -q
```

**Critère de succès :** Le test passe (0 échecs).

## 4. Rapport de résultats

Pour chaque test, documenter :
- Date et heure d'exécution
- Résultat (succès/échec)
- Diff du schéma (Test 1)
- État des seeds (Test 2)
- Résultat du rollback (Test 3)
- État après réparation (Test 4)
- Résultat du test de parité (Test 5)

## 5. Références

- `api/migrations.py` — migrations monolithe (seeds application, space, bucket)
- `api/db_pg.py` — repository PostgreSQL
- `tests/test_pg_parity.py` — test de parité
- `tests/test_pg_pool.py` — test du pool de connexions
- `tests/test_repository_parity.py` — test de parité repository
- `docs/BACKUP-RESTORE.md` — procédure de backup/restore