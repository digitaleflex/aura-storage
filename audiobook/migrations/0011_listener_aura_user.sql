-- Canonical AURA account (public portal users.id) for this listener.
-- One listener per AURA account and vice versa, NULL until the first SSO login.
ALTER TABLE listeners ADD COLUMN IF NOT EXISTS aura_user_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_listeners_aura_user
  ON listeners(aura_user_id) WHERE aura_user_id IS NOT NULL;
