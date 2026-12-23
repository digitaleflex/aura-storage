# Notes et signets — AURA Mind

**Périmètre :** notes personnelles et signets audio d'un auditeur, exposés sous
`/api/v1/me`. Ces données sont privées : elles ne sont jamais visibles d'un
autre auditeur ni publiées dans le catalogue.

## 1. Modèle de données

Migration `0025_notes_bookmarks.sql` :

| Table | Contenu |
|---|---|
| `listening_notes` | `listener_id`, `edition_id`, `chapter_id` optionnel, `position_ms`, `body`, `tags` JSONB |
| `listening_bookmarks` | `listener_id`, `edition_id`, `chapter_id` optionnel, `position_ms`, `label` |

- Suppression logique (`deleted_at`) : le contenu personnel reste récupérable et
  cohérent avec les autres données auditeur.
- `chapter_id` est `ON DELETE SET NULL` ; notes et signets sont supprimés en
  cascade avec l'auditeur ou l'édition.
- Contraintes : `position_ms >= 0`, `body` entre 1 et 10 000 caractères,
  au plus 10 tags, `label` ≤ 200 caractères.

La migration `0026_notes_bookmarks_indexes.sql` aligne les index sur les
requêtes réelles (tri stable) sans toucher aux données :

- notes : `(listener_id, updated_at DESC, id)` partiel `deleted_at IS NULL` ;
- signets : `(listener_id, position_ms, created_at DESC, id)` partiel.

## 2. Isolation et contrôle d'accès

- Toute requête filtre sur `listener_id` issu de la session authentifiée.
  Un identifiant appartenant à un autre auditeur répond exactement comme un
  identifiant inexistant (404 uniforme : `NOTE_NOT_FOUND`,
  `BOOKMARK_NOT_FOUND`).
- `GET/PATCH/DELETE /api/v1/me/{notes,bookmarks}/{id}` ne permettent donc aucun
  IDOR.
- À la création, l'édition doit être réellement accessible à l'auditeur : une
  décision d'accès positive (`decide_access` via le résolveur existant) est
  requise. Une édition inexistante, non publiée, sans droits actifs ou sans
  entitlement renvoie le même 404 uniforme (`EDITION_NOT_FOUND`) : l'endpoint
  ne divulgue pas l'état du catalogue.
- Un chapitre doit appartenir à l'édition (`CHAPTER_EDITION_MISMATCH`, 422).

## 3. API

Préfixe `/api/v1`, authentification auditeur obligatoire.

| Méthode | Chemin | Description |
|---|---|---|
| `POST` | `/me/notes` | Créer une note |
| `GET` | `/me/notes` | Lister : `edition_id`, `q`, `limit` (1–100), `offset` |
| `GET` | `/me/notes/{note_id}` | Lire une note |
| `PATCH` | `/me/notes/{note_id}` | Modifier `position_ms`, `chapter_id`, `body`, `tags` |
| `DELETE` | `/me/notes/{note_id}` | Supprimer (logique) |
| `POST` | `/me/bookmarks` | Créer un signet |
| `GET` | `/me/bookmarks` | Lister : `edition_id`, `q`, `limit`, `offset` |
| `GET` | `/me/bookmarks/{bookmark_id}` | Lire un signet |
| `PATCH` | `/me/bookmarks/{bookmark_id}` | Modifier `position_ms`, `chapter_id`, `label` |
| `DELETE` | `/me/bookmarks/{bookmark_id}` | Supprimer (logique) |

Recherche (`q`) : notes sur le corps **ou les tags**, signets sur le label.
Les caractères `%`, `_` et `\` sont échappés pour une correspondance littérale.
La pagination se fait par `limit`/`offset` ; le tri est stable (identifiant en
dernier critère).

Un `PATCH` vide ne modifie ni `updated_at` ni l'audit : il renvoie l'élément
courant inchangé.

## 4. Quotas

| Ressource | Limite | Code d'erreur |
|---|---|---|
| Notes actives par auditeur | 2 000 | `NOTE_LIMIT_REACHED` (409) |
| Signets actifs par auditeur | 5 000 | `BOOKMARK_LIMIT_REACHED` (409) |

La consommation est atomique : dans une même transaction, un verrou consultatif
`pg_advisory_xact_lock(hashtext(listener_id), namespace)` sérialise les créations
par auditeur, puis le comptage et l'insertion sont exécutés. Deux requêtes
concurrentes ne peuvent donc pas dépasser la limite.

## 5. Audit

Les créations, modifications non vides et suppressions sont journalisées
(`note.created`, `note.updated`, `note.deleted`, `bookmark.*`) avec le
`request_id`. La décision d'accès à l'édition est elle-même auditée par le
résolveur d'accès existant.

## 6. Interface

`audiobook-web/src/features/moments` :

- recherche et filtre par livre exécutés côté serveur (paramètres `q` et
  `edition_id`), avec debounce ;
- chargement incrémental par pages de 50 (`Charger plus de notes`) au lieu
  d'être limité aux 100 premières notes ;
- suppression en deux étapes (confirmation explicite) ;
- messages d'erreur distinguant les codes métier (quota, chapitre incohérent,
  édition inaccessible, élément supprimé) ;
- filtres par livre en `role="group"` avec `aria-pressed` (ce ne sont pas des
  onglets).

## 7. Tests

- `tests/audiobook_service/test_notes.py` : validation des schémas, isolation
  inter-auditeurs (GET/PATCH/DELETE notes et signets), accès refusé, incohérence
  chapitre/édition, quotas, recherche par tag, pagination `offset`, `PATCH` vide.
- Tests PostgreSQL : nécessitent `AUDIOBOOK_TEST_DSN` ; ils sont ignorés sans
  cette variable.
- Web : `audiobook-web/src/features/moments/__tests__/MomentsScreen.test.tsx`
  et `audiobook-web/src/services/__tests__/moments.test.ts`.
