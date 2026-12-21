-- Analytics projections (DOM-12). Reconstructible from events.
CREATE TABLE IF NOT EXISTS fact_listening_daily (
  pseudonymous_listener_id TEXT NOT NULL,
  edition_id UUID NOT NULL,
  day DATE NOT NULL,
  listening_ms BIGINT NOT NULL DEFAULT 0,
  sessions_started INTEGER NOT NULL DEFAULT 0,
  completions INTEGER NOT NULL DEFAULT 0,
  unique_listeners INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (pseudonymous_listener_id, edition_id, day)
);
CREATE TABLE IF NOT EXISTS fact_catalog_daily (
  edition_id UUID NOT NULL,
  day DATE NOT NULL,
  views INTEGER NOT NULL DEFAULT 0,
  starts INTEGER NOT NULL DEFAULT 0,
  completions INTEGER NOT NULL DEFAULT 0,
  searches INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (edition_id, day)
);
CREATE TABLE IF NOT EXISTS fact_commerce_daily (
  day DATE NOT NULL,
  currency TEXT NOT NULL,
  gross_minor BIGINT NOT NULL DEFAULT 0,
  refunds_minor BIGINT NOT NULL DEFAULT 0,
  net_minor BIGINT NOT NULL DEFAULT 0,
  subscriptions_started INTEGER NOT NULL DEFAULT 0,
  subscriptions_canceled INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, currency)
);
CREATE TABLE IF NOT EXISTS fact_access_daily (
  day DATE NOT NULL,
  reason_code TEXT NOT NULL,
  allow_count INTEGER NOT NULL DEFAULT 0,
  deny_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, reason_code)
);