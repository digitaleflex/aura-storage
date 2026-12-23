-- 0025: AURA Mind persistence - private listener notes and audio bookmarks.
-- Additive only: new tables, no change to existing ones. Soft-delete keeps
-- personal content recoverable and is consistent with other listener data
-- (library_entries.removed_at, listeners.deleted_at).

CREATE TABLE IF NOT EXISTS listening_notes (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  edition_id UUID NOT NULL REFERENCES editions(id) ON DELETE CASCADE,
  chapter_id UUID REFERENCES chapters(id) ON DELETE SET NULL,
  position_ms BIGINT NOT NULL DEFAULT 0 CHECK (position_ms >= 0),
  body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 10000),
  tags JSONB NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(tags) = 'array' AND jsonb_array_length(tags) <= 10),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_listening_notes_listener
  ON listening_notes(listener_id, updated_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_listening_notes_edition
  ON listening_notes(listener_id, edition_id) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS listening_bookmarks (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  edition_id UUID NOT NULL REFERENCES editions(id) ON DELETE CASCADE,
  chapter_id UUID REFERENCES chapters(id) ON DELETE SET NULL,
  position_ms BIGINT NOT NULL CHECK (position_ms >= 0),
  label TEXT NOT NULL DEFAULT '' CHECK (length(label) <= 200),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_listening_bookmarks_listener
  ON listening_bookmarks(listener_id, updated_at DESC) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_listening_bookmarks_edition
  ON listening_bookmarks(listener_id, edition_id) WHERE deleted_at IS NULL;
