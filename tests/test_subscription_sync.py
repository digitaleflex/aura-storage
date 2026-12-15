"""Signed mirror of paid audiobook subscriptions into the public portal.

- Only a fresh, correctly signed event is accepted (HMAC over timestamp.body).
- The entitlement expires on its own at ``period_end`` (no expiry event needed).
- A replayed event is idempotent; a manual premium row is never downgraded.

Offline: disposable SQLite catalogue, no S3 endpoint.
"""
import json
import os
import time

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.config import settings  # noqa: E402
from api.db import Repository  # noqa: E402
from api.routes_subscription_sync import signature_for, verify_signature  # noqa: E402

SECRET = "test-sync-secret"
PATH = "/api/v1/internal/subscription-entitlements"


def _event(**overrides) -> bytes:
    payload = {
        "email": "Camille@Example.com",
        "plan_code": "essentiel",
        "status": "active",
        "period_end": int(time.time()) + 86400,
        "event_id": "evt-1",
    }
    payload.update(overrides)
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def _post(client, body, *, secret=SECRET, timestamp=None):
    stamp = str(int(time.time())) if timestamp is None else timestamp
    return client.post(
        PATH,
        content=body,
        headers={
            "content-type": "application/json",
            "x-aura-timestamp": stamp,
            "x-aura-signature": signature_for(secret, stamp, body),
        },
    )


def test_signature_roundtrip_is_bounded_in_time():
    body = b'{"a":1}'
    stamp = "1700000000"
    signature = signature_for("s3cret", stamp, body)

    assert verify_signature("s3cret", stamp, body, signature, now=1700000000)
    assert not verify_signature("s3cret", stamp, body, signature, now=1700001000)
    assert not verify_signature("s3cret", stamp, b'{"a":2}', signature, now=1700000000)
    assert not verify_signature("other", stamp, body, signature, now=1700000000)


def test_entitlement_expires_on_its_own_and_events_are_idempotent(tmp_path):
    repo = Repository(str(tmp_path / "subscriptions.db"))
    now = int(time.time())
    email = "camille@example.com"

    assert repo.upsert_subscription_entitlement(
        "  Camille@Example.com ", "essentiel", "active", now + 60, "evt-1", now
    )
    assert repo.get_active_subscription_entitlement(email, now) is not None
    # Past the paid period, no event is needed: the row simply stops matching.
    assert repo.get_active_subscription_entitlement(email, now + 61) is None
    # A replay of the same event changes nothing.
    assert not repo.upsert_subscription_entitlement(
        email, "essentiel", "active", now + 60, "evt-1", now
    )
    # An explicit revocation takes effect immediately.
    assert repo.upsert_subscription_entitlement(
        email, "essentiel", "inactive", now + 60, "evt-2", now
    )
    assert repo.get_active_subscription_entitlement(email, now) is None


def test_route_accepts_only_fresh_signed_events(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    client = TestClient(main.app)
    body = _event()

    assert _post(client, body).status_code == 204
    assert _post(client, body, secret="wrong-secret").status_code == 401
    assert _post(client, body, timestamp=str(int(time.time()) - 3600)).status_code == 401
    # A tampered payload no longer matches the signature of the original body.
    stale_signature = signature_for(SECRET, str(int(time.time())), body)
    tampered = body.replace(b"essentiel", b"premium")
    response = client.post(
        PATH,
        content=tampered,
        headers={
            "content-type": "application/json",
            "x-aura-timestamp": str(int(time.time())),
            "x-aura-signature": stale_signature,
        },
    )
    assert response.status_code == 401
    assert _post(client, _event(plan_code="unknown-plan")).status_code == 400
    assert _post(client, _event(event_id="")).status_code == 400


def test_route_is_disabled_without_a_secret(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", "")
    client = TestClient(main.app)

    assert _post(client, _event()).status_code == 503
