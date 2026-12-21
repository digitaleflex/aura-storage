"""SSO endpoints of the public portal: browser authorize and token exchange.

The visitor is signed in on the portal only; the audiobook service exchanges
the one-time code server-to-server for the account it represents. Every
server-to-server call is signed with a shared HMAC secret.

Offline: disposable SQLite catalogue, no S3 endpoint.
"""
import json
import os
import time
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.config import settings  # noqa: E402
from api.service_auth import signature_for, verify_signature  # noqa: E402

CLIENT = "audiobook"
REDIRECT = "https://audiobook.example.test/api/v1/auth/sso/callback"


def _public_account(email="reader@example.com", display_name="Lectrice"):
    """Create a public-portal account and an open session, via the repository."""
    suffix = str(time.time_ns())
    uid = main.repo.create_oauth_user(
        f"sso-reader-{suffix}", "hash", "google", f"sub-{suffix}", email,
        role="public",
    )
    main.repo.update_user_display_name(uid, display_name)
    sid = main.repo.create_session(uid, "csrf", int(time.time()) + 3600)
    return uid, sid


def _signed_client():
    c = TestClient(main.app)
    uid, sid = _public_account()
    c.cookies.set(settings.public_session_cookie, sid)
    return c, uid


def _authorize_code(c):
    r = c.get(
        "/connexion/sso",
        params={"client": CLIENT, "redirect_uri": REDIRECT, "state": "state-123"},
        follow_redirects=False,
    )
    assert r.status_code == 302, r.text
    query = parse_qs(urlsplit(r.headers["location"]).query)
    return query["code"][0]


def _post_token(c, payload, *, secret="sso-secret", timestamp=None, signature=None):
    body = json.dumps(payload).encode()
    stamp = str(int(time.time())) if timestamp is None else timestamp
    if signature is None:
        signature = signature_for(secret, stamp, body)
    return c.post(
        "/api/v1/internal/sso/token",
        content=body,
        headers={"x-aura-timestamp": stamp, "x-aura-signature": signature},
    )


def test_authorize_requires_a_public_session(monkeypatch):
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c = TestClient(main.app)
    r = c.get(
        "/connexion/sso",
        params={"client": CLIENT, "redirect_uri": REDIRECT, "state": "s"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    location = r.headers["location"]
    assert location.startswith("/api/public/auth/google?next=")
    next_path = parse_qs(urlsplit(location).query)["next"][0]
    assert next_path.startswith("/connexion/sso?")
    assert f"client={CLIENT}" in next_path


def test_authorize_refuses_an_unknown_client(monkeypatch):
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c = TestClient(main.app)
    r = c.get(
        "/connexion/sso",
        params={
            "client": "intruder",
            "redirect_uri": "https://evil.example.test/cb",
            "state": "s",
        },
        follow_redirects=False,
    )
    assert r.status_code == 400


def test_authorize_redirects_with_a_code_and_the_state(monkeypatch):
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c, _uid = _signed_client()
    r = c.get(
        "/connexion/sso",
        params={"client": CLIENT, "redirect_uri": REDIRECT, "state": "state-123"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    location = r.headers["location"]
    assert location.startswith(REDIRECT + "?")
    query = parse_qs(urlsplit(location).query)
    assert query["state"] == ["state-123"]
    assert query["code"][0]


def test_authorize_code_redirect_is_not_cacheable(monkeypatch):
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c, _uid = _signed_client()
    r = c.get(
        "/connexion/sso",
        params={"client": CLIENT, "redirect_uri": REDIRECT, "state": "s"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_token_exchange_returns_the_account_once(monkeypatch):
    monkeypatch.setattr(settings, "sso_secret", "sso-secret")
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c, uid = _signed_client()
    code = _authorize_code(c)
    payload = {"code": code, "client": CLIENT, "redirect_uri": REDIRECT}

    r = _post_token(c, payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user_id"] == uid
    assert data["email"] == "reader@example.com"
    assert data["display_name"] == "Lectrice"

    # A code is single-use: the same signed request replayed is refused.
    assert _post_token(c, payload).status_code == 401


def test_token_exchange_401_when_the_account_vanished(monkeypatch):
    # A code can outlive the account it was minted for: that is a 401, not a 500.
    monkeypatch.setattr(settings, "sso_secret", "sso-secret")
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c, _uid = _signed_client()
    code = _authorize_code(c)
    monkeypatch.setattr(main.repo, "get_user", lambda _uid: None)
    payload = {"code": code, "client": CLIENT, "redirect_uri": REDIRECT}
    assert _post_token(c, payload).status_code == 401


def test_token_exchange_refuses_a_bad_signature(monkeypatch):
    monkeypatch.setattr(settings, "sso_secret", "sso-secret")
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c, _uid = _signed_client()
    code = _authorize_code(c)
    payload = {"code": code, "client": CLIENT, "redirect_uri": REDIRECT}

    assert _post_token(c, payload, secret="wrong-secret").status_code == 401
    assert _post_token(c, payload, timestamp="not-a-number").status_code == 401
    stale = str(int(time.time()) - settings.sso_skew - 60)
    assert _post_token(c, payload, timestamp=stale).status_code == 401


def test_token_exchange_refuses_a_payload_without_a_code(monkeypatch):
    monkeypatch.setattr(settings, "sso_secret", "sso-secret")
    c = TestClient(main.app)
    r = _post_token(c, {"client": CLIENT, "redirect_uri": REDIRECT})
    assert r.status_code == 400


def test_verify_signature_accepts_only_an_intact_recent_request():
    body = b'{"code": "abc"}'
    stamp = str(int(time.time()))
    signature = signature_for("sso-secret", stamp, body)

    # Valid.
    assert verify_signature("sso-secret", stamp, body, signature)
    # Expired: outside the tolerated clock skew.
    assert not verify_signature(
        "sso-secret", stamp, body, signature, now=int(stamp) + 301
    )
    # Altered body.
    assert not verify_signature("sso-secret", stamp, b'{"code": "abd"}', signature)
    # Wrong secret.
    assert not verify_signature("other-secret", stamp, body, signature)
    # Missing pieces are refused rather than half-verified.
    assert not verify_signature("", stamp, body, signature)
    assert not verify_signature("sso-secret", "", body, signature)
    assert not verify_signature("sso-secret", stamp, body, "")
    assert not verify_signature("sso-secret", "not-a-number", body, signature)
    # A non-ASCII signature is invalid, not a crash (compare_digest raises on it).
    assert not verify_signature("sso-secret", stamp, body, "signature-é")
