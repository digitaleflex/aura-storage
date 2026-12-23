-- Automatic transcription (Whisper), searchable transcript and chapter proposals.
--
-- A transcript belongs to one audio asset (and, when known, the track/edition
-- it is played from). Segments are timestamped and indexed with PostgreSQL
-- full-text search so a passage can be found and linked back to playback.
-- Chapter proposals are never applied automatically: an administrator must
-- review each one.

CREATE TABLE IF NOT EXISTS transcripts (
  id UUID PRIMARY KEY,
  asset_id UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
  track_id UUID REFERENCES tracks(id) ON DELETE SET NULL,
  edition_id UUID REFERENCES editions(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'queued'
    CHECK (status IN ('queued','processing','ready','failed')),
  model TEXT NOT NULL DEFAULT '',
  language TEXT NOT NULL DEFAULT '',
  language_probability DOUBLE PRECISION,
  duration_ms BIGINT NOT NULL DEFAULT 0,
  storage_object_id TEXT,
  summary_draft TEXT NOT NULL DEFAULT '',
  reviewed_summary TEXT NOT NULL DEFAULT '',
  error TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (asset_id)
);
CREATE INDEX IF NOT EXISTS idx_transcripts_status ON transcripts(status);
CREATE INDEX IF NOT EXISTS idx_transcripts_edition ON transcripts(edition_id);

CREATE TABLE IF NOT EXISTS transcript_segments (
  id BIGSERIAL PRIMARY KEY,
  transcript_id UUID NOT NULL REFERENCES transcripts(id) ON DELETE CASCADE,
  object_id TEXT NOT NULL,
  position INTEGER NOT NULL DEFAULT 0,
  start_ms BIGINT NOT NULL,
  end_ms BIGINT NOT NULL,
  text TEXT NOT NULL,
  CHECK (end_ms >= start_ms)
);
CREATE INDEX IF NOT EXISTS idx_transcript_segments_transcript
  ON transcript_segments(transcript_id, start_ms);
CREATE INDEX IF NOT EXISTS idx_transcript_segments_object
  ON transcript_segments(object_id);
-- Expression index: the query must use the exact same expression.
CREATE INDEX IF NOT EXISTS idx_transcript_segments_search
  ON transcript_segments USING GIN (to_tsvector('french', text));

CREATE TABLE IF NOT EXISTS chapter_proposals (
  id UUID PRIMARY KEY,
  edition_id UUID NOT NULL REFERENCES editions(id) ON DELETE CASCADE,
  transcript_id UUID REFERENCES transcripts(id) ON DELETE SET NULL,
  position INTEGER NOT NULL DEFAULT 0,
  title TEXT NOT NULL DEFAULT '',
  start_ms BIGINT NOT NULL,
  end_ms BIGINT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','approved','rejected')),
  decided_by TEXT NOT NULL DEFAULT '',
  decided_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (end_ms > start_ms)
);
CREATE INDEX IF NOT EXISTS idx_chapter_proposals_edition
  ON chapter_proposals(edition_id, status, start_ms);
