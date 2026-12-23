-- Explainable discovery feedback: dismissals and display/click/play events (#510).

CREATE TABLE IF NOT EXISTS listener_recommendation_dismissals (
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('author','category','reason')),
  value TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (listener_id, kind, value)
);
CREATE INDEX IF NOT EXISTS idx_recommendation_dismissals_listener
  ON listener_recommendation_dismissals(listener_id, created_at DESC);

CREATE TABLE IF NOT EXISTS recommendation_events (
  id BIGSERIAL PRIMARY KEY,
  listener_id UUID REFERENCES listeners(id) ON DELETE CASCADE,
  edition_id UUID REFERENCES editions(id) ON DELETE SET NULL,
  event TEXT NOT NULL CHECK (event IN ('impression','click','play')),
  section TEXT NOT NULL DEFAULT '',
  reason TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_recommendation_events_listener
  ON recommendation_events(listener_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_recommendation_events_edition
  ON recommendation_events(edition_id, event);
