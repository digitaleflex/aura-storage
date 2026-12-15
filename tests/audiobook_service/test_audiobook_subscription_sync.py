"""Contract of the audiobook -> portal subscription mirror.

The portal verifies HMAC-SHA256 over ``timestamp.body``; this test pins the
scheme and the request shape without a database or a real portal.
"""
import hashlib
import hmac
import http.server
import json
import threading
import time

from audiobook.subscription_sync import AuraSubscriptionSync, sign


class _Handler(http.server.BaseHTTPRequestHandler):
    received: dict = {}
    status = 204

    def do_POST(self):  # noqa: N802 - http.server API
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length)
        type(self).received = {
            "path": self.path,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": body,
        }
        self.send_response(type(self).status)
        self.end_headers()

    def log_message(self, *args):  # keep the test output quiet
        pass


def test_signing_scheme_is_timestamp_dot_body():
    body = b'{"a":1}'
    expected = hmac.new(
        b"s3cret", b"1700000000." + body, hashlib.sha256
    ).hexdigest()

    assert sign("s3cret", "1700000000", body) == expected


def test_push_is_disabled_without_url_or_secret():
    sync = AuraSubscriptionSync("https://portal.example.test", "")

    assert not sync.enabled
    assert not sync.push(
        email="a@b.c", plan_code="plus", status="active",
        period_end=int(time.time()) + 60, event_id="e1",
    )


def test_push_sends_a_signed_event_to_the_portal():
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        sync = AuraSubscriptionSync(f"http://127.0.0.1:{server.server_port}", "s3cret")
        assert sync.push(
            email="camille@example.com", plan_code="plus", status="active",
            period_end=1700000060, event_id="sub-1:1700000060",
        )
        received = _Handler.received
        assert received["path"] == "/api/v1/internal/subscription-entitlements"
        stamp = received["headers"]["x-aura-timestamp"]
        assert received["headers"]["x-aura-signature"] == sign(
            "s3cret", stamp, received["body"]
        )
        payload = json.loads(received["body"])
        assert payload == {
            "email": "camille@example.com", "plan_code": "plus",
            "status": "active", "period_end": 1700000060,
            "event_id": "sub-1:1700000060",
        }
    finally:
        server.shutdown()
        server.server_close()
