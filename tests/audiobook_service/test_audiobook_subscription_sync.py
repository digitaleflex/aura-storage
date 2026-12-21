"""Subscription mirror client used by the outbox worker.

These tests run a throwaway ``http.server`` and need no database.
"""
from __future__ import annotations

import json
import threading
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
        sender = AuraSubscriptionSync(base_url, "sync-secret")
        assert sender.push(**EVENT) is False
        thread.join(timeout=5)
    finally:
        server.server_close()
    # The worker stores this in last_error, so the cause stays diagnosable.
    assert "HTTP 500" in sender.last_error
    assert "SSO_EXCHANGE_FAILED" in sender.last_error


def test_push_returns_false_when_not_configured() -> None:
    sender = AuraSubscriptionSync("", "")
    assert sender.push(**EVENT) is False
    assert "not configured" in sender.last_error
