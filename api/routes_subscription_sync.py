"""Server-to-server mirror of paid audiobook subscriptions.

The audiobook service owns subscriptions; the public portal only needs to
know whether an e-mail currently has a paid period, to grant its premium
capability (downloads). This is not a browser API: there is no session, no
cookie and no M2M object scope involved. The payload is signed with a shared
secret (HMAC-SHA256 over ``timestamp.body``) and bounded in time, so a leaked
request cannot be replayed later or altered in transit.

The portal stores no payment data: plan code, status, period end and an
idempotent event id only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

from fastapi import APIRouter, HTTPException, Request, Response

from .config import settings
from .store import repo

from .ids import canonical_id as _canonical_id, object_scope as _object_scope

router = APIRouter()

# Plan codes sold by the audiobook service (audiobook/commercial.py). Every
# paid plan grants the portal's premium capability; an unknown code is refused
# rather than silently granting or revoking access.
PAID_PLAN_CODES = frozenset({"essentiel", "plus", "premium"})
SYNC_STATUSES = frozenset({"active", "inactive"})


def signature_for(secret: str, timestamp: str, body: bytes) -> str:
    """Hex HMAC-SHA256 of ``timestamp.body`` (same scheme on both services)."""
    message = timestamp.encode("utf-8") + b"." + body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_signature(
    secret: str, timestamp: str, body: bytes, signature: str,
    *, now: int | None = None, skew: int = 300,
) -> bool:
    """Constant-time check of a signed sync event, including clock skew."""
    if not secret or not timestamp or not signature:
        return False
    try:
        sent_at = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = int(time.time()) if now is None else int(now)
    if abs(current - sent_at) > skew:
        return False
    expected = signature_for(secret, timestamp, body)
    return hmac.compare_digest(expected, signature.strip().lower())


@router.post("/api/v1/internal/subscription-entitlements", status_code=204)
async def sync_subscription_entitlement(request: Request) -> Response:
    if not settings.subscription_sync_secret:
        raise HTTPException(status_code=503, detail="subscription sync disabled")
    body = await request.body()
    timestamp = request.headers.get("x-aura-timestamp", "")
    signature = request.headers.get("x-aura-signature", "")
    if not verify_signature(
        settings.subscription_sync_secret, timestamp, body, signature,
        skew=settings.subscription_sync_skew,
    ):
        raise HTTPException(status_code=401, detail="invalid signature")
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(status_code=400, detail="invalid payload") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="invalid payload")
    email = str(payload.get("email") or "").strip().lower()
    plan_code = str(payload.get("plan_code") or "").strip().lower()
    status = str(payload.get("status") or "").strip().lower()
    event_id = str(payload.get("event_id") or "").strip()
    try:
        period_end = int(payload.get("period_end") or 0)
    except (TypeError, ValueError):
        period_end = 0
    if (
        "@" not in email or len(email) > 320
        or plan_code not in PAID_PLAN_CODES
        or status not in SYNC_STATUSES
        or period_end <= 0 or not event_id or len(event_id) > 200
    ):
        raise HTTPException(status_code=400, detail="invalid payload")
    repo.upsert_subscription_entitlement(
        email, plan_code, status, period_end, event_id, int(time.time())
    )
    return Response(status_code=204)
