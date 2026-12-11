"""Pure tests for the signed SSO client: no database required."""
from __future__ import annotations

import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from audiobook.service_auth import post_signed_json, sign


def test_sign_is_the_hex_hmac_of_timestamp_dot_body() -> None:
    body = b'{"code":"abc"}'
    timestamp = "1700000000"
    expected = hmac.new(
        b"secret", b"1700000000." + body, hashlib.sha256
    ).hexdigest()
    assert sign("secret", timestamp, body) == expected


def test_sign_accepts_a_text_body_and_integer_timestamp() -> None:
    assert sign("secret", 1, "hello") == sign("secret", "1", b"hello")


class _SignedHandler(BaseHTTPRequestHandler):
    received: dict = {}

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("content-length", "0"))
        body = self.rfile.read(length)
        type(self).received = {
            "path": self.path,
            "timestamp": self.headers.get("X-AURA-Timestamp", ""),
            "signature": self.headers.get("X-AURA-Signature", ""),
            "body": body,
        }
        payload = json.dumps(
            {"user_id": "aura-1", "email": "camille@example.com"}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args) -> None:
        return


def test_post_signed_json_signs_the_request_and_returns_the_json() -> None:
    server = HTTPServer(("127.0.0.1", 0), _SignedHandler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}"
        result = post_signed_json(
            base_url,
            "/api/v1/internal/sso/token",
            {"code": "c", "client": "audiobook"},
            "secret",
            timeout_seconds=5,
        )
        thread.join(timeout=5)
    finally:
        server.server_close()

    assert result == {"user_id": "aura-1", "email": "camille@example.com"}
    received = _SignedHandler.received
    assert received["path"] == "/api/v1/internal/sso/token"
    assert received["signature"] == sign(
        "secret", received["timestamp"], received["body"]
    )
    assert json.loads(received["body"]) == {"code": "c", "client": "audiobook"}
