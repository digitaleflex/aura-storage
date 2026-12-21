"""Push portal subscription state to the AURA account mirror.

The audiobook service owns the commercial subscription; AURA keeps only the
resulting entitlement, keyed by the AURA account id. Delivery is best effort:
a network or HTTP failure is logged and reported as ``False``, never raised,
because a mirror outage must never block a paid order.
"""
from __future__ import annotations

import logging

from .service_auth import post_signed_json

logger = logging.getLogger(__name__)

SUBSCRIPTION_ENTITLEMENTS_PATH = "/api/v1/internal/subscription-entitlements"


class AuraSubscriptionSync:
    """Signed client for the portal's subscription mirror endpoint."""

    def __init__(self, base_url: str, secret: str) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.secret = secret or ""
        # Last failure, formatted with the HTTP status and error code when the
        # transport provided them. The outbox worker stores it in last_error so
        # a 400 (payload), a 401 (secret) and a 500 (portal) stay distinguishable.
        self.last_error = ""

    def push(
        self,
        *,
        aura_user_id: str,
        email: str,
        plan_code: str,
        status: str,
        period_end: int,
        event_id: str,
    ) -> bool:
        """Send one entitlement event. Returns ``False`` on any failure."""
        self.last_error = ""
        if not self.base_url or not self.secret:
            self.last_error = "AURA subscription mirror is not configured"
            logger.warning(self.last_error)
            return False
        try:
            post_signed_json(
                self.base_url,
                SUBSCRIPTION_ENTITLEMENTS_PATH,
                {
                    "aura_user_id": aura_user_id,
                    "email": email,
                    "plan_code": plan_code,
                    "status": status,
                    "period_end": int(period_end),
                    "event_id": event_id,
                },
                self.secret,
            )
        except Exception as exc:  # never let the mirror break the payment path
            self.last_error = _describe_failure(exc)
            logger.warning(
                "AURA subscription mirror push failed for event %s: %s",
                event_id,
                self.last_error,
            )
            return False
        return True


def _describe_failure(exc: Exception) -> str:
    """Human-readable failure: HTTP status, error code and short body."""
    details = getattr(exc, "details", None) or {}
    status = details.get("status") if isinstance(details, dict) else None
    code = getattr(exc, "code", "") or ""
    parts = []
    if status:
        parts.append(f"HTTP {status}")
    if code:
        parts.append(f"[{code}]")
    message = str(exc).strip()
    if message:
        parts.append(message)
    body = details.get("body") if isinstance(details, dict) else None
    if body:
        parts.append(f"body={str(body).strip()[:200]}")
    return " ".join(parts) or exc.__class__.__name__
