# Audit des routes API réelles (réconciliation docs/OpenAPI)

> Généré le 2026-12-17T23:15:24Z par `scripts/regenerate-doc-metrics.py`. Ne pas modifier à la main : relancer le script.

Source : 197 routes du service api détectées par AST dans `api/routes_*.py` + `api/main.py` (hors `/docs`, `/redoc`, `/openapi.json` gérés par FastAPI). La parité du sous-ensemble documenté `/api/v1` avec `docs/openapi.yaml` est vérifiée par `tests/test_openapi_contract.py`. Inventaire complet api + audiobook : section 8 de la sortie Markdown de `scripts/audit_backend.py`. Les routes du service `audiobook` sont exclues de ce document (service séparé).

## administration

- `GET /api/v1/admin/access/balance`
- `GET /api/v1/admin/access/books`
- `POST /api/v1/admin/access/books/bulk`
- `PATCH /api/v1/admin/access/books/{oid}`
- `GET /api/v1/admin/access/settings`
- `PUT /api/v1/admin/access/settings`
- `GET /api/v1/admin/applications`
- `POST /api/v1/admin/applications`
- `GET /api/v1/admin/applications/{aid}`
- `PATCH /api/v1/admin/applications/{aid}`
- `GET /api/v1/admin/audit`
- `POST /api/v1/admin/audit/prune`
- `GET /api/v1/admin/buckets`
- `PATCH /api/v1/admin/buckets/{bid}`
- `GET /api/v1/admin/cover-candidates`
- `POST /api/v1/admin/covers/apply`
- `POST /api/v1/admin/covers/generated`
- `POST /api/v1/admin/covers/search`
- `POST /api/v1/admin/covers/select`
- `GET /api/v1/admin/health`
- `GET /api/v1/admin/identities`
- `POST /api/v1/admin/identities`
- `POST /api/v1/admin/identities/{iid}/revoke`
- `POST /api/v1/admin/identities/{iid}/rotate`
- `GET /api/v1/admin/integrity`
- `POST /api/v1/admin/integrity/scrub`
- `PUT /api/v1/admin/objects/{oid}/emblematic-cover`
- `POST /api/v1/admin/objects/{oid}/reverify`
- `GET /api/v1/admin/orphans`
- `GET /api/v1/admin/partner-sites`
- `POST /api/v1/admin/partner-sites`
- `DELETE /api/v1/admin/partner-sites/{pid}`
- `PATCH /api/v1/admin/partner-sites/{pid}`
- `GET /api/v1/admin/portal-stats`
- `POST /api/v1/admin/reconcile`
- `POST /api/v1/admin/reconcile-reverse`
- `POST /api/v1/admin/reconcile-terminal`
- `GET /api/v1/admin/spaces`
- `POST /api/v1/admin/spaces`
- `GET /api/v1/admin/spaces/{sid}`
- `PATCH /api/v1/admin/spaces/{sid}`
- `POST /api/v1/admin/spaces/{sid}/buckets`
- `PUT /api/v1/admin/spaces/{sid}/quotas`
- `GET /api/v1/admin/stats`
- `GET /api/v1/admin/storage-orphans`
- `POST /api/v1/admin/storage-orphans/cleanup`
- `GET /api/v1/admin/usage`
- `DELETE /api/v1/me/master-mode`
- `POST /api/v1/me/master-mode`

## authentification console

- `POST /api/v1/login`
- `POST /api/v1/logout`
- `GET /api/v1/me`

## autre

- `POST /api/v1/internal/subscription-entitlements`

## classifications audio

- `GET /api/v1/audio-classifications`
- `POST /api/v1/audio-classifications/enqueue`
- `POST /api/v1/audio-classifications/enqueue-unclassified`
- `GET /api/v1/audio-classifications/feedback`
- `GET /api/v1/audio-classifications/{jid}`
- `POST /api/v1/audio-classifications/{jid}/review`

## collections

- `GET /api/v1/collections`
- `POST /api/v1/collections`
- `DELETE /api/v1/collections/{cid}`
- `GET /api/v1/collections/{cid}`
- `PATCH /api/v1/collections/{cid}`
- `PUT /api/v1/collections/{cid}/items`

## dossiers

- `GET /api/v1/folders`
- `POST /api/v1/folders`
- `DELETE /api/v1/folders/{fid}`
- `GET /api/v1/folders/{fid}`
- `PATCH /api/v1/folders/{fid}`
- `POST /api/v1/folders/{fid}/share`
- `GET /api/v1/folders/{fid}/shares`
- `DELETE /api/v1/folders/{fid}/shares/{sid}`

## import et révisions

- `GET /api/v1/import-jobs`
- `POST /api/v1/import-jobs`
- `POST /api/v1/import-jobs/{jid}/cancel`
- `GET /api/v1/objects/{oid}/revisions`
- `DELETE /api/v1/objects/{oid}/revisions/{rid}`
- `GET /api/v1/objects/{oid}/revisions/{rid}`
- `GET /api/v1/objects/{oid}/revisions/{rid}/download-intent`
- `DELETE /api/v1/objects/{oid}/revisions/{rid}/keep-forever`
- `PUT /api/v1/objects/{oid}/revisions/{rid}/keep-forever`
- `POST /api/v1/objects/{oid}/revisions/{rid}/restore`

## médias publics (/m /d /a /hls /covers)

- `GET /a/{token}`
- `GET /covers/{oid}.jpg`
- `GET /d/{slug}`
- `GET /hls/{slug}.m3u8`
- `GET /hls/{slug}/{segment}`
- `GET /m/{slug}`
- `GET /m/{slug}/subtitles.vtt`

