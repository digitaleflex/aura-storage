-- Store the presigned download URL on the lease (BR-OFF-*).
ALTER TABLE download_leases ADD COLUMN IF NOT EXISTS download_url TEXT;
ALTER TABLE download_leases ADD COLUMN IF NOT EXISTS content_type TEXT;
ALTER TABLE download_leases ADD COLUMN IF NOT EXISTS size_bytes BIGINT;