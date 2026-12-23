"""Additive schema migrations shared by the SQLite (dev/test) and PostgreSQL
(pilot) catalogue backends (#35, #38).

Design rules:
- **Additive only.** New tables live in ``schema.sql`` (CREATE TABLE IF NOT
  EXISTS). New columns are added here only when missing, so an existing
  catalogue keeps every row.
- **Idempotent.** Safe to run on every process start; a version row is recorded
  in ``schema_migrations``.
- **One documented exception.** ``_canonicalize_legacy_ids`` rewrites the three
  fixed ``0000…0001/2/3`` seed rows (application/space/bucket) to fresh UUID v4
  values and repoints their foreign keys. That is a deliberate one-time data
  migration, not an additive column change: see ``docs/DATA-MODEL.md`` and the
  identifier rule in ``api/ids.py``. It only ever touches those exact, known ids
  and is skipped once they are gone, so it stays idempotent.
- **Rollback.** Column additions add nothing the previous release reads, so the
  documented rollback for a bad release is "redeploy the previous image/volume".
  A restore-from-backup path is described in ``docs/BACKUP-RESTORE.md``.

Seeding creates the default application/space/bucket and backfills any legacy
user/object rows created before #35 so that current behaviour is preserved.
"""
import time

from . import ids

# Seed identity, resolved by name so the default rows carry a generated UUID v4
# instead of a fixed sentinel. Never used to derive an id.
DEFAULT_APPLICATION_NAME = "aura"
DEFAULT_SPACE_NAME = "default"
DEFAULT_ENVIRONMENT = "prod"
DEFAULT_BUCKET_NAME = "aura"

# Fixed ids written by releases before identifiers were canonicalized. Only ever
# read to detect and rewrite those rows; never inserted.
LEGACY_APPLICATION_ID = "00000000-0000-0000-0000-000000000001"
LEGACY_SPACE_ID = "00000000-0000-0000-0000-000000000002"
LEGACY_BUCKET_ID = "00000000-0000-0000-0000-000000000003"

SCHEMA_VERSION = "0036_discovery_feedback"

