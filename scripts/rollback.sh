#!/usr/bin/env bash
# Rollback to the previous frontend release and redeploy.
#
# Usage:
#   ./scripts/rollback.sh              # roll back to the previous release
#   ./scripts/rollback.sh <release>    # roll back to a specific release name
#
# The script swaps the `current` symlink to the target release, then runs
# the post-flight checks from deploy.sh to verify the rollback.
set -Eeuo pipefail
ROOT_DIR="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT_DIR"
set -a
# shellcheck disable=SC1091
source .env
set +a

AURA_RELEASES_DIR="${AURA_RELEASES_DIR:-${AURA_DATA_DIR}/releases}"
AURA_RELEASES_DIR="$(cd "${AURA_RELEASES_DIR}" && pwd)"

CURRENT_NAME="$(basename "$(readlink -f "${AURA_RELEASES_DIR%/}/current")")"
echo "Current release: ${CURRENT_NAME}"

# Determine target release
if [[ $# -ge 1 ]]; then
  TARGET_NAME="$1"
else
  # Previous release = second entry in reverse-chronological sort
  mapfile -t RELEASE_NAMES < <(
    find "${AURA_RELEASES_DIR}" -mindepth 1 -maxdepth 1 -type d -name 'web-*' \
      -printf '%f\n' | sort -r
  )
  if (( ${#RELEASE_NAMES[@]} < 2 )); then
    echo "ERROR: no previous release to roll back to." >&2
    exit 1
  fi
  TARGET_NAME="${RELEASE_NAMES[1]}"
fi

TARGET_DIR="${AURA_RELEASES_DIR%/}/${TARGET_NAME}"
if [[ ! -d "${TARGET_DIR}" ]]; then
  echo "ERROR: target release not found: ${TARGET_DIR}" >&2
  echo "Available releases:" >&2
  find "${AURA_RELEASES_DIR}" -mindepth 1 -maxdepth 1 -type d -name 'web-*' -printf '  %f\n' >&2
  exit 1
fi

if [[ "${TARGET_NAME}" == "${CURRENT_NAME}" ]]; then
  echo "ERROR: target is already the current release." >&2
  exit 1
fi

echo "Rolling back to: ${TARGET_NAME}"
ln -sfn "${TARGET_DIR}" "${AURA_RELEASES_DIR%/}/current.tmp"
mv -Tf "${AURA_RELEASES_DIR%/}/current.tmp" "${AURA_RELEASES_DIR%/}/current"
AURA_WEB_DIST_DIR="$(readlink -f "${AURA_RELEASES_DIR%/}/current")"
export AURA_WEB_DIST_DIR

# Recreate app and s3-landing with the old release
echo "Recreating app and s3-landing services"
docker compose up -d --wait --wait-timeout 180 --force-recreate app s3-landing

# Verify
APP_DOMAIN_VALUE="$(grep -E '^APP_DOMAIN=' "${ROOT_DIR}/.env" | head -1 | cut -d= -f2- | tr -d '"' | tr -d "'")"
if [[ -n "${APP_DOMAIN_VALUE}" ]]; then
  SERVED_CSP=""
  for _ in $(seq 1 60); do
    SERVED_CSP="$(curl -sI --resolve "${APP_DOMAIN_VALUE}:443:127.0.0.1" "https://${APP_DOMAIN_VALUE}/" 2>/dev/null | grep -i 'content-security-policy' || true)"
    [[ -n "${SERVED_CSP}" ]] && break
    sleep 2
  done
  if [[ -z "${SERVED_CSP}" ]]; then
    echo "ERROR: rollback failed — no CSP served after rollback." >&2
    exit 1
  fi
  echo "Rollback verified: CSP served on https://${APP_DOMAIN_VALUE}/"
fi

echo "Rollback complete: ${CURRENT_NAME} → ${TARGET_NAME}"