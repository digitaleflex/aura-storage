"""Shared HMAC request signing for internal service-to-service calls.

A caller signs the timestamp and the exact request body; the receiver rebuilds
the expected signature and compares it in constant time. The timestamp is part
of the signed message and is also checked against the local clock, so a
captured request cannot be replayed indefinitely.
"""
import hashlib
import hmac
import time


def signature_for(secret: str, timestamp: str, body: bytes) -> str:
    """Hex HMAC-SHA256 of ``timestamp`` + ``.`` + ``body`` keyed by ``secret``."""
    message = str(timestamp).encode("utf-8") + b"." + (body or b"")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_signature(
    secret: str, timestamp: str, body: bytes, signature: str, *,
    now=None, skew: int = 300,
) -> bool:
    """Whether ``signature`` is a fresh, intact HMAC of this request.

    Refuses empty values, a non-integer timestamp or one further than ``skew``
    seconds from ``now``, then compares the expected signature in constant time.
    """
    if not secret or not timestamp or not signature:
        return False
    try:
        stamp = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = int(time.time()) if now is None else int(now)
    if abs(current - stamp) > int(skew):
        return False
    expected = signature_for(secret, timestamp, body)
    try:
        provided = str(signature).encode("ascii")
    except UnicodeEncodeError:
        # A hex digest is ASCII: a non-ASCII value can never match, and
        # compare_digest would raise TypeError on it instead of returning False.
        return False
    return hmac.compare_digest(expected.encode("ascii"), provided)