# (table, column, declaration) added only if absent. A constant DEFAULT is
# allowed by both engines on ADD COLUMN, so existing rows are filled with the
# default and new inserts keep working even before the backfill runs.
ADDED_COLUMNS = {
    # Mon écoute (#440): explicit finished/dismissed state on top of position.
    "listen_progress": [
        ("finished_at", "INTEGER"),
        ("dismissed_at", "INTEGER"),
        # Cross-device resume (#506): the client timestamp decides which
        # position wins, the device family only feeds the resume banner.
        ("client_ts", "INTEGER"),
        ("device", "TEXT"),
    ],
    "users": [
        ("role", "TEXT"),
        ("application_id", "TEXT"),
        ("space_id", "TEXT"),
        # Google OAuth public portal. Only the stable provider subject is
        # required to recognize a returning user; no Google token is stored.
        ("oauth_provider", "TEXT"),
        ("oauth_sub", "TEXT"),
        ("email", "TEXT"),
        # Public portal profile: user-chosen display name (editable in UI).
        ("display_name", "TEXT DEFAULT ''"),
        # Product plan: "free" (excerpt only) or "premium" (full listening and
        # offline downloads). Missing/NULL is treated as "free" everywhere.
        ("plan", "TEXT DEFAULT 'free'"),
        # Longest weekly listening streak ever reached (#443): remembered so
        # the record survives the 365-day event retention.
        ("best_week_streak", "INTEGER NOT NULL DEFAULT 0"),
        # Listener preferences (voluntary, editable in "Mon compte"): comma
        # separated facet slugs and a duration band. Fed to the recommendation
        # scoring; NULL/empty means "no preference expressed".
        ("pref_languages", "TEXT DEFAULT ''"),
        ("pref_categories", "TEXT DEFAULT ''"),
        ("pref_duration", "TEXT DEFAULT ''"),
        # Optional profile tastes (#549 follow-up): country, catalogue themes,
        # occupation sector and gender. All validated vocabularies, all
        # erasable by the listener.
        ("pref_country", "TEXT DEFAULT ''"),
        ("pref_book_styles", "TEXT DEFAULT ''"),
        ("pref_occupation", "TEXT DEFAULT ''"),
        ("pref_gender", "TEXT DEFAULT ''"),
        # Discovery feedback (#510): JSON list of {"kind","value"} the listener
        # asked to see less often. Only ever used to filter suggestions.
        ("pref_reco_hidden", "TEXT DEFAULT ''"),
    ],
    "objects": [
        ("actor_kind", "TEXT"),
        ("actor_id", "TEXT"),
        ("application_id", "TEXT"),
        ("space_id", "TEXT"),
        ("environment", "TEXT"),
        ("intent_expires_at", "INTEGER"),
        # Transfer engine (M03): declared size is kept distinct from the verified
        # ``size_bytes`` (which stays -1 until commit), and an optional opaque
        # client idempotency key dedupes accidental double submits.
        ("expected_size_bytes", "BIGINT"),
        # Stable publication slug (kept across content replacement) and the
        # generated preview metadata.
        ("public_slug", "TEXT"),
        ("published_at", "INTEGER"),
        ("thumbnail_key", "TEXT"),
        ("duration_seconds", "REAL"),
        ("hls_status", "TEXT"),
        ("hls_prefix", "TEXT"),
        ("subtitle_object_id", "TEXT"),
        ("idempotency_key", "TEXT"),
        # Locally extracted cover art (embedded in the audio file), stored next
        # to the object in S3. Never fetched from an external cover API.
        ("cover_key", "TEXT"),
        # Bounded admin scripts mark every attempt, successful or not, so a
        # periodic refresh never retries the same un-enrichable file forever.
        ("cover_probe_at", "INTEGER"),
        ("chapters_probe_at", "INTEGER"),
        # Multipart session (#72): backend upload id while parts are being
        # sent (cleared once completed) and the server-chosen part size.
        ("multipart_upload_id", "TEXT"),
        ("multipart_part_bytes", "INTEGER"),
        # Optional client-generated upload session id (#246). Copied to the
        # terminal transfer journal so a restored batch can be correlated
        # without persisting any storage key, URL or credential.
        ("transfer_session_id", "TEXT"),
        # Transfer booster S5: optional zstd compression (never transparent).
        ("content_encoding", "TEXT"),
        # Asynchronous integrity check (N5): the object waits in 'verifying'
        # until a worker holding the lease has hashed it. The ETag seen at
        # commit detects bytes replaced before or during hashing.
        ("verify_etag", "TEXT"),
        ("verify_lease_until", "INTEGER"),
        ("verify_attempts", "INTEGER DEFAULT 0"),
        # Periodic integrity scrub: when the stored bytes were last re-hashed,
        # what that found ('ok', 'mismatch', 'missing') and the scrub lease.
        ("scrubbed_at", "INTEGER"),
        ("scrub_result", "TEXT"),
        ("scrub_lease_until", "INTEGER"),
        # Transfer booster S2: compare-and-set versioning + terminal-since for
        # automatic cleanup of terminal statuses.
        ("version", "INTEGER NOT NULL DEFAULT 1"),
        ("terminal_since", "INTEGER"),
        # Content revisions (docs/CONTENT-REVISIONS.md, phase 1 — schema only).
        # `revision_count` is a denormalised count for listing, `current_revision_id`
        # points at the latest archived generation and `replaced_at` records when the
        # head was last replaced, which is what the crash-recovery invariant keys on.
        # Nothing writes these yet.
        ("revision_count", "INTEGER DEFAULT 0"),
        ("current_revision_id", "TEXT"),
        ("replaced_at", "INTEGER"),
        # Pending replacement intent targets this existing object id (Lot 3.3.2).
        ("replace_target_id", "TEXT"),
        # Editorial cover policy: real artwork is shown only for curated,
        # emblematic books. Every other book keeps the AURA typographic jacket.
        ("emblematic_cover", "INTEGER NOT NULL DEFAULT 0"),
        # Access policy (#485): 'free' or 'premium'. Default 'free' so every
        # existing book stays free at deploy time (no behaviour change).
        ("access", "TEXT NOT NULL DEFAULT 'free'"),
        ("premium_since", "INTEGER"),
    ],
    # Master mode: a session-bound, short-lived elevation for bulk destructive
    # actions, granted only after re-entering the password (step-up).
    "sessions": [
        ("master_until", "INTEGER"),
    ],
    # #M04: a space is soft-disabled, never deleted. Pre-existing spaces are
    # backfilled to 'active' in `_seed`.
    "spaces": [
        ("status", "TEXT DEFAULT 'active'"),
    ],
    # Import jobs worker: lease/attempt tracking for crash-safe background
    # processing (Lot 3). Additive for upgraded catalogues.
    "import_jobs": [
        ("attempts", "INTEGER DEFAULT 0"),
        ("lease_until", "INTEGER"),
        ("started_at", "INTEGER"),
        ("worker_error", "TEXT"),
    ],
}


def _translate_placeholders(sql: str) -> str:
    """Translate ``?`` placeholders to PostgreSQL ``%s`` (finding #10).

    A plain ``str.replace('?', '%s')`` would also rewrite a ``?`` that sits inside
    a string literal or a quoted identifier, corrupting the statement. This
    scanner only rewrites ``?`` characters that are actual placeholders, leaving
    quoted regions and the jsonb existence operators (``?|``, ``?&``) intact. A
    bare jsonb ``?`` operator is not supported in migration SQL — use
    ``jsonb_exists()`` if it is ever needed.
    """
    out: list[str] = []
    i, n = 0, len(sql)
    quote = ""  # active quote character ("" when outside a quoted region)
    while i < n:
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                if i + 1 < n and sql[i + 1] == quote:  # escaped '' or ""
                    out.append(quote)
                    i += 2
                    continue
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "?":
            if i + 1 < n and sql[i + 1] in "|&":
                out.append(ch)  # jsonb operator (?| or ?&), not a placeholder
            else:
                out.append("%s")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


