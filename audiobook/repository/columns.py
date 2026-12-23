"""Explicit column lists for the audiobook repositories (M7 phase 2).

One constant per table touched by a converted site, listing every column
in the order the migrations in ``audiobook/migrations`` (0001-0010, applied
in sorted order) create it: CREATE TABLE column order first, then each
``ALTER TABLE ... ADD COLUMN`` appended in file order. That is exactly the
order a bare-star select (or a bare-star returning clause) produced, so
dict-row keys and their order are unchanged. psycopg ``%s`` placeholders
are unaffected: the constants only ever replace the star itself.

Adding a column to a migration requires adding it here: the anti-drift
test in ``tests/test_audiobook_columns.py`` re-parses the migrations and
compares against these lists.
"""


OUTBOX_EVENTS_COLUMNS = (
    "id, aggregate_type, aggregate_id, event_type, payload, status, available_at, "
    "attempts, last_error, created_at, processed_at, schema_version, locked_at"
)

LISTENERS_COLUMNS = (
    "id, email, email_normalized, display_name, status, locale, timezone, created_at, "
    "updated_at, deletion_requested_at, deleted_at, is_admin, territory_code, first_name, "
    "last_name, avatar_url, bio, marketing_opt_in, aura_user_id"
)

DEVICES_COLUMNS = "id, listener_id, name, platform, status, created_at, last_seen_at, revoked_at"

LISTENER_SESSIONS_COLUMNS = (
    "id, listener_id, device_id, token_hash, csrf_hash, expires_at, revoked_at, created_at, "
    "last_seen_at"
)

CONTRIBUTORS_COLUMNS = "id, name, sort_name, created_at"

WORKS_COLUMNS = (
    "id, title, original_title, language, description, publication_year, status, created_at, "
    "updated_at, retired_at"
)

ASSETS_COLUMNS = (
    "id, storage_object_id, kind, content_type, size_bytes, checksum_sha256, duration_ms, codec, "
    "status, created_at, ready_at, blocked_at, deleted_at"
)

EDITIONS_COLUMNS = (
    "id, work_id, title, language, publisher, publication_date, description, slug, duration_ms, "
    "cover_asset_id, access_model, status, version, created_at, updated_at, published_at, "
    "suspended_at, retired_at, publication_kind"
)

TRACKS_COLUMNS = "id, edition_id, position, title, start_ms, end_ms, asset_id, status, created_at"

CHAPTERS_COLUMNS = "id, edition_id, position, title, start_ms, end_ms, created_at"

RIGHTS_WINDOWS_COLUMNS = (
    "id, edition_id, territory_code, channel, starts_at, ends_at, status, max_downloads, "
    "allowed_formats, created_at, contract_id"
)

LIBRARY_ENTRIES_COLUMNS = (
    "id, listener_id, work_id, preferred_edition_id, source, added_at, removed_at"
)

ENTITLEMENTS_COLUMNS = (
    "id, listener_id, source_type, source_id, scope_type, scope_id, valid_from, valid_until, "
    "status, created_at, revoked_at, revocation_reason"
)

ACCESS_DECISIONS_COLUMNS = (
    "id, listener_id, resource_type, resource_id, action, decision, reason_code, sources, "
    "policy_version, territory_code, decided_at, expires_at"
)

PLAYBACK_SESSIONS_COLUMNS = (
    "id, listener_id, edition_id, device_id, state, started_at, client_started_at, "
    "last_heartbeat_at, last_client_seq, active_lease_until, version"
)

LISTENING_EVENTS_COLUMNS = (
    "id, event_id, session_id, listener_id, edition_id, track_id, kind, client_seq, "
    "occurred_at_client, received_at_server, position_ms, duration_ms, playback_rate, applied, "
    "reason_code"
)

LISTENING_PROGRESS_COLUMNS = (
    "listener_id, edition_id, position_ms, track_id, active_session_id, last_event_id, version, "
    "completed_at, last_completed_position_ms, updated_at"
)

