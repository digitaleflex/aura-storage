# Environment Configuration

## Principle

Environment-specific values belong in the local `.env`. Keep service topology and security rules versioned in `docker-compose.yml`; do not make security-sensitive ports or network isolation casually configurable.

## Values controlled by `.env`

- `AURA_INSTANCE_ID`: local container name prefix, e.g. `aura-001`.
- `TZ`: container timezone.
- `TRAEFIK_IMAGE`, `SEAWEEDFS_IMAGE`: reviewed image references. The committed
  `docker-compose.override.yml` currently pins Traefik `v3.7.20` for plain
  `docker compose` deployments (the HTTP/3 and QUIC fixes reviewed in 2026-11),
  even if an older `.env` still contains `v3.7.14`.
- `S3_DOMAIN`: public hostname routed to the S3 gateway.
- `ACME_EMAIL`: certificate notifications.
- `AURA_DATA_DIR`: persistent data root. Prefer an absolute path on the intended filesystem.
- `SEAWEED_VOLUME_SIZE_LIMIT_MB`, `SEAWEED_VOLUME_MAX`: SeaweedFS capacity controls.
- `S3_ACCESS_KEY`, `S3_SECRET_KEY`: initial S3 credentials injected into generated local config.

## First setup

```bash
cp .env.example .env
chmod 600 .env
# Edit .env locally; use strong random S3 credentials and real domain/email.
bash ./scripts/bootstrap.sh   # validates .env and generates the dedicated S3_API_* credentials
bash ./scripts/generate-config.sh
chmod 600 config/seaweedfs/s3.json
docker compose config --quiet
```

The generator creates `config/seaweedfs/s3.json` from the tracked example and local environment values. The generated file is ignored by Git. It does not change or erase storage data.

`generate-config.sh` always writes the dedicated `aura-api` identity (`Read`/`Write`/`List`, never `Admin`) and requires both `S3_API_*` values to be present, non-placeholder and distinct from the bootstrap `S3_*` keys. There is no fallback to the bootstrap identity. Review the example's permissions and confirm policy/action syntax for the exact SeaweedFS release.

## Management API configuration

The API container reads its own settings from Compose/environment (see `docker-compose.yml` and `api/config.py`). Secrets (`AURA_API_ADMIN_PASSWORD`, `S3_ACCESS_KEY`/`S3_SECRET_KEY`, `POSTGRES_PASSWORD`, the SSE-S3 key) live only in the local `.env`.

