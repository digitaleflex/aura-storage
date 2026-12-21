#!/usr/bin/env bash
# Offline (mock) companion to tests/s3-smoke-test.sh for CI.
# Runs the full smoke script against a stub `aws` that emulates S3 in a temp dir.
set -Euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT_DIR"

workdir="$(mktemp -d)"
trap 'rm -rf "$workdir"' EXIT

mkdir -p "$workdir/bin"
export STUB_STAGE_FILE="$workdir/staged.txt"

cat > "$workdir/bin/aws" <<'STUB'
#!/usr/bin/env bash
set -Euo pipefail
args=("$@")
# rm
for i in "${!args[@]}"; do
  if [[ "${args[$i]}" == "rm" ]]; then
    rm -f "$STUB_STAGE_FILE"
    exit 0
  fi
done
# cp
for i in "${!args[@]}"; do
  if [[ "${args[$i]}" == "cp" ]]; then
    src="${args[$((i + 1))]}"
    dst="${args[$((i + 2))]}"
    if [[ "$dst" == s3://* ]]; then
      if [[ "$src" == *does-not-exist* ]]; then exit 1; fi
      cp -- "$src" "$STUB_STAGE_FILE"
      exit 0
    fi
    if [[ "$src" == s3://* ]]; then
      if [[ "$src" == *does-not-exist* ]] || [[ ! -f "$STUB_STAGE_FILE" ]]; then
        exit 1
      fi
      cp -- "$STUB_STAGE_FILE" "$dst"
      exit 0
    fi
  fi
done
# s3api
for i in "${!args[@]}"; do
  if [[ "${args[$i]}" == "s3api" ]]; then
    sub="${args[$((i + 1))]}"
    if [[ "$sub" == "head-object" ]]; then
      keyval=""
      for ((j=0; j<${#args[@]}; j++)); do
        if [[ "${args[$j]}" == "--key" ]]; then keyval="${args[$((j + 1))]}"; fi
      done
      if [[ "$keyval" == *does-not-exist* ]] || [[ ! -f "$STUB_STAGE_FILE" ]]; then
        exit 1
      fi
      wc -c < "$STUB_STAGE_FILE" | tr -d ' '
      exit 0
    fi
    if [[ "$sub" == "put-object" ]]; then
      for ((j=0; j<${#args[@]}; j++)); do
        if [[ "${args[$j]}" == "--body" ]]; then
          cp -- "${args[$((j + 1))]}" "$STUB_STAGE_FILE"
          exit 0
        fi
      done
      exit 0
    fi
  fi
done
exit 0
STUB
chmod +x "$workdir/bin/aws"

if PATH="$workdir/bin:$PATH" \
   S3_ENDPOINT=https://example.invalid S3_BUCKET=b AWS_ACCESS_KEY_ID=k AWS_SECRET_ACCESS_KEY=s \
   S3_SMOKE_MAX_BYTES=10485760 bash tests/s3-smoke-test.sh; then
  echo "PASS: mock smoke test passed"
  exit 0
else
  echo "FAIL: mock smoke test failed" >&2
  exit 1
fi