class _Runner:
    """Thin dialect adapter: ``?`` placeholders are translated for PostgreSQL."""

    def __init__(self, conn, dialect: str):
        self.conn = conn
        self.dialect = dialect

    def exec(self, sql: str, params: tuple = ()):
        if self.dialect == "postgres":
            with self.conn.cursor() as cur:
                cur.execute(_translate_placeholders(sql), params)
                return cur
        return self.conn.execute(sql, params)

    def columns(self, table: str) -> set:
        if self.dialect == "postgres":
            with self.conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = %s",
                    (table,),
                )
                return {
                    (row["column_name"] if isinstance(row, dict) else row[0])
                    for row in cur.fetchall()
                }
        rows = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {row[1] for row in rows}

    def has_column(self, table: str, column: str) -> bool:
        return column in self.columns(table)

    def get(self, sql: str, params: tuple = ()):
        """Return one row as a column->value dict, or ``None``."""
        if self.dialect == "postgres":
            with self.conn.cursor() as cur:
                cur.execute(_translate_placeholders(sql), params)
                cols = [d[0] for d in cur.description]
                row = cur.fetchone()
        else:
            cur = self.conn.execute(sql, params)
            cols = [d[0] for d in cur.description]
            row = cur.fetchone()
        if row is None:
            return None
        if isinstance(row, dict):
            return row
        return dict(zip(cols, row))

    def scalar(self, sql: str, params: tuple = ()):
        row = self.get(sql, params)
        return None if row is None else next(iter(row.values()))

    def commit(self):
        if self.dialect != "postgres":
            self.conn.commit()


def resolve_default_ids(conn, dialect: str = "sqlite"):
    """Return ``(application_id, space_id)`` of the seeded default tenant.

    Either element is ``None`` when the corresponding row is absent (for example
    on a catalogue that has not finished seeding). The rows are looked up by
    name because their ids are generated UUID v4 values, not fixed sentinels.
    """
    runner = _Runner(conn, dialect)
    application_id = runner.scalar(
        "SELECT id FROM applications WHERE name = ?", (DEFAULT_APPLICATION_NAME,)
    )
    if application_id is None:
        return None, None
    space_id = runner.scalar(
        "SELECT id FROM spaces WHERE application_id = ? AND name = ? "
        "AND environment = ? ORDER BY created_at LIMIT 1",
        (application_id, DEFAULT_SPACE_NAME, DEFAULT_ENVIRONMENT),
    )
    return application_id, space_id


