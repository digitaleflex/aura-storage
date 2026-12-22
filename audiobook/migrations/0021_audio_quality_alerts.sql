-- Audio quality metrics and alerts (issue #496).
CREATE TABLE IF NOT EXISTS audio_quality_alerts (
  id UUID PRIMARY KEY,
  asset_id UUID REFERENCES assets(id) ON DELETE CASCADE,
  metric TEXT NOT NULL,
  value DOUBLE PRECISION,
  threshold DOUBLE PRECISION,
  severity TEXT NOT NULL DEFAULT 'warning',
  message TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audio_quality_alerts_asset ON audio_quality_alerts(asset_id);
CREATE INDEX IF NOT EXISTS idx_audio_quality_alerts_metric ON audio_quality_alerts(metric);