## objets (catalogue, médias, corbeille)

- `GET /api/v1/objects`
- `POST /api/v1/objects/bulk-purge`
- `POST /api/v1/objects/duplicate-scan`
- `GET /api/v1/objects/tags`
- `POST /api/v1/objects/trash/empty`
- `DELETE /api/v1/objects/{oid}`
- `GET /api/v1/objects/{oid}`
- `PATCH /api/v1/objects/{oid}`
- `GET /api/v1/objects/{oid}/analytics`
- `POST /api/v1/objects/{oid}/download-intent`
- `POST /api/v1/objects/{oid}/hls`
- `GET /api/v1/objects/{oid}/hls/index.m3u8`
- `GET /api/v1/objects/{oid}/hls/status`
- `GET /api/v1/objects/{oid}/hls/{segment}`
- `POST /api/v1/objects/{oid}/preview-intent`
- `GET /api/v1/objects/{oid}/thumbnails.vtt`
- `GET /api/v1/objects/{oid}/thumbnails.webp`
- `DELETE /api/v1/objects/{oid}/public-access`
- `POST /api/v1/objects/{oid}/public-access`
- `PUT /api/v1/objects/{oid}/publication`
- `POST /api/v1/objects/{oid}/purge`
- `POST /api/v1/objects/{oid}/replace`
- `POST /api/v1/objects/{oid}/replace-intents`
- `POST /api/v1/objects/{oid}/restore`
- `PUT /api/v1/objects/{oid}/subtitle`
- `PUT /api/v1/objects/{oid}/tags`
- `GET /api/v1/objects/{oid}/thumbnail`

## partages (objets et dossiers)

- `POST /api/v1/objects/{oid}/share`
- `GET /api/v1/objects/{oid}/shares`
- `DELETE /api/v1/objects/{oid}/shares/{sid}`
- `GET /f/{token}`
- `GET /f/{token}/o/{oid}`
- `GET /p/{slug}.json`
- `GET /s/{token}`

## portail public

- `GET /`
- `GET /api/public/auth/callback`
- `POST /api/public/auth/email`
- `POST /api/public/auth/email/confirm`
- `GET /api/public/auth/google`
- `GET /api/public/bookmarks`
- `POST /api/public/bookmarks`
- `DELETE /api/public/bookmarks/{bookmark_id}`
- `PATCH /api/public/bookmarks/{bookmark_id}`
- `POST /api/public/bookmarks/{bookmark_id}/delete`
- `POST /api/public/bookmarks/{bookmark_id}/note`
- `DELETE /api/public/favorites/{oid}`
- `PUT /api/public/favorites/{oid}`
- `POST /api/public/favorites/{oid}/remove`
- `GET /api/public/library`
- `POST /api/public/logout`
- `DELETE /api/public/me`
- `GET /api/public/me`
- `PATCH /api/public/me`
- `GET /api/public/me/dashboard`
- `PUT /api/public/me/goal`
- `GET /api/public/payments/config`
- `POST /api/public/payments/kkiapay/webhook`
- `GET /api/public/payments/orders/{order_id}`
- `POST /api/public/payments/orders/{order_id}/confirm`
- `GET /api/public/plans`
- `GET /api/public/playlists`
- `POST /api/public/playlists`
- `POST /api/public/playlists/create`
- `DELETE /api/public/playlists/{pid}`
- `PATCH /api/public/playlists/{pid}`
- `POST /api/public/playlists/{pid}/delete`
- `GET /api/public/playlists/{pid}/items`
- `DELETE /api/public/playlists/{pid}/items/{oid}`
- `PUT /api/public/playlists/{pid}/items/{oid}`
- `POST /api/public/playlists/{pid}/items/{oid}/move`
- `PUT /api/public/playlists/{pid}/order`
- `POST /api/public/playlists/{pid}/rename`
- `GET /api/public/progress`
- `POST /api/public/progress`
- `POST /api/public/progress/{oid}/dismiss`
- `POST /api/public/progress/{oid}/finish`
- `POST /api/public/progress/{oid}/restart`
- `POST /api/public/progress/{oid}/undismiss`
- `POST /api/public/progress/{oid}/unfinish`
- `GET /api/public/search/suggest`
- `GET /api/public/stats`
- `POST /api/public/subscriptions/checkout`
- `GET /api/public/subscriptions/me`
- `GET /bibliotheque`
- `GET /connexion/lien`
- `GET /extrait/{oid}`
- `GET /hors-ligne`
- `GET /livre/{oid}`
- `GET /portal-assets/{name}`
- `GET /profil`
- `POST /profil`
- `GET /profil/abonnement`
- `POST /profil/objectif`
- `POST /profil/supprimer`
- `GET /robots.txt`
- `GET /sitemap.xml`
- `GET /sw.js`

## santé et diagnostic

- `GET /api/v1/diag/download`
- `GET /api/v1/diag/ping`
- `POST /api/v1/diag/upload`
- `GET /health/live`
- `GET /health/ready`

## transferts

- `POST /api/v1/objects/upload-intents`
- `POST /api/v1/objects/{oid}/abort`
- `POST /api/v1/objects/{oid}/commit`
- `GET /api/v1/objects/{oid}/multipart`
- `POST /api/v1/objects/{oid}/multipart/parts`
- `GET /api/v1/transfers`
- `GET /api/v1/transfers/{tid}`
