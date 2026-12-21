# S3 smoke test procedure

## Real S3 (deployed stack)

```bash
S3_ENDPOINT=https://storage.example.tld \
S3_BUCKET=aura-smoke-test \
AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... \
bash tests/s3-smoke-test.sh
```

Requirements: AWS CLI v2, a pre-created test bucket with a restricted key.

The script verifies:
- required variables fail fast when unset
- upload/download round trip (cmp)
- stored size equals local size (ContentLength)
- SHA-256 equality between source and download
- missing object returns an error (404)
- truncated object is detected via checksum mismatch
- wrong Content-Length does not corrupt stored size
- wrong checksum detection
- retry/idempotency on the same key
- no duplicate on repeated upload
- memory usage during large-object upload (when `/usr/bin/time` exists)

Tunable limits: `S3_SMOKE_MAX_BYTES`, `S3_SMOKE_TIMEOUT_SEC`, `S3_SMOKE_CONCURRENCY`.

Cleanup runs automatically via trap.

## Offline / CI (mock)

```bash
bash tests/s3-smoke-test-mock.sh
# or
bash tests/test-s3-smoke-mock.sh
```

No network, no real endpoint; a stub `aws` emulates S3 in a temp directory.

## Variable validation regression

```bash
bash tests/test-s3-smoke-validation.sh
```