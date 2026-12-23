"""Explicit column lists replacing SELECT * in the catalogue repositories (M7).

Each constant lists every column of its table in schema order: the order
``PRAGMA table_info`` reports on a fresh in-memory SQLite catalogue built
through the real initialisation path (``api/schema.sql`` then
``api/migrations.apply_migrations``). That is exactly the order a bare
``SELECT *`` returned, so row keys and their order are unchanged.

The same lists serve both backends. ``api/db_pg.py`` executes the same
``schema.sql`` and then the same ``apply_migrations``; its PostgreSQL-only
branches only cast column types and add no column or table, so a fresh
PostgreSQL catalogue has the same columns in the same order. Adding a
column to the schema requires adding it here: the anti-drift test in
``tests/test_repository_columns.py`` compares these lists to PRAGMA.
"""

APPLICATIONS_COLUMNS = "id, name, status, created_at"

AUDIO_CLASSIFICATION_JOBS_COLUMNS = (
    "id, object_id, space_id, status, attempts, lease_until, provider, model, confidence, "
    "suggested_category, suggested_themes, suggested_language, suggested_folder, quality_json, "
    "transcript_excerpt, reason, error, result_json, reviewed_by, reviewed_at, created_at, "
    "updated_at"
)

BUCKETS_COLUMNS = "id, space_id, name, is_default, created_at"

COLLECTIONS_COLUMNS = (
    "id, space_id, owner_id, slug, title, description, published_at, created_at, updated_at"
)

FOLDER_SHARES_COLUMNS = (
    "id, folder_id, space_id, created_by, created_by_kind, token_hash, expires_at, max_uses, "
    "use_count, revoked_at, last_used_at, created_at"
)

FOLDERS_COLUMNS = "id, owner_id, parent_id, name, created_at"

IMPORT_JOBS_COLUMNS = (
    "id, space_id, application_id, created_by, status, total_items, processed_items, "
    "failed_items, summary, attempts, lease_until, started_at, worker_error, created_at, "
    "updated_at"
)

LISTEN_PLAYLISTS_COLUMNS = "id, user_id, name, created_at, updated_at"

MEDIA_JOBS_COLUMNS = (
    "id, object_id, kind, status, attempts, error, lease_until, created_at, updated_at"
)

MEDIA_RENDITIONS_COLUMNS = (
    "id, object_id, kind, object_key, content_type, index_key, width, height, "
    "tile_width, tile_height, tile_count, interval_seconds, duration_seconds, "
    "created_at, updated_at"
)

OBJECT_REVISIONS_COLUMNS = (
    "id, object_id, revision_number, bucket, storage_key, size_bytes, checksum_sha256, "
    "content_type, created_at, created_by_id, created_by_kind, keep_forever, purged_at"
)

OBJECT_SHARES_COLUMNS = (
    "id, object_id, space_id, created_by, created_by_kind, token_hash, content_disposition, "
    "expires_at, max_uses, use_count, revoked_at, last_used_at, created_at"
)

OBJECT_USAGE_MONTHLY_COLUMNS = (
    "object_id, period, views, downloads, share_opens, egress_bytes, last_access_at"
)

OBJECTS_COLUMNS = (
    "id, bucket, object_key, display_name, content_type, size_bytes, checksum_sha256, "
    "folder_id, owner_id, visibility, status, created_at, updated_at, transfer_session_id, "
    "public_slug, published_at, thumbnail_key, duration_seconds, hls_status, hls_prefix, "
    "subtitle_object_id, emblematic_cover, actor_kind, actor_id, application_id, space_id, "
    "environment, intent_expires_at, expected_size_bytes, idempotency_key, cover_key, "
    "cover_probe_at, chapters_probe_at, multipart_upload_id, multipart_part_bytes, "
    "content_encoding, verify_etag, verify_lease_until, verify_attempts, scrubbed_at, "
    "scrub_result, scrub_lease_until, version, terminal_since, revision_count, "
    "current_revision_id, replaced_at, replace_target_id, access, premium_since"
)

PAYMENT_EVENTS_COLUMNS = (
    "id, provider, event_type, transaction_id, order_id, payload, outcome, created_at, "
    "processed_at"
)

