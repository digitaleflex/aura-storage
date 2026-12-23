"""Signed subscription mirror pushed by the audiobook service.

The audiobook service is the commercial source (KKiaPay checkout and
subscriptions); the portal only needs to know whether an AURA account currently
has an active plan. The event carries no payment data, and the row is keyed by
``users.id`` so an entitlement follows the account across e-mail changes.
"""
import json
import logging
import time

from fastapi import APIRouter, HTTPException, Request, Response

from .config import settings
from .service_auth import verify_signature
from .store import repo

logger = logging.getLogger(__name__)
router = APIRouter()

PLAN_CODES = frozenset({"essentiel", "plus", "premium"})
STATUSES = frozenset({"active", "inactive"})
# A signed event is still untrusted input: a period_end far in the future
# would otherwise grant a plan forever (a bad clock or a compromised sender).
MAX_PERIOD_END_AHEAD_SECONDS = 10 * 365 * 24 * 60 * 60


def _invalid() -> HTTPException:
    return HTTPException(status_code=400, detail="invalid payload")


@router.post("/api/v1/internal/subscription-entitlements", status_code=204)
async def sync_subscription_entitlement(request: Request):
    """Store the latest subscription state of an AURA account.

    The caller signs the exact body with the dedicated subscription secret;
    the timestamp is part of the signature and is checked against the clock.
    """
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
    except (ValueError, UnicodeDecodeError):
        raise _invalid() from None
    if not isinstance(payload, dict):
        raise _invalid()

    user_id = str(payload.get("aura_user_id") or "").strip()
    plan_code = str(payload.get("plan_code") or "").strip().lower()
    status = str(payload.get("status") or "").strip().lower()
    event_id = str(payload.get("event_id") or "").strip()
    email = str(payload.get("email") or "").strip()
    raw_period_end = payload.get("period_end")
    if isinstance(raw_period_end, bool) or raw_period_end is None:
        raise _invalid()
    try:
        period_end = int(raw_period_end)
    except (TypeError, ValueError):
        raise _invalid() from None
    if (
        not user_id
        or not event_id
        or plan_code not in PLAN_CODES
        or status not in STATUSES
        or period_end <= 0
        or period_end > int(time.time()) + MAX_PERIOD_END_AHEAD_SECONDS
    ):
        raise _invalid()

    if repo.get_user(user_id) is None:
        # Nothing is stored for an account that does not exist (an e-mail is
        # not enough to guess one). The log deliberately carries no user id or
        # address: only the fact that an event was dropped.
        logger.warning("subscription entitlement ignored: unknown AURA account")
        return Response(status_code=204)

    repo.upsert_subscription_entitlement(
        user_id, email, plan_code, status, period_end, event_id, repo.now(),
    )
    return Response(status_code=204)
