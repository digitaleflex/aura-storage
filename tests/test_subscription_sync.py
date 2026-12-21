"""Subscription mirror pushed by the audiobook service.

Offline: disposable SQLite catalogue (local file for repository/authz tests,
the in-memory app database for the signed route), no S3 endpoint.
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

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import api.authz as authz  # noqa: E402
import api.main as main  # noqa: E402
from api.config import settings  # noqa: E402
from api.db import Repository  # noqa: E402
from api.service_auth import signature_for  # noqa: E402

PATH = "/api/v1/internal/subscription-entitlements"
SECRET = "subscription-sync-secret"


@pytest.fixture
def repo(tmp_path):
    return Repository(str(tmp_path / "subscriptions.db"))


def _payload(**overrides):
    payload = {
        "aura_user_id": "aura-user-1",
        "email": "camille@example.com",
        "plan_code": "plus",
        "status": "active",
        "period_end": int(time.time()) + 3600,
        "event_id": "evt-1",
    }
    payload.update(overrides)
    return payload


def _post(client, payload, *, secret=SECRET, timestamp=None, signature=None):
    body = json.dumps(payload).encode()
    stamp = str(int(time.time())) if timestamp is None else timestamp
    if signature is None:
        signature = signature_for(secret, stamp, body)
    return client.post(
        PATH,
        content=body,
        headers={"x-aura-timestamp": stamp, "x-aura-signature": signature},
    )


def _public_account():
    suffix = str(time.time_ns())
    return main.repo.create_oauth_user(
        f"mirror-reader-{suffix}", "hash", "google", f"sub-{suffix}",
        f"mirror-{suffix}@example.com", role="public",
    )


# -- repository ---------------------------------------------------------

def test_entitlement_is_keyed_by_aura_user_id_and_expires(repo):
    now = int(time.time())
    assert repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "plus", "active",
        now + 60, "evt-1", now,
    )
    row = repo.get_active_subscription_entitlement("aura-user-1", now)
    assert row is not None and row["plan_code"] == "plus"
    assert repo.get_active_subscription_entitlement("aura-user-1", now + 61) is None


def test_replayed_event_id_is_ignored(repo):
    now = int(time.time())
    assert repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "plus", "active",
        now + 60, "evt-1", now,
    )
    assert not repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "premium", "active",
        now + 999, "evt-1", now,
    )
    row = repo.get_active_subscription_entitlement("aura-user-1", now)
    assert row["plan_code"] == "plus" and row["period_end"] == now + 60


def test_replayed_event_id_is_scoped_to_one_account(repo):
    now = int(time.time())
    assert repo.upsert_subscription_entitlement(
        "aura-user-1", "one@example.com", "plus", "active",
        now + 60, "evt-shared", now,
    )
    # The same event id for another account is a distinct event, not a replay.
    assert repo.upsert_subscription_entitlement(
        "aura-user-2", "two@example.com", "essentiel", "active",
        now + 60, "evt-shared", now,
    )


def test_an_older_event_never_overwrites_a_newer_one(repo):
    now = int(time.time())
    assert repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "premium", "active",
        now + 1000, "evt-new", now,
    )
    # A late delivery of an older event (different id) must change nothing.
    assert not repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "essentiel", "inactive",
        now + 500, "evt-old", now,
    )
    row = repo.get_active_subscription_entitlement("aura-user-1", now)
    assert row["plan_code"] == "premium"
    assert row["status"] == "active"
    assert row["period_end"] == now + 1000
    assert row["event_id"] == "evt-new"


# -- signed route -------------------------------------------------------

def test_signed_event_is_stored(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    uid = _public_account()
    client = TestClient(main.app)
    response = _post(client, _payload(aura_user_id=uid, period_end=int(time.time()) + 600))
    assert response.status_code == 204, response.text
    row = main.repo.get_active_subscription_entitlement(uid, int(time.time()))
    assert row is not None and row["email"] == "camille@example.com"


def test_invalid_signature_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    uid = _public_account()
    client = TestClient(main.app)
    response = _post(client, _payload(aura_user_id=uid), signature="not-a-signature")
    assert response.status_code == 401


def test_missing_secret_disables_the_route(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", "")
    client = TestClient(main.app)
    assert _post(client, _payload()).status_code == 503


def test_payload_without_user_id_is_refused(monkeypatch):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    client = TestClient(main.app)
    payload = _payload()
    payload.pop("aura_user_id")
    assert _post(client, payload).status_code == 400


@pytest.mark.parametrize(
    "overrides",
    [
        {"plan_code": "inconnu"},
        {"status": "pending"},
        {"period_end": 0},
        {"period_end": -10},
        {"event_id": ""},
        # More than ten years ahead: an aberrant signed value, refused.
        {"period_end": int(time.time()) + 10 * 365 * 24 * 3600 + 3600},
    ],
)
def test_invalid_payload_is_refused(monkeypatch, overrides):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    uid = _public_account()
    client = TestClient(main.app)
    response = _post(client, _payload(aura_user_id=uid, **overrides))
    assert response.status_code == 400, response.text


def test_unknown_account_is_acknowledged_without_storage(monkeypatch, caplog):
    monkeypatch.setattr(settings, "subscription_sync_secret", SECRET)
    client = TestClient(main.app)
    unknown = f"missing-{time.time_ns()}"
    response = _post(client, _payload(aura_user_id=unknown))
    assert response.status_code == 204
    assert main.repo.get_active_subscription_entitlement(
        unknown, int(time.time())
    ) is None
    assert "unknown AURA account" in caplog.text
    assert unknown not in caplog.text


# -- authz --------------------------------------------------------------

def test_active_entitlement_upgrades_to_premium(repo, monkeypatch):
    monkeypatch.setattr(authz, "repo", repo)
    now = int(time.time())
    repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "plus", "active",
        now + 60, "evt-1", now,
    )
    assert authz._effective_public_plan({"id": "aura-user-1", "plan": "free"}) == "premium"


def test_expired_entitlement_leaves_the_account_free(repo, monkeypatch):
    monkeypatch.setattr(authz, "repo", repo)
    now = int(time.time())
    repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "plus", "active",
        now - 1, "evt-1", now,
    )
    assert authz._effective_public_plan({"id": "aura-user-1", "plan": "free"}) == "free"


def test_manual_premium_is_never_downgraded(repo, monkeypatch):
    monkeypatch.setattr(authz, "repo", repo)
    now = int(time.time())
    repo.upsert_subscription_entitlement(
        "aura-user-1", "camille@example.com", "essentiel", "inactive",
        now - 1, "evt-1", now,
    )
    assert authz._effective_public_plan(
        {"id": "aura-user-1", "plan": "premium"}
    ) == "premium"