- `AURA_API_ADMIN_USER` / `AURA_API_ADMIN_PASSWORD`: bootstrap administrator, created on first boot with an argon2-hashed password.
- `AURA_API_BACKEND` / `AURA_API_DSN`: catalogue backend; the Compose stack uses PostgreSQL.
- `AURA_DB_POOL_MIN` / `AURA_DB_POOL_MAX` / `AURA_DB_POOL_TIMEOUT` (defaults `2` / `10` / `5` seconds, #325): bounds of the integrated `psycopg_pool` used by the PostgreSQL repository. `min <= max`, both >= 1, timeout > 0 (fail fast at boot otherwise). Metrics are exposed by `Repository.pool_metrics()`; see `docs/POSTGRES-POOL-2026-11-27.md`. All three are passed explicitly by `docker-compose.yml`.
- `AURA_LISTEN_EVENT_RETENTION_DAYS` (default `365`, minimum `1`, #320): retention window for append-only listening events; older rows are pruned when a visitor's stats are projected. Passed explicitly by `docker-compose.yml`.
- `AURA_SEARCH_ENRICHMENT` (default `1`, #321): set to `0` to disable local synonym canonicalisation and fall back to accent-folded keywords; passed explicitly by `docker-compose.yml` so the kill-switch works without a code change.
- `AURA_SESSION_TTL`: human session cookie lifetime in seconds. Default `28800` (8 hours), overridable from `.env`; the expiry is fixed at login and the cookie is HttpOnly, `Secure` and `SameSite=Strict`. Raise it deliberately only for a specific operational need.
- Optional guard rails (sensible defaults in `api/config.py`; uncomment in `.env` to override): `AURA_SESSION_TTL`, `AURA_INTENT_TTL`, `AURA_INTENT_GRACE_SECONDS`, `AURA_MAX_OBJECT_BYTES`, `AURA_COMMIT_CHUNK_BYTES`, `AURA_MAX_PENDING_INTENTS`, `AURA_M2M_RATE_LIMIT`, `AURA_M2M_RATE_WINDOW`, `AURA_LOGIN_RATE_LIMIT`, `AURA_LOGIN_RATE_WINDOW`, and the multipart settings `AURA_MULTIPART_ENABLED` (default `0`), `AURA_MULTIPART_THRESHOLD_BYTES`, `AURA_MULTIPART_PART_BYTES`, `AURA_MULTIPART_MAX_OBJECT_BYTES`, `AURA_MULTIPART_SESSION_TTL` (see `docs/MULTIPART-UPLOAD-PLAN.md`), and the integrity worker settings `AURA_VERIFY_ASYNC_THRESHOLD_BYTES` (default 32 MiB), `AURA_VERIFY_PAUSE_WHILE_UPLOADING` (default `1`: the verifier waits while uploads run) / `AURA_VERIFY_PAUSE_WINDOW_S` (default 300) / `AURA_VERIFY_MAX_STARVATION_S` (default 300: after this wait, one object is verified even if uploads continue), `AURA_VERIFY_WORKER` (`inline` or `off`), `AURA_VERIFY_LEASE_SECONDS`, `AURA_VERIFY_HEARTBEAT_BYTES`, `AURA_VERIFY_MAX_ATTEMPTS`, `AURA_VERIFY_POLL_SECONDS` (see `api/verifier.py`), `AURA_AV_SCAN_CMD` / `AURA_AV_SCAN_TIMEOUT_S` (default 120; the scan runs on the synchronous commit and in the verification worker, see `api/avscan.py`), and master mode `AURA_MASTER_MODE_SECONDS` (default 900) / `AURA_MASTER_BULK_MAX` (default 500).
- `AURA_MULTIPART_MAX_OBJECT_BYTES` is additionally capped by the code at 5,000 operational parts × 5 GiB per part (≈ 24.4 TiB); larger values are clamped at boot because no valid S3 part plan exists (`api/s3.py`, #317).
- `AURA_TRANSFER_HISTORY_RETENTION_DAYS` (default `90`, minimum `1`): retention window for the append-only terminal transfer journal (`transfer_records`, #246). The reconciliation sweep and the admin reconcile route purge rows whose `terminal_at` is older than the cutoff, in bounded batches. This journal is not the source of truth — `objects` remains authoritative — so shortening the window only reduces history, never catalogue data. The journal stores no bucket, object key, signed URL or credential.
- `AURA_TRUSTED_PROXIES`: comma-separated IPs/CIDRs whose `X-Forwarded-For` is trusted when resolving the client IP for the rate limiters. Defaults to loopback plus the three explicit proxy subnets (`172.30.0.0/24`, `172.31.0.0/24`, `172.32.0.0/24`), not the whole RFC1918 space. The API is only reachable through Traefik and nginx; a client-supplied `X-Forwarded-For` is ignored unless the immediate peer is trusted. The API container runs uvicorn with `--no-proxy-headers` so this in-app resolution owns the client IP; do not enable `--forwarded-allow-ips=*`.
- `PUBLIC_DOMAIN`: hostname of the public portal (e.g. `public.aura-storage.eurinhash.com`). Required by Compose; it configures the Traefik router, the OAuth redirect URI and the HTML root guard. Never derived from a client `Host` header. See `docs/PUBLIC-PORTAL.md`.
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`: Google OAuth Web client credentials. Both are required for sign-in; the secret is passed to the API container explicitly and never committed. The authorized redirect URI is `https://<PUBLIC_DOMAIN>/api/public/auth/callback`.
- `AURA_PUBLIC_CONTACT_EMAIL`, `AURA_LEGAL_PUBLISHER`, `AURA_LEGAL_ADDRESS`, `AURA_LEGAL_DIRECTOR`, `AURA_LEGAL_HOST`: content of the portal information pages. `/aide`, `/confidentialite` and `/conditions` are always published; `/mentions-legales` (legal notice, required in France) is published, and linked from the footer, only once `AURA_LEGAL_PUBLISHER` is set. Nothing is invented when a value is missing.
- `GOOGLE_ALLOWED_EMAIL_DOMAINS` (optional): comma-separated e-mail domains admitted to the portal. Empty means every verified Google account.
- `AURA_PUBLIC_SESSION_TTL` (default `604800`, 7 days): lifetime of the separate public session cookie (`aura_public_session`, `HttpOnly`, `Secure`, `SameSite=Lax`).

These are technical safety limits, not billing or subscription policy. API authorization, provisioning, rotation and revocation are documented in `docs/AUTHORIZATION-MATRIX.md`.

## Cross-origin SSO and subscription mirror (portal ↔ audiobook)

The public portal and the audiobook service are separate origins and share no cookie. Sign-in is delegated to the portal through a one-time code exchanged server-to-server; the paid subscription stays authoritative in the audiobook service and is mirrored to the portal by a signed event. Architecture: `docs/PUBLIC-PORTAL.md` and `docs/audiobook/README.md`. Deployment: `docs/runbooks/subscription-sso.md`.

- `AURA_PUBLIC_URL` (audiobook service): origin of the public portal, e.g. `https://<PUBLIC_DOMAIN>`. The SSO start route redirects there. Empty disables SSO on the audiobook side.
- `AURA_SSO_SECRET` (both services, **identical value**): HMAC key for the SSO code exchange. Generate with `openssl rand -hex 32`; never reuse another secret. Empty disables SSO.
- `AURA_SSO_CLIENTS` (portal only): exact allow-list of `client=redirect_uri` pairs separated by commas, e.g. `audiobook=https://<AUDIOBOOK_DOMAIN>/api/v1/auth/sso/callback`. The URI is compared byte for byte (scheme, host, path); no wildcard or prefix match.
- `AURA_SSO_SKEW` (portal only, default `300` seconds): accepted clock difference for the `X-AURA-Timestamp` header of the token exchange. The signature is HMAC-SHA256 over `timestamp + "." + body`, compared in constant time (`X-AURA-Signature`).
- `AURA_SUBSCRIPTION_SYNC_SECRET` (both services, **identical value**): HMAC key for the subscription mirror pushed by the audiobook outbox worker to `POST /api/v1/internal/subscription-entitlements`. Must differ from `AURA_SSO_SECRET`; empty disables both the worker and the route.
- `AURA_SUBSCRIPTION_SYNC_SKEW` (portal only, default `300` seconds): accepted clock difference for the mirror's `X-AURA-Timestamp`.
- `AURA_PUBLIC_SUBSCRIPTION_URL` (portal only, optional): explicit URL of the audiobook subscription space. Empty falls back to `https://<AUDIOBOOK_DOMAIN>/abonnement`; if neither is set, the portal shows no subscription link.
- `AUDIOBOOK_DOMAIN` (portal, and Traefik routing): hostname of the audiobook service, also the default subscription URL.
- `AUDIOBOOK_PUBLIC_BASE_URL` (audiobook service): must be `https://<AUDIOBOOK_DOMAIN>` so the SSO callback URI (`<base>/api/v1/auth/sso/callback`) matches `AURA_SSO_CLIENTS` exactly.

## Audiobook payments (KKiaPay)

The audiobook service reads these variables from the environment (see `audiobook/config.py` and `docker-compose.audiobook.yml`). The official grid lives in `audiobook/commercial.py`; no price is configured here.

- `KKIAPAY_PUBLIC_KEY`, `KKIAPAY_PRIVATE_KEY`, `KKIAPAY_SECRET_KEY`: merchant API keys. All three must be set together; the public key may be sent to the widget, the other two never leave the server.
- `KKIAPAY_WEBHOOK_SECRET`: the hash secret configured in the KKiaPay dashboard. The `x-kkiapay-secret` header is compared in constant time; without it the webhook endpoint is unavailable.
- `KKIAPAY_SANDBOX` (default `1`): `1` uses `api-sandbox.kkiapay.me`, `0` uses `api.kkiapay.me`. Keep sandbox until the merchant account and callback are validated.
- `KKIAPAY_CALLBACK_URL`: optional browser return URL after the widget.
- `KKIAPAY_TIMEOUT_SECONDS` (default `10`): server-side verification timeout.
- `AUDIOBOOK_PAYMENT_ORDER_TTL_SECONDS` (default `1800`): lifetime of a checkout order.

The webhook URL to declare at KKiaPay is `https://<AUDIOBOOK_DOMAIN>/api/v1/payments/kkiapay/webhook`. A payment is never trusted from the webhook payload alone: the service verifies the transaction with the KKiaPay server API, then matches partner id, amount and currency to the stored order before granting a subscription.

`AUDIOBOOK_DOMAIN` names that service (Compose defaults it to `audiobook.<APP_DOMAIN>`). The public portal links to `https://<AUDIOBOOK_DOMAIN>/abonnement` from "Mon abonnement"; `AURA_PUBLIC_SUBSCRIPTION_URL` overrides that link explicitly. When neither is set, the profile card stays purely informative and shows no external link.

`AURA_SUBSCRIPTION_SYNC_SECRET` is the shared secret of the signed subscription mirror: after a verified payment the audiobook service posts the paid period to the portal (`POST /api/v1/internal/subscription-entitlements`, HMAC-SHA256 over `timestamp.body`), and the portal grants its premium capability while that period covers the current time. Generate a long random value and set it on both services; empty disables the mirror (the route answers 503). `AURA_SUBSCRIPTION_SYNC_SKEW` (default `300`) bounds the accepted clock skew. No payment data crosses this channel: e-mail, plan code, status, period end and an idempotent event id only.

## Domain migration

To move from an initial endpoint to a dedicated domain:

1. Create DNS records for the new S3 hostname pointing to the VPS.
2. Set `S3_DOMAIN` in `.env` to the new hostname.
3. Confirm ports 80/443 are reachable and the old endpoint can remain available during migration if desired.
4. Run `docker compose config --quiet` and inspect the rendered configuration locally.
5. Deploy with the reviewed procedure and verify the new HTTPS certificate and authenticated S3 upload/download.
6. Update client endpoint configuration separately where clients currently hard-code the old endpoint.
7. Retire the old DNS name only after client migration and validation.

Changing `S3_DOMAIN` does not automatically update DNS, clients, external firewall rules, or application configuration outside this repository.

## Change classes

Usually environment-only: hostname, ACME email, image reference, data root, instance name, supported capacity settings and credentials.

May require code/config changes: service topology, adding a database/API, changing network boundaries, changing exposed ports, changing SeaweedFS command semantics, adding new application behavior, or altering policy schema.

## Safety

- Never commit `.env` or generated `config/seaweedfs/s3.json`.
- Do not print secrets or the fully rendered Compose configuration into public issues/logs.
- Back up persistent data before upgrades or changing storage paths.
- Changing `AURA_DATA_DIR` points services at a different directory; it does not move existing files. Copy/verify data separately before changing it.
- Rotating S3 credentials requires updating the generated config and any clients using those credentials.


## SSE-S3 at-rest encryption

The pilot config pins SeaweedFS 4.48 because the older 3.80 sample predates the documented SSE-S3 configuration path. Before deploying, review the official SeaweedFS release notes and verify the exact image supports WEED_S3_SSE_KEK. A configured variable is not proof that objects are encrypted.

Generate a key locally using openssl rand -hex 32, store it in WEED_S3_SSE_KEK in .env, and keep a separate protected offline copy. Loss of this key can make SSE-S3 objects unrecoverable. Do not rotate it on an existing data set without a tested migration and restore plan.

After deployment, run bash tests/sse-s3-smoke-test.sh with AWS CLI v2 installed. The test creates a temporary bucket, uploads an AES256 object, checks the returned encryption field, downloads it, verifies SHA-256, then attempts cleanup. Do not import important files unless this test passes.
