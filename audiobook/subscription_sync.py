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
        if not self.base_url or not self.secret:
            logger.warning("AURA subscription mirror is not configured")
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
        except Exception:  # never let the mirror break the payment path
            logger.warning(
                "AURA subscription mirror push failed for event %s", event_id
            )
            return False
        return True
