-- Payments and subscriptions (SUB-01..04, PAY-01..06).
-- Money is integer XOF: KKiaPay only processes FCFA and never uses cents.

CREATE TABLE IF NOT EXISTS subscriptions (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  plan_code TEXT NOT NULL,
  plan_version TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active','past_due','canceled','expired')),
  current_period_start TIMESTAMPTZ NOT NULL,
  current_period_end TIMESTAMPTZ NOT NULL,
  auto_renew BOOLEAN NOT NULL DEFAULT false,
  provider TEXT NOT NULL DEFAULT 'kkiapay',
  provider_subscription_id TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (current_period_end > current_period_start)
);
CREATE INDEX IF NOT EXISTS idx_subscriptions_listener
  ON subscriptions(listener_id, status, current_period_end DESC);

CREATE TABLE IF NOT EXISTS payment_orders (
  id UUID PRIMARY KEY,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  subscription_id UUID REFERENCES subscriptions(id) ON DELETE SET NULL,
  provider TEXT NOT NULL DEFAULT 'kkiapay',
  plan_code TEXT NOT NULL,
  plan_version TEXT NOT NULL,
  period_months INTEGER NOT NULL CHECK (period_months > 0),
  currency TEXT NOT NULL DEFAULT 'XOF' CHECK (currency = 'XOF'),
  amount_xof BIGINT NOT NULL CHECK (amount_xof > 0),
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','paid','failed','expired','canceled','refunded')),
  idempotency_key TEXT NOT NULL,
  provider_partner_id TEXT NOT NULL,
  provider_transaction_id TEXT,
  payment_method TEXT NOT NULL DEFAULT '',
  fees_xof BIGINT NOT NULL DEFAULT 0 CHECK (fees_xof >= 0),
  failure_code TEXT NOT NULL DEFAULT '',
  failure_message TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL,
  paid_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_orders_idempotency
  ON payment_orders(listener_id, idempotency_key);
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_orders_partner
  ON payment_orders(provider, provider_partner_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_orders_transaction
  ON payment_orders(provider, provider_transaction_id)
  WHERE provider_transaction_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_payment_orders_listener
  ON payment_orders(listener_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payment_orders_status
  ON payment_orders(status, created_at);

CREATE TABLE IF NOT EXISTS payment_events (
  id UUID PRIMARY KEY,
  provider TEXT NOT NULL,
  event_type TEXT NOT NULL,
  transaction_id TEXT NOT NULL,
  order_id UUID REFERENCES payment_orders(id) ON DELETE SET NULL,
  signature_valid BOOLEAN NOT NULL,
  outcome TEXT NOT NULL DEFAULT 'received'
    CHECK (outcome IN ('received','duplicate','verified','rejected','failed','ignored')),
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_events_transaction_event
  ON payment_events(provider, transaction_id, event_type);
CREATE INDEX IF NOT EXISTS idx_payment_events_received
  ON payment_events(received_at DESC);
