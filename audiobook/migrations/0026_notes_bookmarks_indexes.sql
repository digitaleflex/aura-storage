-- 0026: align notes/bookmarks indexes with the real list queries.
-- Non-destructive: only indexes are dropped and recreated, no listener data.
-- Notes are listed by updated_at DESC then id, bookmarks by position_ms,
-- created_at DESC then id (stable ordering for keyset-friendly pagination).

DROP INDEX IF EXISTS idx_listening_notes_listener;
CREATE INDEX IF NOT EXISTS idx_listening_notes_listener
  ON listening_notes(listener_id, updated_at DESC, id) WHERE deleted_at IS NULL;

DROP INDEX IF EXISTS idx_listening_bookmarks_listener;
CREATE INDEX IF NOT EXISTS idx_listening_bookmarks_listener
  ON listening_bookmarks(listener_id, position_ms, created_at DESC, id)
  WHERE deleted_at IS NULL;
