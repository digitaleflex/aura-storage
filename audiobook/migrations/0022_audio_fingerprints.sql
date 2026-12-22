-- Chromaprint audio fingerprints for near-duplicate detection (issue #508).
-- One row per asset and per analysis window (start/middle/end). `fp` stores
-- the raw 32-bit sub-fingerprints as big-endian unsigned integers. Keeping the
-- full sequence (instead of a single hash) lets comparison tolerate a shift
-- and re-encoding. `duration_ms` duplicates assets.duration_ms on purpose so
-- the +/-5 % preselection can run on this table alone.
CREATE TABLE IF NOT EXISTS audio_fingerprints (
  asset_id UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
  "window" TEXT NOT NULL,
  fp BYTEA NOT NULL,
  value_count INTEGER NOT NULL DEFAULT 0,
  duration_ms INTEGER,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (asset_id, "window")
);
CREATE INDEX IF NOT EXISTS idx_audio_fingerprints_duration
  ON audio_fingerprints(duration_ms);