def apply_migrations(conn, dialect: str = "sqlite") -> None:
    """Add missing columns, canonicalize legacy ids, seed and record the version."""
    runner = _Runner(conn, dialect)
    for table, columns in ADDED_COLUMNS.items():
        existing = runner.columns(table)
        if not existing:
            continue  # schema.sql has not run yet; nothing to alter
        for name, declaration in columns:
            if name not in existing:
                runner.exec(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
    runner.commit()
    runner.exec("CREATE INDEX IF NOT EXISTS idx_objects_space ON objects(space_id, status)")
    # Chapters extracted locally with ffprobe. One row per chapter, ordered by
    # start time; no chapter data is fetched from an external metadata service.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS audio_chapters ("
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "chapter_index INTEGER NOT NULL, "
        "title TEXT NOT NULL DEFAULT '', "
        "start_seconds REAL NOT NULL, "
        "end_seconds REAL, "
        "PRIMARY KEY (object_id, chapter_index))"
    )
    # Public portal playback position (additive: an existing catalogue has no
    # such table until this version is applied).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_progress ("
        "user_id TEXT NOT NULL REFERENCES users(id), "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "position_seconds REAL NOT NULL DEFAULT 0, "
        "updated_at INTEGER NOT NULL, "
        "PRIMARY KEY (user_id, object_id))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_progress_user "
        "ON listen_progress(user_id, updated_at)"
    )
    # Scheduled retention purge filters on updated_at alone (#464).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_progress_updated "
        "ON listen_progress(updated_at)"
    )
    # portal_stats aggregates progress per published book (#465).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_progress_object "
        "ON listen_progress(object_id)"
    )
    # Signed subscription mirror pushed by the audiobook service (email
    # entitlement, no payment data). Additive for existing catalogues.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS subscription_entitlements ("
        "email TEXT PRIMARY KEY, "
        "plan_code TEXT NOT NULL, "
        "status TEXT NOT NULL, "
        "period_end INTEGER NOT NULL, "
        "event_id TEXT, "
        "updated_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_subscription_entitlements_active "
        "ON subscription_entitlements(status, period_end)"
    )
    # Portal access settings (#485): preview_seconds, book_of_month,
    # grandfather_until. Empty table falls back to AURA_PUBLIC_PREVIEW_SECONDS.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS portal_settings ("
        "key TEXT PRIMARY KEY, "
        "value TEXT, "
        "updated_by TEXT, "
        "updated_at INTEGER NOT NULL DEFAULT 0)"
    )
    # Weekly listening goal history (#442): one row per user and local week.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_goals ("
        "user_id TEXT NOT NULL REFERENCES users(id), "
        "week_start TEXT NOT NULL, minutes INTEGER, created_at INTEGER NOT NULL, "
        "PRIMARY KEY (user_id, week_start))"
    )
    # Append-only listening events (#320). Same definition as schema.sql so an
    # upgraded catalogue gets the table even though schema.sql only runs on
    # fresh installs. event_id makes a repeated player sample idempotent.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_events ("
        "event_id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "kind TEXT NOT NULL CHECK (kind IN ('start', 'position', 'end')), "
        "position_seconds REAL NOT NULL DEFAULT 0, "
        "delta_seconds REAL NOT NULL DEFAULT 0, "
        "created_at INTEGER NOT NULL, anonymized_at INTEGER)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_events_user_time "
        "ON listen_events(user_id, created_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_events_object_time "
        "ON listen_events(object_id, created_at)"
    )
    # The scheduled retention purge filters on created_at alone (#464).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_events_created "
        "ON listen_events(created_at)"
    )
    # Public portal bookmarks (additive, private to the visitor).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_bookmarks ("
        "id TEXT PRIMARY KEY, "
        "user_id TEXT NOT NULL REFERENCES users(id), "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "position_seconds REAL NOT NULL, "
        "note TEXT NOT NULL DEFAULT '', "
        "created_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_bookmarks_user "
        "ON listen_bookmarks(user_id, object_id)"
    )
    # E-mail sign-in links (additive): hashed token, single use, short expiry.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS login_links ("
        "token_hash TEXT PRIMARY KEY, "
        "email TEXT NOT NULL, "
        "created_at INTEGER NOT NULL, "
        "expires_at INTEGER NOT NULL, "
        "used_at INTEGER)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_login_links_expiry ON login_links(expires_at)"
    )
    # Public portal favourites (additive, private to the visitor).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_favorites ("
        "user_id TEXT NOT NULL REFERENCES users(id), "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "created_at INTEGER NOT NULL, "
        "PRIMARY KEY (user_id, object_id))"
    )
    # portal_stats counts favourites per published book (#465).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_favorites_object "
        "ON listen_favorites(object_id)"
    )
    # Partial unique index: a slug is unique when set, and any number of rows
    # may have no slug. Supported by both SQLite and PostgreSQL.
    runner.exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_objects_slug "
        "ON objects(public_slug) WHERE public_slug IS NOT NULL"
    )
    # One Google account maps to at most one AURA user. The index is partial:
    # password-only admin rows keep both columns NULL and never conflict.
    runner.exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_oauth "
        "ON users(oauth_provider, oauth_sub) "
        "WHERE oauth_provider IS NOT NULL AND oauth_sub IS NOT NULL"
    )
    # portal_stats counts public accounts (#465).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_users_role "
        "ON users(role)"
    )
    # Every upload intent looks up its Idempotency-Key; without this index that
    # is a scan of the whole catalogue (14.8 ms at 100k rows, growing linearly).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_objects_idem ON objects(actor_id, idempotency_key)"
    )
    # The background workers (verifier, scrubber yield, reconciler, upload
    # gating) only care about the few in-flight rows: a partial index keeps
    # those probes constant-time however large the catalogue grows.
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_objects_inflight ON objects(status, created_at) "
        "WHERE status IN ('pending', 'verifying')"
    )
    # `schema.sql` only runs when the database is created, so an upgraded
    # catalogue needs the revisions table created here. Kept byte-identical to
    # schema.sql: `tests/test_migrations.py` compares the two.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS object_revisions ("
        "id TEXT PRIMARY KEY, "
        "object_id TEXT NOT NULL REFERENCES objects(id) ON DELETE RESTRICT, "
        "revision_number INTEGER NOT NULL, "
        "bucket TEXT NOT NULL, "
        "storage_key TEXT NOT NULL, "
        "size_bytes INTEGER NOT NULL, "
        "checksum_sha256 TEXT NOT NULL DEFAULT '', "
        "content_type TEXT NOT NULL DEFAULT 'application/octet-stream', "
        "created_at INTEGER NOT NULL, "
        "created_by_id TEXT, "
        "created_by_kind TEXT, "
        "keep_forever INTEGER NOT NULL DEFAULT 0, "
        "purged_at INTEGER, "
        "UNIQUE (object_id, revision_number))"
    )
    # Partner integrations: metadata only, the credential stays the service
    # identity. Created here for upgraded catalogues (schema.sql runs only on a
    # fresh database).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS partner_sites ("
        "id TEXT PRIMARY KEY, "
        "space_id TEXT NOT NULL REFERENCES spaces(id), "
        "identity_id TEXT NOT NULL REFERENCES service_identities(id), "
        "name TEXT NOT NULL, "
        "site_url TEXT NOT NULL, "
        "default_ttl_seconds INTEGER, "
        "notes TEXT NOT NULL DEFAULT '', "
        "created_by TEXT, "
        "created_at INTEGER NOT NULL, "
        "updated_at INTEGER NOT NULL, "
        "UNIQUE (space_id, name))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_partner_sites_space "
        "ON partner_sites(space_id)"
    )
    # Public folder share links: additive table for upgraded catalogues. Kept
    # byte-identical to schema.sql; no foreign key on folder_id so deleting a
    # folder leaves an inert row that answers 404.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS folder_shares ("
        "id TEXT PRIMARY KEY, "
        "folder_id TEXT NOT NULL, "
        "space_id TEXT NOT NULL, "
        "created_by TEXT NOT NULL, "
        "created_by_kind TEXT NOT NULL, "
        "token_hash TEXT NOT NULL UNIQUE, "
        "expires_at INTEGER NOT NULL, "
        "max_uses INTEGER, "
        "use_count INTEGER NOT NULL DEFAULT 0, "
        "revoked_at INTEGER, "
        "last_used_at INTEGER, "
        "created_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_folder_shares_folder "
        "ON folder_shares(folder_id)"
    )
    # Tags and ordered packs (Sprint 2). Additive tables for upgraded catalogues.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS object_tags ("
        "object_id TEXT NOT NULL, tag TEXT NOT NULL, "
        "PRIMARY KEY (object_id, tag))"
    )
    runner.exec(
        "CREATE TABLE IF NOT EXISTS collections ("
        "id TEXT PRIMARY KEY, space_id TEXT NOT NULL, owner_id TEXT, "
        "slug TEXT NOT NULL, title TEXT NOT NULL, "
        "description TEXT NOT NULL DEFAULT '', published_at INTEGER, "
        "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, "
        "UNIQUE (slug))"
    )
    runner.exec(
        "CREATE TABLE IF NOT EXISTS collection_items ("
        "collection_id TEXT NOT NULL, object_id TEXT NOT NULL, "
        "position INTEGER NOT NULL, PRIMARY KEY (collection_id, object_id))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_object_tags_tag ON object_tags(tag)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_collection_items_pos "
        "ON collection_items(collection_id, position)"
    )
    # HLS jobs (Sprint 4).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS media_jobs ("
        "id TEXT PRIMARY KEY, object_id TEXT NOT NULL, kind TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, "
        "error TEXT, lease_until INTEGER, created_at INTEGER NOT NULL, "
        "updated_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_media_jobs_status "
        "ON media_jobs(status, created_at)"
    )
    # Derived media artefacts (#500): poster and thumbnail sprite + WebVTT index.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS media_renditions ("
        "id TEXT PRIMARY KEY, object_id TEXT NOT NULL, kind TEXT NOT NULL, "
        "object_key TEXT NOT NULL, content_type TEXT NOT NULL, index_key TEXT, "
        "width INTEGER, height INTEGER, tile_width INTEGER, tile_height INTEGER, "
        "tile_count INTEGER, interval_seconds REAL, duration_seconds REAL, "
        "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, "
        "UNIQUE (object_id, kind))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_media_renditions_object "
        "ON media_renditions(object_id)"
    )
    # Audio classification jobs (bac à sable). Additive for upgraded catalogues.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS audio_classification_jobs ("
        "id TEXT PRIMARY KEY, object_id TEXT NOT NULL, space_id TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, "
        "lease_until INTEGER, provider TEXT, model TEXT, confidence REAL, "
        "suggested_category TEXT, suggested_themes TEXT, suggested_language TEXT, "
        "suggested_folder TEXT, quality_json TEXT, transcript_excerpt TEXT, "
        "reason TEXT, error TEXT, result_json TEXT, "
        "reviewed_by TEXT, reviewed_at INTEGER, "
        "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_audio_class_jobs_status "
        "ON audio_classification_jobs(status, created_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_audio_class_jobs_object "
        "ON audio_classification_jobs(object_id, created_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_audio_class_jobs_space "
        "ON audio_classification_jobs(space_id, status, created_at)"
    )
    # Per-object monthly analytics (Sprint 3).
    runner.exec(
        "CREATE TABLE IF NOT EXISTS object_usage_monthly ("
        "object_id TEXT NOT NULL, period TEXT NOT NULL, "
        "views INTEGER NOT NULL DEFAULT 0, downloads INTEGER NOT NULL DEFAULT 0, "
        "share_opens INTEGER NOT NULL DEFAULT 0, "
        "egress_bytes BIGINT NOT NULL DEFAULT 0, last_access_at INTEGER, "
        "PRIMARY KEY (object_id, period))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_object_usage_period "
        "ON object_usage_monthly(period)"
    )
    # Monthly quotas and usage per space: created here for upgraded catalogues.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS space_quotas ("
        "space_id TEXT PRIMARY KEY REFERENCES spaces(id), "
        "storage_bytes INTEGER, "
        "egress_bytes_monthly INTEGER, "
        "updated_at INTEGER NOT NULL, "
        "updated_by TEXT)"
    )
    runner.exec(
        "CREATE TABLE IF NOT EXISTS space_usage_monthly ("
        "space_id TEXT NOT NULL REFERENCES spaces(id), "
        "period TEXT NOT NULL, "
        "egress_bytes INTEGER NOT NULL DEFAULT 0, "
        "download_intents INTEGER NOT NULL DEFAULT 0, "
        "preview_intents INTEGER NOT NULL DEFAULT 0, "
        "share_redemptions INTEGER NOT NULL DEFAULT 0, "
        "updated_at INTEGER NOT NULL, "
        "PRIMARY KEY (space_id, period))"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_space_usage_period "
        "ON space_usage_monthly(period)"
    )
    # Import jobs: bulk import tracking for operators. Additive table for
    # upgraded catalogues; kept semantically aligned with schema.sql.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS import_jobs ("
        "id TEXT PRIMARY KEY, space_id TEXT NOT NULL, "
        "application_id TEXT NOT NULL, created_by TEXT NOT NULL, "
        "status TEXT NOT NULL DEFAULT 'queued', total_items INTEGER NOT NULL DEFAULT 0, "
        "processed_items INTEGER NOT NULL DEFAULT 0, failed_items INTEGER NOT NULL DEFAULT 0, "
        "summary TEXT, attempts INTEGER NOT NULL DEFAULT 0, lease_until INTEGER, "
        "started_at INTEGER, worker_error TEXT, "
        "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_import_jobs_space "
        "ON import_jobs(space_id, created_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_import_jobs_status "
        "ON import_jobs(status, created_at)"
    )
    # Append-only transfer history journal (#246). Additive table for upgraded
    # catalogues; kept semantically identical to schema.sql. No foreign keys:
    # the journal must outlive an object purge, and it stores no storage path.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS transfer_records ("
        "id TEXT PRIMARY KEY, "
        "transfer_session_id TEXT, "
        "object_id TEXT, "
        "space_id TEXT, "
        "owner_id TEXT, "
        "actor_id TEXT, "
        "actor_kind TEXT, "
        "display_name TEXT NOT NULL DEFAULT '', "
        "content_type TEXT NOT NULL DEFAULT '', "
        "expected_size_bytes BIGINT, "
        "final_size_bytes BIGINT, "
        "status TEXT NOT NULL, "
        "failure_kind TEXT, "
        "error_message TEXT, "
        "checksum_sha256 TEXT NOT NULL DEFAULT '', "
        "created_at INTEGER NOT NULL, "
        "terminal_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_transfer_records_object "
        "ON transfer_records(object_id) WHERE object_id IS NOT NULL"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_transfer_records_owner "
        "ON transfer_records(owner_id, terminal_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_transfer_records_space "
        "ON transfer_records(space_id, terminal_at)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_transfer_records_session "
        "ON transfer_records(transfer_session_id)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_transfer_records_terminal "
        "ON transfer_records(terminal_at)"
    )
    # Shared public rate counters: process-local dictionaries can be bypassed
    # with several API workers. One row per (kind, client) and rolling window.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS public_rate_counters ("
        "key TEXT PRIMARY KEY, "
        # DOUBLE PRECISION, not REAL: window_start is a Unix time (~1.8e9). On
        # PostgreSQL REAL is a 4-byte float whose spacing at that magnitude is
        # 128 s, so a 60 s window was stored up to 64 s off and about one start
        # time in ten let ten failed logins through without blocking the next.
        # SQLite maps both spellings to 8-byte REAL.
        "window_start DOUBLE PRECISION NOT NULL, "
        "hits INTEGER NOT NULL DEFAULT 1)"
    )
    # Catalogues created before the fix still have the 4-byte column. Widening
    # is lossless and the table only holds short-lived counters; only run it
    # when needed so a normal start takes no table lock.
    if runner.dialect == "postgres":
        kind = runner.scalar(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name = ? AND column_name = ?",
            ("public_rate_counters", "window_start"),
        )
        if kind == "real":
            runner.exec(
                "ALTER TABLE public_rate_counters "
                "ALTER COLUMN window_start TYPE DOUBLE PRECISION"
            )
    # Short, revocable public media grants (gate D-08). The token is stored as a
    # SHA-256 fingerprint, never in clear, and never logged. The audiobook
    # service asks for one after its own entitlement decision.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS public_access_grants ("
        "token_hash TEXT PRIMARY KEY, "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "space_id TEXT NOT NULL, "
        "actor_id TEXT NOT NULL, "
        "created_at INTEGER NOT NULL, "
        "expires_at INTEGER NOT NULL, "
        "revoked_at INTEGER)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_public_access_grants_object "
        "ON public_access_grants(object_id)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_public_access_grants_expiry "
        "ON public_access_grants(expires_at)"
    )
    # Private listener playlists (issue #302). Owned by a public portal visitor,
    # never by a machine identity, and removed with the account.
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_playlists ("
        "id TEXT PRIMARY KEY, "
        "user_id TEXT NOT NULL REFERENCES users(id), "
        "name TEXT NOT NULL, "
        "created_at INTEGER NOT NULL, "
        "updated_at INTEGER NOT NULL)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_listen_playlists_user "
        "ON listen_playlists(user_id, updated_at)"
    )
    runner.exec(
        "CREATE TABLE IF NOT EXISTS listen_playlist_items ("
        "playlist_id TEXT NOT NULL REFERENCES listen_playlists(id) ON DELETE CASCADE, "
        "object_id TEXT NOT NULL REFERENCES objects(id), "
        "position INTEGER NOT NULL, "
        "PRIMARY KEY (playlist_id, object_id))"
    )
    # Byte counts must be 64-bit: a 5 GiB object already overflows PostgreSQL's
    # INTEGER (2 147 483 647), and quotas are set in TiB. SQLite INTEGER is
    # already 64-bit, so only PostgreSQL needs the cast. Idempotent: casting a
    # BIGINT column to BIGINT is a no-op.
    if runner.dialect == "postgres":
        for table, column in (
            ("objects", "size_bytes"),
            ("objects", "expected_size_bytes"),
            ("space_quotas", "storage_bytes"),
            ("space_quotas", "egress_bytes_monthly"),
            ("space_usage_monthly", "egress_bytes"),
        ):
            if column in runner.columns(table):
                runner.exec(
                    f"ALTER TABLE {table} ALTER COLUMN {column} TYPE BIGINT"
                )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_revisions_object "
        "ON object_revisions(object_id, revision_number)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_revisions_storage "
        "ON object_revisions(bucket, storage_key)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_revisions_keep "
        "ON object_revisions(keep_forever) WHERE keep_forever = 1"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_revisions_purge "
        "ON object_revisions(purged_at, created_at) WHERE purged_at IS NULL"
    )
    # Composite indexes for the portal/API hot paths: folder listings and the
    # reconciliation sweep that expires stale upload intents (#320 optimisation).
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_objects_space_app_folder "
        "ON objects(space_id, application_id, folder_id)"
    )
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_objects_status_expiry "
        "ON objects(status, intent_expires_at)"
    )
    # Keyset (cursor) pagination of the catalogue in its default sort (C5):
    # the (space_id, created_at, id) key lets a cursor page seek straight to
    # its row instead of scanning past an OFFSET. Like the other
    # idx_objects_* indexes above, this lives here only - schema.sql runs
    # solely on fresh installs before the additive columns exist, and
    # apply_migrations runs on every start for both fresh and upgraded
    # catalogues, so one definition serves both.
    runner.exec(
        "CREATE INDEX IF NOT EXISTS idx_objects_space_created_id "
        "ON objects(space_id, created_at DESC, id)"
    )
    runner.commit()
    _canonicalize_legacy_ids(runner)
    _seed(runner)
    runner.exec(
        "INSERT INTO schema_migrations (id, applied_at) VALUES (?, ?) "
        "ON CONFLICT DO NOTHING",
        (SCHEMA_VERSION, int(time.time())),
    )
    runner.commit()


