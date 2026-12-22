-- Renditions (variants) and audio processing jobs.
-- Tracks generated variants for an asset. Jobs are enqueued via outbox on asset commit.

CREATE TABLE IF NOT EXISTS renditions (
  id UUID PRIMARY KEY,
  asset_id UUID NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
  format TEXT NOT NULL,
  bitrate INTEGER,
  status TEXT NOT NULL DEFAULT 'queued',
  storage_object_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_renditions_asset ON renditions(asset_id);
CREATE INDEX IF NOT EXISTS idx_renditions_status ON renditions(status);