AUDIT_EVENTS_COLUMNS = (
    "id, actor_type, actor_id, action, target_type, target_id, outcome, reason, request_id, "
    "before_hash, after_hash, created_at"
)

CATEGORIES_COLUMNS = "id, slug, name, description, created_at"

EDITORIAL_COLLECTIONS_COLUMNS = (
    "id, slug, title, description, status, published_at, created_at, updated_at"
)

LISTENING_NOTES_COLUMNS = (
    "id, listener_id, edition_id, chapter_id, position_ms, body, tags, "
    "created_at, updated_at, deleted_at"
)

LISTENING_BOOKMARKS_COLUMNS = (
    "id, listener_id, edition_id, chapter_id, position_ms, label, "
    "created_at, updated_at, deleted_at"
)

PERSONAL_COLLECTIONS_COLUMNS = "id, listener_id, title, description, created_at, updated_at"

PERSONAL_COLLECTION_ITEMS_COLUMNS = "collection_id, work_id, position, added_at"

CONTRACTS_COLUMNS = (
    "id, name, licensor, territory_scope, starts_at, ends_at, status, notes, created_at, "
    "updated_at"
)

METADATA_CANDIDATES_COLUMNS = (
    "id, provider, provider_id, kind, normalized_json, payload_hash, confidence, fetched_at, "
    "expires_at, status, created_at, updated_at"
)

INGEST_ITEMS_COLUMNS = (
    "id, batch_id, source, source_ref, original_filename, staging_path, declared_content_type, "
    "detected_content_type, size_bytes, sha256, kind, state, idempotency_key, storage_object_id, "
    "asset_id, target_edition_id, track_position, track_title, duration_ms, error_code, "
    "attempts, request_id, created_at, updated_at, completed_at"
)

EBOOK_ASSETS_COLUMNS = "edition_id, asset_id, format, created_at"

SUBSCRIPTIONS_COLUMNS = (
    "id, listener_id, plan_code, plan_version, status, current_period_start, current_period_end, "
    "auto_renew, provider, provider_subscription_id, created_at, updated_at"
)

PAYMENT_ORDERS_COLUMNS = (
    "id, listener_id, subscription_id, provider, plan_code, plan_version, period_months, "
    "currency, amount_xof, status, idempotency_key, provider_partner_id, "
    "provider_transaction_id, payment_method, fees_xof, failure_code, failure_message, "
    "created_at, updated_at, expires_at, paid_at, promo_code_id, discount_xof, "
    "catalog_amount_xof"
)

DOWNLOAD_QUOTAS_COLUMNS = (
    "id, listener_id, period_start, period_end, quota_limit, quota_used, created_at, updated_at"
)

DOWNLOAD_CONSUMPTIONS_COLUMNS = (
    "id, listener_id, edition_id, quota_id, idempotency_key, consumed_at"
)

PAYMENT_EVENTS_COLUMNS = (
    "id, provider, event_type, transaction_id, order_id, signature_valid, outcome, payload, "
    "received_at, processed_at"
)

RENDITIONS_COLUMNS = "id, asset_id, format, bitrate, status, storage_object_id"

TRANSCRIPTS_COLUMNS = (
    "id, asset_id, track_id, edition_id, status, model, language, language_probability, "
    "duration_ms, storage_object_id, summary_draft, reviewed_summary, error, created_at, "
    "updated_at"
)

TRANSCRIPT_SEGMENTS_COLUMNS = (
    "id, transcript_id, object_id, position, start_ms, end_ms, text"
)

CHAPTER_PROPOSALS_COLUMNS = (
    "id, edition_id, transcript_id, position, title, start_ms, end_ms, reason, status, "
    "decided_by, decided_at, created_at"
)

PROMO_CODES_COLUMNS = (
    "id, code, discount_type, discount_value, scope, plan_code, max_uses, uses_count, "
    "one_per_listener, starts_at, expires_at, active, created_at, updated_at"
)
