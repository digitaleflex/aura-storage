"""Mirror a paid subscription to the AURA portal (premium capability).

The audiobook service is the authority on subscriptions; the public portal
only mirrors the current paid period to decide its premium capability. The
event is signed with a shared secret (HMAC-SHA256 over ``timestamp.body``) and
carries no payment data: e-mail, plan code, status, period end and an
idempotent event id.

A delivery failure is logged and never fails the payment: the audiobook
entitlement is already granted, and the portal's mirror expires by
``period_end`` on its own.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

log = logging.getLogger(__name__)

SYNC_PATH = "/api/v1/internal/subscription-entitlements"


def sign(secret: str, timestamp: str, body: bytes) -> str:
    """Hex HMAC-SHA256 of ``timestamp.body`` (same scheme as the portal)."""
    message = timestamp.encode("utf-8") + b"." + body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


class AuraSubscriptionSync:
    """Best-effort push of one subscription state to the portal."""

    def __init__(
        self, base_url: str, secret: str, *, timeout_seconds: int = 10
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.timeout_seconds = timeout_seconds

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.secret)

    def push(
        self,
        *,
        email: str,
        plan_code: str,
        status: str,
        period_end: int,
        event_id: str,
    ) -> bool:
        if not self.enabled:
            return False
        payload = {
            "email": email,
            "plan_code": plan_code,
            "status": status,
            "period_end": int(period_end),
            "event_id": event_id,
        }
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        timestamp = str(int(time.time()))
        request = Request(
            f"{self.base_url}{SYNC_PATH}",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-AURA-Timestamp": timestamp,
                "X-AURA-Signature": sign(self.secret, timestamp, body),
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                return response.status in {200, 202, 204}
        except HTTPError as exc:
            log.warning("subscription sync rejected: HTTP %s", exc.code)
        except (URLError, OSError) as exc:
            log.warning("subscription sync unavailable: %s", exc)
        return False
