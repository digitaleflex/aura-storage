from __future__ import annotations

import json

import pytest

from audiobook.payments import KKiaPayProvider, PaymentProviderError


class FakeTransport:
    def __init__(self, *, status: int = 200, body: dict | bytes | None = None) -> None:
        self.status = status
        self.body = body
        self.calls: list[dict] = []

    def post(self, url, *, headers, form, timeout):
        self.calls.append(
            {"url": url, "headers": headers, "form": form, "timeout": timeout}
        )
        if isinstance(self.body, dict):
            return self.status, json.dumps(self.body).encode()
        return self.status, self.body if self.body is not None else b"{}"


def _provider(transport: FakeTransport, *, sandbox: bool = True) -> KKiaPayProvider:
    return KKiaPayProvider(
        public_key="pk_test",
        private_key="pr_test",
        secret_key="sk_test",
        sandbox=sandbox,
        transport=transport,
    )


def _verified_body(**overrides) -> dict:
    body = {
        "performed_at": "2026-12-10T10:00:00.000Z",
        "type": "DEBIT",
        "status": "SUCCESS",
        "source": "MOBILE_MONEY",
        "amount": 8000,
        "fees": 120,
        "country": "BJ",
        "reason": "payment",
        "transactionId": "tx-123",
        "partnerId": "order-123",
        "performedAt": "10/12/2026",
    }
    body.update(overrides)
    return body


def test_verify_transaction_uses_the_sandbox_contract():
    transport = FakeTransport(body=_verified_body())
    transaction = _provider(transport).verify_transaction("tx-123")

    call = transport.calls[0]
    assert call["url"] == "https://api-sandbox.kkiapay.me/api/v1/transactions/status"
    assert call["form"] == {"transactionId": "tx-123"}
    assert call["headers"] == {
        "Accept": "application/json",
        "X-SECRET-KEY": "sk_test",
        "X-API-KEY": "pk_test",
        "X-PRIVATE-KEY": "pr_test",
    }
    assert call["timeout"] > 0
    assert transaction.transaction_id == "tx-123"
    assert transaction.status == "SUCCESS"
    assert transaction.amount == 8000
    assert transaction.fees == 120
    assert transaction.partner_id == "order-123"
    assert transaction.succeeded is True


def test_production_uses_the_live_base_url():
    transport = FakeTransport(body=_verified_body())
    _provider(transport, sandbox=False).verify_transaction("tx-123")
    assert transport.calls[0]["url"] == "https://api.kkiapay.me/api/v1/transactions/status"


def test_failed_status_is_not_a_success():
    transport = FakeTransport(body=_verified_body(status="FAILED"))
    assert _provider(transport).verify_transaction("tx-123").succeeded is False


@pytest.mark.parametrize("transaction_id", ["", " ", "x" * 201, "tx 123", "tx/../1"])
def test_invalid_transaction_ids_are_rejected_before_any_call(transaction_id):
    transport = FakeTransport(body=_verified_body())
    with pytest.raises(PaymentProviderError):
        _provider(transport).verify_transaction(transaction_id)
    assert transport.calls == []


def test_http_error_is_a_provider_error():
    transport = FakeTransport(status=500, body=b"boom")
    with pytest.raises(PaymentProviderError):
        _provider(transport).verify_transaction("tx-123")


def test_malformed_json_is_a_provider_error():
    transport = FakeTransport(body=b"not-json")
    with pytest.raises(PaymentProviderError):
        _provider(transport).verify_transaction("tx-123")


def test_response_for_another_transaction_is_rejected():
    transport = FakeTransport(body=_verified_body(transactionId="tx-other"))
    with pytest.raises(PaymentProviderError):
        _provider(transport).verify_transaction("tx-123")


@pytest.mark.parametrize(
    "overrides",
    [{"amount": "8000"}, {"amount": True}, {"amount": -1}, {"status": None}],
)
def test_invalid_verified_fields_are_rejected(overrides):
    transport = FakeTransport(body=_verified_body(**overrides))
    with pytest.raises(PaymentProviderError):
        _provider(transport).verify_transaction("tx-123")