def _canonicalize_legacy_ids(runner: _Runner) -> None:
    """Rewrite the fixed ``0000…0001/2/3`` seed rows to UUID v4, once.

    Earlier releases seeded the default application/space/bucket with constant
    ids. This step renames each of those three rows to a fresh canonical UUID v4
    and repoints every foreign key, so an upgraded catalogue matches one seeded
    from scratch. It is skipped when the legacy ids are not present, so it is
    safe to run on every start. ``applications.name`` and ``spaces`` are unique,
    so the old row is renamed to a temporary label before the new id is inserted
    and the old row deleted — the foreign keys never point at a missing row.
    """
    _canonicalize_application(runner)
    _canonicalize_space(runner)
    _canonicalize_bucket(runner)


def _canonicalize_application(runner: _Runner) -> None:
    row = runner.get(
        "SELECT name, status, created_at FROM applications WHERE id = ?",
        (LEGACY_APPLICATION_ID,),
    )
    if row is None:
        return
    new_id = ids.new_id()
    runner.exec(
        "UPDATE applications SET name = ? WHERE id = ?",
        (f"__legacy__{new_id}", LEGACY_APPLICATION_ID),
    )
    runner.exec(
        "INSERT INTO applications (id, name, status, created_at) VALUES (?, ?, ?, ?)",
        (new_id, row["name"], row["status"], row["created_at"]),
    )
    for table in ("spaces", "users", "objects", "service_identities"):
        if runner.has_column(table, "application_id"):
            runner.exec(
                f"UPDATE {table} SET application_id = ? WHERE application_id = ?",
                (new_id, LEGACY_APPLICATION_ID),
            )
    runner.exec("DELETE FROM applications WHERE id = ?", (LEGACY_APPLICATION_ID,))