PAYMENT_ORDERS_COLUMNS = (
    "id, user_id, provider, plan_code, plan_version, period_months, currency, amount_xof, "
    "idempotency_key, status, provider_transaction_id, payment_method, fees_xof, failure_code, "
    "failure_message, subscription_id, expires_at, paid_at, created_at, updated_at"
)

PUBLIC_ACCESS_GRANTS_COLUMNS = (
    "token_hash, object_id, space_id, actor_id, created_at, expires_at, revoked_at"
)

SERVICE_IDENTITIES_COLUMNS = (
    "id, application_id, space_id, name, secret_hash, scopes, role, created_at, expires_at, "
    "last_used_at, revoked_at, rotated_at"
)

SESSIONS_COLUMNS = "id, user_id, csrf, expires_at, master_until"

SPACE_QUOTAS_COLUMNS = "space_id, storage_bytes, egress_bytes_monthly, updated_at, updated_by"

SPACE_USAGE_MONTHLY_COLUMNS = (
    "space_id, period, egress_bytes, download_intents, preview_intents, share_redemptions, "
    "updated_at"
)

SPACES_COLUMNS = "id, application_id, name, environment, status, created_at"

SSO_CODES_COLUMNS = (
    "code_hash, user_id, client_id, redirect_uri, created_at, expires_at, used_at"
)

SUBSCRIPTION_ENTITLEMENTS_COLUMNS = (
    "user_id, email, plan_code, status, period_end, event_id, updated_at"
)

SUBSCRIPTIONS_COLUMNS = (
    "id, user_id, plan_code, plan_version, status, provider, current_period_start, "
    "current_period_end, created_at, updated_at"
)

TRANSFER_RECORDS_COLUMNS = (
    "id, transfer_session_id, object_id, space_id, owner_id, actor_id, actor_kind, "
    "display_name, content_type, expected_size_bytes, final_size_bytes, status, failure_kind, "
    "error_message, checksum_sha256, created_at, terminal_at"
)

USERS_COLUMNS = (
    "id, username, pass_hash, created_at, display_name, role, application_id, space_id, "
    "oauth_provider, oauth_sub, email, plan, best_week_streak, pref_languages, "
    "pref_categories, pref_duration, pref_country, pref_book_styles, pref_occupation, "
    "pref_gender, pref_reco_hidden"
)

TABLE_COLUMNS = {
    "applications": APPLICATIONS_COLUMNS,
    "audio_classification_jobs": AUDIO_CLASSIFICATION_JOBS_COLUMNS,
    "buckets": BUCKETS_COLUMNS,
    "collections": COLLECTIONS_COLUMNS,
    "folder_shares": FOLDER_SHARES_COLUMNS,
    "folders": FOLDERS_COLUMNS,
    "import_jobs": IMPORT_JOBS_COLUMNS,
    "listen_playlists": LISTEN_PLAYLISTS_COLUMNS,
    "media_jobs": MEDIA_JOBS_COLUMNS,
    "media_renditions": MEDIA_RENDITIONS_COLUMNS,
    "object_revisions": OBJECT_REVISIONS_COLUMNS,
    "object_shares": OBJECT_SHARES_COLUMNS,
    "object_usage_monthly": OBJECT_USAGE_MONTHLY_COLUMNS,
    "objects": OBJECTS_COLUMNS,
    "payment_events": PAYMENT_EVENTS_COLUMNS,
    "payment_orders": PAYMENT_ORDERS_COLUMNS,
    "public_access_grants": PUBLIC_ACCESS_GRANTS_COLUMNS,
    "service_identities": SERVICE_IDENTITIES_COLUMNS,
    "sessions": SESSIONS_COLUMNS,
    "space_quotas": SPACE_QUOTAS_COLUMNS,
    "space_usage_monthly": SPACE_USAGE_MONTHLY_COLUMNS,
    "spaces": SPACES_COLUMNS,
    "sso_codes": SSO_CODES_COLUMNS,
    "subscription_entitlements": SUBSCRIPTION_ENTITLEMENTS_COLUMNS,
    "subscriptions": SUBSCRIPTIONS_COLUMNS,
    "transfer_records": TRANSFER_RECORDS_COLUMNS,
    "users": USERS_COLUMNS,
}
