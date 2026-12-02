# Normalizers / Serializers — propriété et périmètre (#341)

> État: note de clarification statique (worktree 2026-12-02). Ne constitue pas une preuve CI complète.

## Objectif

Rendre explicite la propriété des fonctions de normalisation/validation/sérialisation afin d'éviter un module "utils" fourre-tout et de sécuriser la refactorisation.

## Carte de propriété

| Zone | Propriétaire | Responsabilité | Règles |
|---|---|---|---|
| `api/normalizers.py` | Domaine transversal HTTP/entrée (pur) | Normalisation pure réutilisable: `as_dict`, `clean_display_name`, `normalize_public_slug`, `normalize_tags`, `query_tags` | Fonctions pures, sans FastAPI/repo/IO. Pas de logique métier avec effets. Toute nouvelle règle métier spécifique doit aller dans le domaine propriétaire. |
| `api/serializers.py` | Domaine transversal API/public projections (pur) | Projections API-safe: `folder_public`, `application_public`, `space_public`, `bucket_public`, `object_public`, `transfer_public`, `collection_admin_public` | Ne jamais exposer secrets/coordonnées internes (`bucket`, `object_key`, clés thumbnail, URLs signées, tokens). Sorties stables et testées. |
| `api/schemas/_common.py` | Schémas HTTP / validation entrée | Helpers Pydantic de validation (`normalize_slug`, `normalize_tags`, `validate_folder_name`, `Uuid4`) | Validation HTTP au bord; messages/contraintes compatibles. Peut partager la règle avec normalizers, mais la source de vérité doit être explicite. |
| `api/schemas/*.py` | Domaine du schéma | Modèles d'entrée/sortie et validateurs de champ | Pas d'accès DB/S3/réseau. Contraintes déclaratives proches du contrat HTTP. |
| `api/usecases/*` / `api/routes_*` / modules domaine | Domaine métier | Règles métier, orchestration, sérialisation spécifique au flux quand nécessaire | Ne pas réintroduire normalisation ad hoc divergente; réutiliser helper pur ou déplacer dans le module domaine propriétaire. |

## Invariants

- **Pureté**: normalizers/serializers testés ici ne font pas d'IO.
- **Stabilité**: signatures et formes de sortie conservées sauf migration explicite.
- **Sécurité**: les projections publiques/admin ne fuient pas de coordonnées de stockage ou secrets.
- **Anti-fourre-tout**: avant d'ajouter une fonction dans `api/normalizers.py` ou `api/serializers.py`, vérifier si elle appartient à un domaine métier/schéma/usecase spécifique.

## Preuves locales

- `tests/test_normalizers_serializers_pure.py`: tests purs ajoutés (exécutés dans cette session, voir rapport final).
- `python3 -m py_compile api/normalizers.py api/serializers.py tests/test_normalizers_serializers_pure.py`: OK.
