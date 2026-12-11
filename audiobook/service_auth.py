"""Signed server-to-server calls from the audiobook service to AURA.

The shared HMAC scheme is the same on both sides: the caller signs the
timestamp and the exact request body, the receiver rebuilds the expected
signature and compares it in constant time. The timestamp is part of the
signed message and is also checked against the receiver clock, so a captured
request cannot be replayed indefinitely.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request

from .errors import UnavailableError


def sign(secret: str, timestamp: str | int, body: bytes | str) -> str:
    """Hex HMAC-SHA256 of ``timestamp`` + ``.`` + ``body`` keyed by ``secret``."""
    raw_body = body.encode("utf-8") if isinstance(body, str) else (body or b"")
    message = str(timestamp).encode("utf-8") + b"." + raw_body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def post_signed_json(
    base_url: str,
    path: str,
    payload: dict,
    secret: str,
    *,
    timeout_seconds: int = 10,
) -> dict:
    """POST ``payload`` as signed JSON and return the decoded JSON response.

    Raises :class:`~audiobook.errors.UnavailableError` on any HTTP, network or
    decoding failure so callers can map it to a clear 503 response.
    """
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    timestamp = str(int(time.time()))
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-AURA-Timestamp": timestamp,
            "X-AURA-Signature": sign(secret, timestamp, body),
        },
    )
    raw = b""
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:500]
        except OSError:  # pragma: no cover - defensive
            detail = ""
        raise UnavailableError(
            f"SSO token exchange failed with HTTP {exc.code}",
            code="SSO_EXCHANGE_FAILED",
            details={"status": exc.code, "body": detail},
        ) from exc
    except (urllib.error.URLError, OSError) as exc:
        raise UnavailableError(
            "SSO token exchange is unavailable",
            code="SSO_EXCHANGE_UNAVAILABLE",
        ) from exc
    if not raw.strip():
        # A 204 (e.g. the subscription mirror) has no body to decode.
        return {}
    try:
        decoded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UnavailableError(
            "SSO token exchange returned invalid JSON",
            code="SSO_EXCHANGE_INVALID",
        ) from exc
    if not isinstance(decoded, dict):
        raise UnavailableError(
            "SSO token exchange returned an unexpected payload",
            code="SSO_EXCHANGE_INVALID",
        )
    return decoded
