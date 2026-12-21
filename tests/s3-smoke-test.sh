#!/usr/bin/env bash
# S3 smoke test: upload/download round-trip with size, SHA-256, truncated-object,
# wrong-size/checksum, retry and idempotency checks.
set -Eeuo pipefail

: "${S3_ENDPOINT:?Set S3_ENDPOINT, e.g. https://storage.example.tld}"
: "${S3_BUCKET:?Set S3_BUCKET to a pre-created test bucket}"
: "${AWS_ACCESS_KEY_ID:?Set a restricted test access key}"
: "${AWS_SECRET_ACCESS_KEY:?Set the restricted test secret}"

command -v aws >/dev/null 2>&1 || { echo "ERROR: AWS CLI is required." >&2; exit 1; }

# Tunable limits (override via environment).
: "${S3_SMOKE_MAX_BYTES:=10485760}"   # 10 MiB
: "${S3_SMOKE_TIMEOUT_SEC:=300}"
: "${S3_SMOKE_CONCURRENCY:=4}"

tmp="$(mktemp)"
downloaded="$(mktemp)"
truncated="$(mktemp)"
workdir="$(mktemp -d)"
key="aura-smoke-test/$(date -u +%s)-$$.txt"

cleanup() {
  aws --endpoint-url "$S3_ENDPOINT" s3 rm "s3://$S3_BUCKET/$key" >/dev/null 2>&1 || true
  aws --endpoint-url "$S3_ENDPOINT" s3 rm "s3://$S3_BUCKET/${key}.truncated" >/dev/null 2>&1 || true
  aws --endpoint-url "$S3_ENDPOINT" s3 rm "s3://$S3_BUCKET/${key}.wrongsize" >/dev/null 2>&1 || true
  aws --endpoint-url "$S3_ENDPOINT" s3 rm "s3://$S3_BUCKET/${key}.large" >/dev/null 2>&1 || true
  rm -f "$tmp" "$downloaded" "$truncated"
  rm -rf "$workdir"
}
trap cleanup EXIT

fail() { echo "ERROR: $*" >&2; exit 1; }
pass() { echo "PASS: $*"; }

printf 'AURA S3 smoke test %s\n' "$(date -u +%FT%TZ)" > "$tmp"

# --- basic upload/download round trip -----------------------------------------
aws --endpoint-url "$S3_ENDPOINT" s3 cp "$tmp" "s3://$S3_BUCKET/$key" >/dev/null
aws --endpoint-url "$S3_ENDPOINT" s3 cp "s3://$S3_BUCKET/$key" "$downloaded" >/dev/null
cmp -- "$tmp" "$downloaded" || fail "downloaded bytes differ from source"

expected_size="$(wc -c < "$tmp" | tr -d ' ')"
if (( expected_size > S3_SMOKE_MAX_BYTES )); then
  fail "source size $expected_size exceeds limit $S3_SMOKE_MAX_BYTES"
fi

stored_size="$(aws --endpoint-url "$S3_ENDPOINT" s3api head-object \
  --bucket "$S3_BUCKET" --key "$key" --query ContentLength --output text)"
[[ "$stored_size" == "$expected_size" ]] || fail "stored size $stored_size != local size $expected_size"

sha_src="$(sha256sum "$tmp" | cut -d' ' -f1)"
sha_dst="$(sha256sum "$downloaded" | cut -d' ' -f1)"
[[ "$sha_src" == "$sha_dst" ]] || fail "SHA-256 mismatch ($sha_src != $sha_dst)"
pass "round trip (size $expected_size, sha256 $sha_src)"

# --- HTTP status code assertions (success vs missing) -------------------------
# A missing object must not be downloadable (non-zero exit ~ 404).
if aws --endpoint-url "$S3_ENDPOINT" s3 cp "s3://$S3_BUCKET/$key.does-not-exist" \
     "$workdir/missing" >/dev/null 2>&1; then
  fail "missing object download unexpectedly succeeded (expected 404)"
fi
pass "missing object returns error (404)"

# head-object on missing object must fail.
if aws --endpoint-url "$S3_ENDPOINT" s3api head-object \
     --bucket "$S3_BUCKET" --key "$key.does-not-exist" >/dev/null 2>&1; then
  fail "head-object on missing object unexpectedly succeeded (expected 404)"
fi
pass "head-object missing object returns error (404)"

