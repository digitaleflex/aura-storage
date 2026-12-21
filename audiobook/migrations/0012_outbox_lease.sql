-- Lease for in-flight outbox deliveries.
--
-- A worker stamps locked_at when it claims an event. If the worker crashes or
-- is redeployed mid-batch the row would otherwise stay 'processing' forever;
-- the claim query requeues a lease older than ten minutes instead.
ALTER TABLE outbox_events ADD COLUMN IF NOT EXISTS locked_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_outbox_processing_lease
  ON outbox_events(status, locked_at)
  WHERE status = 'processing';
