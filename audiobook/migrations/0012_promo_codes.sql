-- Promo codes and redemptions (SUB-06).
CREATE TABLE IF NOT EXISTS promo_codes (
  id UUID PRIMARY KEY,
  code TEXT NOT NULL UNIQUE,
  discount_type TEXT NOT NULL CHECK (discount_type IN ('percent', 'fixed')),
  discount_value INTEGER NOT NULL CHECK (discount_value > 0),
  scope TEXT NOT NULL DEFAULT 'all' CHECK (scope IN ('all', 'plan')),
  plan_code TEXT,
  max_uses INTEGER,
  uses_count INTEGER NOT NULL DEFAULT 0,
  one_per_listener BOOLEAN NOT NULL DEFAULT true,
  starts_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ,
  active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS promo_code_redemptions (
  id UUID PRIMARY KEY,
  promo_code_id UUID NOT NULL REFERENCES promo_codes(id) ON DELETE CASCADE,
  listener_id UUID NOT NULL REFERENCES listeners(id) ON DELETE CASCADE,
  order_id UUID REFERENCES payment_orders(id) ON DELETE SET NULL,
  redeemed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (promo_code_id, listener_id)
);

CREATE INDEX IF NOT EXISTS idx_promo_codes_code ON promo_codes(code);
CREATE INDEX IF NOT EXISTS idx_promo_redemptions_listener ON promo_code_redemptions(listener_id);

-- Add promo columns to payment_orders
ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS promo_code_id UUID REFERENCES promo_codes(id);
ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS discount_xof BIGINT NOT NULL DEFAULT 0 CHECK (discount_xof >= 0);
ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS catalog_amount_xof BIGINT;