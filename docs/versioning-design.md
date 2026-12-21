# Conception — Versioning des objets (#603)

**Date :** 2026-12-21
**Statut :** Proposition de conception. Nécessite validation avant implémentation.
**Issue :** #603

---

## 1. Contexte

AURA Storage gère des objets (fichiers) avec un identifiant unique (`oid`). Chaque objet a une version logique (champ `version` dans la table `objects`). Actuellement, la mise à jour d'un objet écrase la version précédente (pas de versioning).

## 2. Objectif

Permettre de conserver plusieurs versions d'un objet et de restaurer une version antérieure, sans confondre avec l'immutabilité WORM (#143).

## 3. Modèle proposé

### 3.1 Relation objet logique / versions physiques

```
objects (logique)
├── id (oid) — identifiant stable
├── display_name
├── content_type
├── current_version_id — pointeur vers la version active
├── version — compteur incrémental
└── ...

object_versions (physique)
├── id (version_id) — UUID
├── object_id (FK → objects.id)
├── version_number (1, 2, 3, ...)
├── object_key (clé S3 de cette version)
├── size_bytes
├── checksum (SHA-256)
├── content_type
├── created_at
├── created_by (user_id)
├── is_delete_marker (bool)
└── metadata (JSON)
```

### 3.2 Opérations

| Opération | Comportement |
|---|---|
| **Upload nouvelle version** | Crée une nouvelle row dans `object_versions`, incrémente `objects.version`, met à jour `current_version_id` |
| **Lecture** | Lit la version active (`current_version_id`) par défaut, ou une version spécifique via `?version_id=` |
| **Restauration** | Crée une nouvelle version pointant vers l'ancienne clé S3 (copy-on-write), incrémente le compteur |
| **Suppression** | Crée un delete marker (version avec `is_delete_marker=true`), ne supprime pas les bytes |
| **Purge** | Supprime physiquement les versions et leurs bytes selon la rétention |
| **Listing** | Liste toutes les versions d'un objet avec métadonnées |

### 3.3 Compatibilité S3

L'API S3 native supporte le versioning (`VersionId`, `DeleteMarker`). SeaweedFS supporte le versioning S3. On peut soit :
- **Option A** : Utiliser le versioning natif S3 (SeaweedFS gère les versions)
- **Option B** : Gérer le versioning côté AURA (table `object_versions` + clés S3 distinctes)

**Recommandation : Option B** pour garder le contrôle et l'audit, tout en restant compatible avec l'API S3 (retourner `VersionId` dans les réponses).

### 3.4 Quotas et rétention

- Chaque version compte dans le quota de stockage
- Rétention configurable : garder N dernières versions, ou toutes pendant X jours
- Purge automatique des versions expirées (via lifecycle rules #604)

### 3.5 Isolation et audit

- `object_versions` hérite de l'isolation tenant de `objects`
- Chaque opération (upload version, restore, delete) est audité
- Les versions sont liées à l'utilisateur qui les a créées

## 4. Coûts de stockage

- Chaque version = un objet S3 distinct = coût de stockage additionnel
- Estimation : N versions × taille moyenne × coût S3/Go
- Recommandation : limiter à 10 versions par objet par défaut, configurable

## 5. Plan d'implémentation

1. Migration : table `object_versions`, colonne `current_version_id` sur `objects`
2. Repository : CRUD versions, listing, restauration
3. Routes : `GET /objects/{oid}/versions`, `POST /objects/{oid}/versions/{vid}/restore`
4. Intégration avec lifecycle rules (purge des versions expirées)
5. Tests : upload multiple versions, lecture, restauration, suppression, concurrence

## 6. Références

- Issue #603
- Issue #143 (Object Lock/WORM — distinct)
- Issue #585 (cohérence PG–SeaweedFS)
- EPIC Backup (#595)