def _canonicalize_space(runner: _Runner) -> None:
    row = runner.get(
        "SELECT application_id, name, environment, created_at FROM spaces WHERE id = ?",
        (LEGACY_SPACE_ID,),
    )
    if row is None:
        return
    new_id = ids.new_id()
    runner.exec(
        "UPDATE spaces SET name = ? WHERE id = ?",
        (f"__legacy__{new_id}", LEGACY_SPACE_ID),
    )
    runner.exec(
        "INSERT INTO spaces (id, application_id, name, environment, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (new_id, row["application_id"], row["name"], row["environment"], row["created_at"]),
    )
    for table in ("buckets", "users", "objects", "service_identities"):
        if runner.has_column(table, "space_id"):
            runner.exec(
                f"UPDATE {table} SET space_id = ? WHERE space_id = ?",
                (new_id, LEGACY_SPACE_ID),
            )
    runner.exec("DELETE FROM spaces WHERE id = ?", (LEGACY_SPACE_ID,))


def _canonicalize_bucket(runner: _Runner) -> None:
    # Nothing references ``buckets.id`` (objects locate a bucket by name), so the
    # primary key can be updated in place without a temporary rename.
    row = runner.get("SELECT 1 FROM buckets WHERE id = ?", (LEGACY_BUCKET_ID,))
    if row is None:
        return
    runner.exec(
        "UPDATE buckets SET id = ? WHERE id = ?", (ids.new_id(), LEGACY_BUCKET_ID)
    )