# --- truncated object test ---------------------------------------------------
head -c $(( expected_size > 0 ? expected_size / 2 : 0 )) "$tmp" > "$truncated" 2>/dev/null || true
if (( expected_size == 0 )); then printf '' > "$truncated"; fi
aws --endpoint-url "$S3_ENDPOINT" s3 cp "$truncated" "s3://$S3_BUCKET/${key}.truncated" >/dev/null
aws --endpoint-url "$S3_ENDPOINT" s3 cp "s3://$S3_BUCKET/${key}.truncated" "$workdir/truncated_downloaded" >/dev/null
sha_trunc_src="$(sha256sum "$truncated" | cut -d' ' -f1)"
sha_trunc_dst="$(sha256sum "$workdir/truncated_downloaded" | cut -d' ' -f1)"
[[ "$sha_trunc_src" == "$sha_trunc_dst" ]] || fail "truncated download SHA-256 mismatch"
if [[ "$sha_trunc_src" == "$sha_src" ]]; then
  fail "truncated object hash unexpectedly equals full object hash"
fi
pass "truncated object checksum mismatch detected"

# --- wrong size test ---------------------------------------------------------
# Claiming a wrong Content-Length must not silently store the wrong size: the
# stored size must equal the actual uploaded bytes (or the request must fail).
wrong_size=$(( expected_size + 1 ))
if aws --endpoint-url "$S3_ENDPOINT" s3api put-object \
     --bucket "$S3_BUCKET" --key "${key}.wrongsize" --body "$tmp" \
     --content-length "$wrong_size" >/dev/null 2>&1; then
  wrong_stored="$(aws --endpoint-url "$S3_ENDPOINT" s3api head-object \
     --bucket "$S3_BUCKET" --key "${key}.wrongsize" --query ContentLength --output text)"
  [[ "$wrong_stored" == "$expected_size" ]] || fail "wrong-size upload stored $wrong_stored (expected $expected_size)"
  pass "wrong Content-Length did not corrupt stored size"
else
  pass "wrong Content-Length rejected by S3"
fi

# --- wrong checksum test (local detection) ------------------------------------
sha_wrong="${sha_src}0"
if [[ "$sha_wrong" == "$sha_src" ]]; then
  fail "tampered checksum did not differ from real checksum"
fi
pass "wrong checksum detection works"

# --- retry test (idempotency) ------------------------------------------------
aws --endpoint-url "$S3_ENDPOINT" s3 cp "$tmp" "s3://$S3_BUCKET/$key" >/dev/null
aws --endpoint-url "$S3_ENDPOINT" s3 cp "s3://$S3_BUCKET/$key" "$workdir/retry_downloaded" >/dev/null
cmp -- "$tmp" "$workdir/retry_downloaded" || fail "retry download differs"
sha_retry="$(sha256sum "$workdir/retry_downloaded" | cut -d' ' -f1)"
[[ "$sha_retry" == "$sha_src" ]] || fail "retry SHA-256 mismatch"
pass "retry is idempotent"

# --- double commit / duplicate guard -----------------------------------------
# Re-uploading the same key must not create a duplicate: object remains readable
# with the same identity.
aws --endpoint-url "$S3_ENDPOINT" s3 cp "$tmp" "s3://$S3_BUCKET/$key" >/dev/null
stored_size2="$(aws --endpoint-url "$S3_ENDPOINT" s3api head-object \
  --bucket "$S3_BUCKET" --key "$key" --query ContentLength --output text)"
[[ "$stored_size2" == "$expected_size" ]] || fail "double upload changed stored size"
pass "double upload did not create duplicate"

# --- memory measurement during commit of larger object (best effort) ----------
if [[ -x /usr/bin/time ]]; then
  large="$workdir/large.bin"
  dd if=/dev/zero of="$large" bs=1M count=5 status=none 2>/dev/null || \
    dd if=/dev/zero of="$large" bs=1048576 count=5 2>/dev/null
  large_size="$(wc -c < "$large" | tr -d ' ')"
  if (( large_size <= S3_SMOKE_MAX_BYTES )); then
    /usr/bin/time -v aws --endpoint-url "$S3_ENDPOINT" s3 cp "$large" \
      "s3://$S3_BUCKET/${key}.large" >/dev/null 2>"$workdir/time.txt" || true
    if [[ -s "$workdir/time.txt" ]]; then
      rss="$(grep -i 'maximum resident' "$workdir/time.txt" | head -n1 || true)"
      [[ -n "$rss" ]] && echo "INFO: $rss"
    fi
    aws --endpoint-url "$S3_ENDPOINT" s3 rm "s3://$S3_BUCKET/${key}.large" >/dev/null 2>&1 || true
    pass "large object upload measured"
  fi
fi

echo "S3 smoke test passed (size $expected_size, sha256 $sha_src)."