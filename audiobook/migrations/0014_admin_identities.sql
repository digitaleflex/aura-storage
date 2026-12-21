-- Admin identities and roles (doc 05 permissions matrix).
CREATE TABLE IF NOT EXISTS admin_identities (
  id UUID PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL CHECK (role IN (
    'support','editor','validator','rights','finance','moderator',
    'security_auditor','admin'
  )),
  active BOOLEAN NOT NULL DEFAULT true,
  step_up_required BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_admin_identities_role ON admin_identities(role);
CREATE INDEX IF NOT EXISTS idx_admin_identities_active ON admin_identities(active) WHERE active = true;