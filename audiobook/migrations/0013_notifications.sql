-- Notifications (DOM-10) and outbox consumption support.
CREATE TABLE IF NOT EXISTS notifications (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  type TEXT NOT NULL,
  category TEXT NOT NULL CHECK (category IN ('transactional','security','product','marketing')),
  channel TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued','sending','sent','failed','read')),
  dedupe_key TEXT NOT NULL,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  sent_at TIMESTAMPTZ,
  read_at TIMESTAMPTZ,
  UNIQUE (listener_id, dedupe_key)
);
CREATE INDEX IF NOT EXISTS idx_notifications_listener
  ON notifications(listener_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_status
  ON notifications(status, created_at);