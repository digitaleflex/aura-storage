"""Subscription mirror client and payment hook.

The pure tests run a throwaway ``http.server`` and need no database. The
payment-hook tests use the PostgreSQL-backed service fixture and are skipped
when ``AUDIOBOOK_TEST_DSN`` is not set.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

from audiobook.service_auth import sign
from audiobook.subscription_sync import (
    SUBSCRIPTION_ENTITLEMENTS_PATH,
    AuraSubscriptionSync,
)

EVENT = {
    "aura_user_id": "aura-user-1",
    "email": "camille@example.com",
    "plan_code": "plus",
    "status": "active",
    "period_end": 1_800_000_000,
    "event_id": "evt-1",
}


class _MirrorHandler(BaseHTTPRequestHandler):
    received: dict = {}
    status: int = 204

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length)
        type(self).received = {
            "path": self.path,
            "timestamp": self.headers.get("X-AURA-Timestamp", ""),
            "signature": self.headers.get("X-AURA-Signature", ""),
            "body": body,
        }
        payload = b"" if self.status == 204 else b'{"detail":"boom"}'
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args) -> None:
        return


def _serve(status: int = 204):
    handler = type("_Handler", (_MirrorHandler,), {"received": {}, "status": status})
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    return server, thread, handler


def test_push_signs_the_request_and_sends_the_complete_payload() -> None:
    server, thread, handler = _serve()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        assert AuraSubscriptionSync(base_url, "sync-secret").push(**EVENT) is True
        thread.join(timeout=5)
    finally:
        server.server_close()

    received = handler.received
    assert received["path"] == SUBSCRIPTION_ENTITLEMENTS_PATH
    assert received["signature"] == sign(
        "sync-secret", received["timestamp"], received["body"]
    )
    payload = json.loads(received["body"])
    assert payload == EVENT
    assert payload["aura_user_id"] == "aura-user-1"


def test_push_returns_false_on_http_error() -> None:
    server, thread, _handler = _serve(status=500)
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        assert AuraSubscriptionSync(base_url, "sync-secret").push(**EVENT) is False
        thread.join(timeout=5)
    finally:
        server.server_close()


def test_push_returns_false_when_not_configured() -> None:
    assert AuraSubscriptionSync("", "").push(**EVENT) is False


# -- payment hook (PostgreSQL) ------------------------------------------

def test_paid_subscription_is_pushed_for_a_linked_listener(
    service, repo, monkeypatch
) -> None:
    listener = repo.create_listener("payer@example.test")
    repo.link_listener_aura_user(listener["id"], "aura-user-1")
    calls = []

    def fake_push(self, **kwargs):
        calls.append(kwargs)
        return True

    monkeypatch.setattr(AuraSubscriptionSync, "push", fake_push)
    service._mirror_subscription_to_aura({
        "order": {
            "id": "order-1",
            "listener_id": listener["id"],
            "plan_code": "plus",
            "provider_transaction_id": "tx-1",
        },
        "subscription": {
            "id": "sub-1",
            "current_period_end": datetime(2027, 6, 1, tzinfo=timezone.utc),
        },
    })

    assert len(calls) == 1
    assert calls[0]["aura_user_id"] == "aura-user-1"
    assert calls[0]["plan_code"] == "plus"
    assert calls[0]["status"] == "active"
    assert calls[0]["period_end"] == int(
        datetime(2027, 6, 1, tzinfo=timezone.utc).timestamp()
    )
    assert calls[0]["event_id"] == "audiobook:order-1:tx-1"


def test_paid_subscription_is_not_pushed_without_an_aura_account(
    service, repo, monkeypatch, caplog
) -> None:
    listener = repo.create_listener("unlinked@example.test")
    calls = []
    monkeypatch.setattr(
        AuraSubscriptionSync, "push", lambda self, **kwargs: calls.append(kwargs)
    )
    service._mirror_subscription_to_aura({
        "order": {
            "id": "order-2",
            "listener_id": listener["id"],
            "plan_code": "plus",
            "provider_transaction_id": "tx-2",
        },
        "subscription": {
            "id": "sub-2",
            "current_period_end": datetime(2027, 6, 1, tzinfo=timezone.utc),
        },
    })

    assert calls == []
    assert "no AURA account" in caplog.text