def _seed(runner: _Runner) -> None:
    """Ensure the default application/space/bucket and backfill legacy rows.

    Ids are generated UUID v4 values. Each INSERT is guarded by a name lookup and
    carries ``ON CONFLICT DO NOTHING`` so two processes racing on first start
    cannot create duplicates; the winning row is then re-read.
    """
    now = int(time.time())
    application_id = runner.scalar(
        "SELECT id FROM applications WHERE name = ?", (DEFAULT_APPLICATION_NAME,)
    )
    if application_id is None:
        runner.exec(
            "INSERT INTO applications (id, name, status, created_at) "
            "VALUES (?, ?, 'active', ?) ON CONFLICT DO NOTHING",
            (ids.new_id(), DEFAULT_APPLICATION_NAME, now),
        )
        application_id = runner.scalar(
            "SELECT id FROM applications WHERE name = ?", (DEFAULT_APPLICATION_NAME,)
        )
    space_id = runner.scalar(
        "SELECT id FROM spaces WHERE application_id = ? AND name = ? "
        "AND environment = ? ORDER BY created_at LIMIT 1",
        (application_id, DEFAULT_SPACE_NAME, DEFAULT_ENVIRONMENT),
    )
    if space_id is None:
        runner.exec(
            "INSERT INTO spaces (id, application_id, name, environment, created_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
            (ids.new_id(), application_id, DEFAULT_SPACE_NAME, DEFAULT_ENVIRONMENT, now),
        )
        space_id = runner.scalar(
            "SELECT id FROM spaces WHERE application_id = ? AND name = ? "
            "AND environment = ? ORDER BY created_at LIMIT 1",
            (application_id, DEFAULT_SPACE_NAME, DEFAULT_ENVIRONMENT),
        )
    bucket_id = runner.scalar(
        "SELECT id FROM buckets WHERE space_id = ? AND name = ?",
        (space_id, DEFAULT_BUCKET_NAME),
    )
    if bucket_id is None:
        runner.exec(
            "INSERT INTO buckets (id, space_id, name, is_default, created_at) "
            "VALUES (?, ?, ?, 1, ?) ON CONFLICT DO NOTHING",
            (ids.new_id(), space_id, DEFAULT_BUCKET_NAME, now),
        )
    # Backfill legacy users/objects so pre-#35 data keeps working.
    runner.exec("UPDATE users SET role = 'user' WHERE role IS NULL OR role = ''")
    # #M04: a space added before the status column is active by default.
    runner.exec("UPDATE spaces SET status = 'active' WHERE status IS NULL OR status = ''")
    runner.exec(
        "UPDATE users SET application_id = ? WHERE application_id IS NULL",
        (application_id,),
    )
    runner.exec("UPDATE users SET space_id = ? WHERE space_id IS NULL", (space_id,))
    runner.exec(
        "UPDATE objects SET space_id = "
        "(SELECT space_id FROM users WHERE users.id = objects.owner_id) "
        "WHERE space_id IS NULL"
    )
    runner.exec(
        "UPDATE objects SET application_id = "
        "(SELECT application_id FROM users WHERE users.id = objects.owner_id) "
        "WHERE application_id IS NULL"
    )
    runner.exec(
        "UPDATE objects SET environment = ? WHERE environment IS NULL",
        (DEFAULT_ENVIRONMENT,),
    )
