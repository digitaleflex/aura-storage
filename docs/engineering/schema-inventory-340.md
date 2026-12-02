# Inventaire schémas Pydantic/HTTP (#340)

> État: inventaire statique du worktree au 2026-12-02.  
> Objectif: prouver la complétude de l'extraction des modèles HTTP/Pydantic par domaine, documenter les validations clés et pointer les tests de validation.

## Périmètre

- Package canonique: `api/schemas/`
- Compatibilité: `api/schemas/__init__.py` ré-exporte les schémas et alias historiques (`ObjectStatus`, `ObjectSort`, `SortOrder`, `TransferStatus`).
- Ancien module monolithique: `api/schemas.py` supprimé (visible dans `git status` comme `D api/schemas.py`).
- Règle: pas d'import FastAPI/DB/S3 dans les schémas; dépendances limitées à Pydantic/types/helpers purs.

## Inventaire par module

| Module | Classes / alias | Rôle | Validations clés | Tests de validation |
|---|---|---|---|---|
| `api/schemas/__init__.py` | ré-exports + `ObjectStatus`, `ObjectSort`, `SortOrder`, `TransferStatus`, `__getattr__` compat | Point d'entrée stable des schémas HTTP | Alias explicites, `__all__` défini | `tests/test_issue340_schemas.py::test_schema_package_exports`, `::test_schema_compat_aliases` |
| `api/schemas/_common.py` | `Uuid4`, `APPLICATION_STATUSES`, `SPACE_STATUSES`, helpers `normalize_slug`, `normalize_tags`, `trim_name`, `validate_folder_name` | Primitives/validateurs partagés | UUID canonique v4 (`ids.canonical`), slug `[a-z0-9-]{2,63}`, tags normalisés/dédupliqués/max 20, noms dossier sans séparateur/control chars | `tests/test_issue340_schemas.py` (tags/slug/folder/share/progress/bookmark), `tests/test_normalizers_serializers_pure.py` |
| `api/schemas/admin.py` | `ApplicationIn`, `SpaceIn`, `ApplicationPatchIn`, `SpacePatchIn`, `SpaceQuotasIn`, `BucketIn`, `BucketPatchIn`, `IdentityIn`, `PartnerSiteIn`, `PartnerSitePatchIn` | Admin registre/applications/espaces/buckets/identités/sites partenaires | Statuts applicatifs/espaces, bornes quotas, contraintes noms/environnements, URL/origine HTTPS pour sites partenaires | `tests/test_issue340_schemas.py` (patch status, partner site HTTPS) ; extension recommandée CI pour quotas/bornes |
| `api/schemas/audio.py` | `AudioClassificationEnqueueIn`, `AudioClassificationEnqueueUnclassifiedIn`, `AudioClassificationReviewIn` | Classification audio bac à sable | `max_length` IDs, bornes `limit`, action littérale `accept|reject`, champs corrigés bornés | `tests/test_issue340_schemas.py` (review action/limits) |
| `api/schemas/auth.py` | `LoginIn`, `MasterModeIn` | Auth humaine | `extra="forbid"`, `username` 1..255, `password` 1..1024 | `tests/test_issue340_schemas.py` (bornes/extra) |
| `api/schemas/collections.py` | `CollectionIn`, `CollectionPatchIn`, `CollectionItemsIn` | Collections/curation | slug normalisé, titre nettoyé non vide, description bornée, `object_ids` UUID max 500 | `tests/test_issue340_schemas.py` (collection title/slug/items) |
| `api/schemas/folders.py` | `FolderIn`, `FolderPatchIn` | Dossiers logiques | nom sans `/` `\` / control chars, parent UUID canonique, patch partiel | `tests/test_issue340_schemas.py` (folder name, patch) |
| `api/schemas/hls.py` | `SubtitleIn` | Sous-titres HLS | `extra="forbid"`, `subtitle_object_id` optionnel | `tests/test_issue340_schemas.py` (extra/shape) |
| `api/schemas/imports.py` | `ImportJobIn`, `ImportJobOut` | Jobs d'import bulk | `total_items` 1..10000, sortie ignore champs inconnus | `tests/test_issue340_schemas.py` (bornes) |
| `api/schemas/maintenance.py` | `BulkIdsIn`, `CoverSelectionIn`, `CoverSearchIn`, `CoverApplyIn`, `EmblematicCoverIn`, `OrphanUploadIn`, `OrphanCleanupIn` | Opérations maintenance/covers/orphelins | IDs min length, limites, `max_length` clés/uploads, `extra="forbid"` | `tests/test_issue340_schemas.py` (limits/extra) |
| `api/schemas/objects.py` | `ReplaceObjectIn`, `ObjectPatchIn`, `TagsIn` | Objets/tags/remplacement | UUID canonique, tags normalisés/dédupliqués/max 20 | `tests/test_issue340_schemas.py` (tags) |
| `api/schemas/portal.py` | `PublicationIn`, `ProgressIn`, `BookmarkIn`, `PlaylistIn`, `PublicProfilePatch` | Publication/progression/favoris/playlists/profil public | slug normalisé, position bornée 0..864000, kind littéral, note <= 200, playlist name 1..80, `extra="forbid"` | `tests/test_issue340_schemas.py` (publication/progress/bookmark) |
| `api/schemas/shares.py` | `ShareIn`, `FolderShareIn` | Liens de partage objet/dossier | `expires_in >= 60`, `max_uses` 1..1_000_000, disposition `attachment|inline` | `tests/test_issue340_schemas.py` (bounds) |
| `api/schemas/transfers.py` | `UploadIntentIn`, `PartUrlsIn`, `DuplicateScanItemIn`, `DuplicateScanIn` | Intents upload/multipart/scan doublons | `extra="forbid"`, taille >= 0, `part_numbers` 1..100, SHA256 hex 64, nom non vide, scan max 5000 | `tests/test_issue340_schemas.py` (upload/parts/duplicate scan) |

## Compatibilité / non-régression

- Les noms de classes historiques exportés par `api.schemas` restent disponibles via `api/schemas/__init__.py`.
- Les alias de type `ObjectStatus`, `ObjectSort`, `SortOrder`, `TransferStatus` sont conservés.
- La compatibilité OpenAPI globale est couverte par `tests/test_openapi_contract.py` (test existant, non ré-exécuté dans cette session sauf mention contraire).
- Les payloads/erreurs doivent rester compatibles; les tests ajoutés ici ciblent la validation Pydantic, pas la CI complète.

## Preuves locales (cette session)

- `python3 -m py_compile` sur les fichiers schémas/tests/docs touchés par ce lot: **OK** (voir rapport final).
- `pytest tests/test_issue340_schemas.py -q`: **exécuté** (voir rapport final).
- Import cycle smoke: `python3 -c "import api.schemas, api.schemas.admin, api.schemas.objects; print('ok')"`: **exécuté** (voir rapport final).

## Limites

- Inventaire statique basé sur le worktree courant; il ne remplace pas une preuve CI complète.
- La présence d'un test de validation ne prouve pas l'absence de régression sur tous les endpoints consommateurs.
- Toute modification de contrainte doit être revue pour impact OpenAPI/client.
