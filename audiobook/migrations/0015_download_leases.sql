-- Offline download leases (BR-OFF-*).
CREATE TABLE IF NOT EXISTS download_leases (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  edition_id UUID NOT NULL,
  asset_id UUID,
  device_id UUID,
  status TEXT NOT NULL CHECK (status IN ('active','revoked','expired')),
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_download_leases_listener ON download_leases(listener_id, status);
CREATE INDEX IF NOT EXISTS idx_download_leases_edition ON download_leases(edition_id);