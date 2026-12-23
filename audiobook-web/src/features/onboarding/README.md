# Onboarding Audiobooks

This folder implements the short, skippable onboarding flow described in
`docs/audiobook/12-agent-implementation-guide.md` (section 6). Everything here
uses the existing Audiobooks API; no endpoint or payload is invented.

## Real data only

- `screens/RecommendationsScreen.tsx` calls the real explainable feed through
  `src/services/recommendations.ts`.
- When the feed fails (for example an anonymous visitor: `GET
  /api/v1/me/recommendations` requires a listener session) or returns no item,
  the screen falls back to the **public catalogue** (`GET /api/v1/catalog` and
  `GET /api/v1/catalog/{edition_id}`) and labels it explicitly as
  `Sélection éditoriale AURA`. Editorial content is never presented as
  personalised.
- No mock book list is kept in this feature.

## Preview: known backend limitation

`GET /api/v1/access/{edition_id}?action=preview` and
`POST /api/v1/playback/editions/{edition_id}/tracks/{track_id}/url` both depend
on `get_principal` (`audiobook/deps.py`), which rejects requests without a
listener session. **There is no anonymous preview endpoint.** The backend can
expose a preview action in the access policy, but it still requires an
authenticated listener.

The safe implementation in `lib/preview.ts` is therefore:

1. read the public catalogue to find a ready track;
2. request the preview access decision;
3. only after an explicit `allowed: true`, request the short-lived track URL;
4. map `401` to an explicit "sign in" state, a denied decision to its
   `reason_code`, and an expired URL to a reload state.

When the session is missing, the UI says so. It never plays a fabricated or
public-storage URL.

## Account migration

`lib/migration.ts` attaches local choices with existing contracts:

- saved discoveries -> `POST /api/v1/library` (work id resolved from the public
  catalogue, existing `source: "manual"`);
- interests -> `PUT /api/v1/me/preferences`, merged into the current
  `preferred_category_slugs` after matching real categories from
  `GET /api/v1/categories`.

The chosen intention (Discover/Learn/Relax/Night) has no backend field yet, so
it is reported as `notMigrated` in the result rather than being written into an
unrelated field.

State-changing calls echo the readable `audiobook_csrf` cookie in
`X-CSRF-Token` (double-submit CSRF, see `audiobook/auth.py`). The cookie name is
the documented default; a deployment that renames it gets a normal
`403 CSRF_INVALID`, which the UI reports.
