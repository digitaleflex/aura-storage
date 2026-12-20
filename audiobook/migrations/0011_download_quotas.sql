-- Download quotas per listener per period (SUB-04).
CREATE TABLE IF NOT EXISTS download_quotas (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  period_start TIMESTAMPTZ NOT NULL,
  period_end TIMESTAMPTZ NOT NULL,
  quota_limit INTEGER NOT NULL CHECK (quota_limit > 0),
  quota_used INTEGER NOT NULL DEFAULT 0 CHECK (quota_used >= 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (listener_id, period_start)
);

CREATE TABLE IF NOT EXISTS download_consumptions (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  edition_id UUID NOT NULL,
  quota_id UUID NOT NULL REFERENCES download_quotas(id) ON DELETE CASCADE,
  idempotency_key TEXT NOT NULL,
  consumed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (listener_id, edition_id, quota_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_download_quotas_listener
  ON download_quotas(listener_id, period_start DESC);
CREATE INDEX IF NOT EXISTS idx_download_consumptions_quota
  ON download_consumptions(quota_id);