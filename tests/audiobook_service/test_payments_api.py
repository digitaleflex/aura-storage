from __future__ import annotations

import urllib.request
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from audiobook.main import create_app
from audiobook.payments import PaymentProviderError, VerifiedTransaction


class FakePaymentProvider:
    name = "kkiapay"

    def __init__(self) -> None:
        self.transactions: dict[str, VerifiedTransaction] = {}

    def verify_transaction(self, transaction_id: str) -> VerifiedTransaction:
        transaction = self.transactions.get(transaction_id)
        if transaction is None:
            raise PaymentProviderError("unknown transaction")
        return transaction


@pytest.fixture
def fake_provider() -> FakePaymentProvider:
    return FakePaymentProvider()


@pytest.fixture
def payments_settings(settings):
    return replace(
        settings,
        kkiapay_public_key="pk_test",
        kkiapay_private_key="pr_test",
        kkiapay_secret_key="sk_test",
        kkiapay_webhook_secret="whsec_test",
        kkiapay_sandbox=True,
        kkiapay_callback_url="https://app.test/abonnement/retour",
    )


@pytest.fixture
def payments_app(payments_settings, db, storage, fake_provider):
    return create_app(
        payments_settings,
        db,
        storage,
        initialize_schema=False,
        metadata_providers=(),
        payment_provider=fake_provider,
    )


@pytest.fixture
def payments_client(payments_app):
    with TestClient(payments_app) as client:
        yield client


@pytest.fixture
def paid_listener(payments_client):
    response = payments_client.post(
        "/api/v1/auth/dev-login",
        json={"email": "payer@example.test", "display_name": "Payer"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        "listener": body["listener"],
        "headers": {"Authorization": f"Bearer {body['token']}"},
    }


def _checkout(client, listener, *, plan_code="plus", key="checkout-1"):
    return client.post(
        "/api/v1/subscriptions/checkout",
        headers=listener["headers"],
        json={"plan_code": plan_code, "idempotency_key": key},
    )


def _webhook_payload(order_id, *, transaction_id="tx-1", amount=8000, success=True):
    return {
        "transactionId": transaction_id,
        "isPaymentSucces": success,
        "event": "transaction.success" if success else "transaction.failed",
        "account": "22997000000",
        "label": "Abonnement AURA",
        "method": "MOBILE_MONEY",
        "amount": amount,
        "fees": 120,
        "partnerId": order_id,
        "performedAt": "2026-12-10T10:00:00.000Z",
        "stateData": {},
    }


def _send_webhook(client, payload, *, secret="whsec_test"):
    return client.post(
        "/api/v1/payments/kkiapay/webhook",
        json=payload,
        headers={"x-kkiapay-secret": secret},
    )


def _verified(order_id, *, transaction_id="tx-1", amount=8000, status="SUCCESS", partner_id=None):
    return VerifiedTransaction(
        transaction_id=transaction_id,
        status=status,
        amount=amount,
        fees=120,
        currency="XOF",
        partner_id=order_id if partner_id is None else partner_id,
        method="MOBILE_MONEY",
        source="MOBILE_MONEY",
        performed_at="2026-12-10T10:00:00Z",
    )


def test_public_plans_and_payment_config_never_expose_server_secrets(payments_client):
    plans = payments_client.get("/api/v1/plans")
    assert plans.status_code == 200, plans.text
    body = plans.json()
    assert body["version"] == "v1"
    assert body["currency"] == "XOF"
    prices = {item["code"]: item["amount_xof"] for item in body["items"]}
    assert prices == {
        "decouverte": 0,
        "essentiel": 1_500,
        "plus": 8_000,
        "premium": 15_000,
    }

    config = payments_client.get("/api/v1/payments/config")
    assert config.status_code == 200, config.text
    public = config.json()
    assert public["provider"] == "kkiapay"
    assert public["configured"] is True
    assert public["public_key"] == "pk_test"
    assert public["sandbox"] is True
    assert public["currency"] == "XOF"
    for forbidden in ("private_key", "secret_key", "webhook_secret"):
        assert forbidden not in public
        assert forbidden not in plans.text


def test_checkout_freezes_the_server_side_amount_and_plan_version(
    payments_client, paid_listener
):
    response = _checkout(payments_client, paid_listener)
    assert response.status_code == 200, response.text
    body = response.json()
    order = body["order"]
    payment = body["payment"]
    assert order["plan_code"] == "plus"
    assert order["plan_version"] == "v1"
    assert order["period_months"] == 6
    assert order["amount_xof"] == 8_000
    assert order["currency"] == "XOF"
    assert order["status"] == "pending"
    assert payment["amount_xof"] == 8_000
    assert payment["partner_id"] == order["id"]
    assert payment["public_key"] == "pk_test"
    assert payment["callback_url"] == "https://app.test/abonnement/retour"
    for forbidden in ("pr_test", "sk_test", "whsec_test"):
        assert forbidden not in response.text


def test_checkout_rejects_an_unknown_plan(payments_client, paid_listener):
    response = _checkout(payments_client, paid_listener, plan_code="plan-inexistant")
    assert response.status_code == 422
    assert response.json()["error"] == "PLAN_UNKNOWN"


def test_checkout_requires_authentication(payments_client):
    response = payments_client.post(
        "/api/v1/subscriptions/checkout", json={"plan_code": "plus"}
    )
    assert response.status_code == 401


def test_checkout_is_idempotent_and_refuses_key_reuse_for_another_plan(
    payments_client, paid_listener
):
    first = _checkout(payments_client, paid_listener, key="same-key")
    second = _checkout(payments_client, paid_listener, key="same-key")
    assert first.status_code == second.status_code == 200
    assert first.json()["order"]["id"] == second.json()["order"]["id"]

    conflict = _checkout(
        payments_client, paid_listener, plan_code="premium", key="same-key"
    )
    assert conflict.status_code == 409


def test_webhook_rejects_an_invalid_signature(payments_client, paid_listener):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    response = _send_webhook(
        payments_client, _webhook_payload(order_id), secret="not-the-secret"
    )
    assert response.status_code == 403
    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "pending"


def test_successful_webhook_verifies_and_grants_subscription_once(
    payments_client, paid_listener, fake_provider
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    fake_provider.transactions["tx-1"] = _verified(order_id)

    first = _send_webhook(payments_client, _webhook_payload(order_id))
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "processed"

    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "paid"
    assert order["provider_transaction_id"] == "tx-1"
    assert order["fees_xof"] == 120

    me = payments_client.get(
        "/api/v1/subscriptions/me", headers=paid_listener["headers"]
    ).json()
    assert me["subscription"]["status"] == "active"
    assert me["subscription"]["plan_code"] == "plus"
    assert len(me["entitlements"]) == 1
    entitlement = me["entitlements"][0]
    assert entitlement["scope_type"] == "plan_catalog"
    assert entitlement["status"] == "active"
    period_end = me["subscription"]["current_period_end"]

    replay = _send_webhook(payments_client, _webhook_payload(order_id))
    assert replay.status_code == 200, replay.text
    assert replay.json()["status"] == "duplicate"
    me_after = payments_client.get(
        "/api/v1/subscriptions/me", headers=paid_listener["headers"]
    ).json()
    assert me_after["subscription"]["current_period_end"] == period_end
    assert len(me_after["entitlements"]) == 1


def test_successful_payment_is_delivered_only_through_the_outbox(
    payments_client, paid_listener, fake_provider, monkeypatch
):
    """The paid webhook queues one event and never calls the portal inline.

    Requires PostgreSQL: the ``db`` fixture (and therefore
    ``payments_client``) is skipped when ``AUDIOBOOK_TEST_DSN`` is not set.
    """
    network_calls = []

    def forbidden_urlopen(*args, **kwargs):
        network_calls.append((args, kwargs))
        raise AssertionError("the payment path must not call the network")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    # The synchronous mirror was a no-op without a configured portal, so
    # arm it: a regression would now actually try to reach the network.
    settings = payments_client.app.state.settings
    object.__setattr__(settings, "aura_api_base_url", "https://portal.test")
    object.__setattr__(settings, "aura_subscription_sync_secret", "sync-secret")

    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    fake_provider.transactions["tx-1"] = _verified(order_id)

    response = _send_webhook(payments_client, _webhook_payload(order_id))
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "processed"

    events = payments_client.app.state.repo.list_outbox_events()
    assert [event["event_type"] for event in events] == ["subscription.activated"]
    assert events[0]["payload"]["order_id"] == order_id
    assert events[0]["status"] == "pending"
    assert network_calls == []


def test_webhook_amount_mismatch_grants_nothing(
    payments_client, paid_listener, fake_provider
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    fake_provider.transactions["tx-1"] = _verified(order_id, amount=7_500)

    response = _send_webhook(
        payments_client, _webhook_payload(order_id, amount=7_500)
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"

    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "pending"
    me = payments_client.get(
        "/api/v1/subscriptions/me", headers=paid_listener["headers"]
    ).json()
    assert me["subscription"] is None
    assert me["entitlements"] == []


def test_webhook_partner_mismatch_grants_nothing(
    payments_client, paid_listener, fake_provider
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    fake_provider.transactions["tx-1"] = _verified(
        order_id, partner_id="another-order"
    )
    response = _send_webhook(payments_client, _webhook_payload(order_id))
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "pending"


def test_failed_webhook_marks_the_order_failed_without_granting(
    payments_client, paid_listener
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    response = _send_webhook(
        payments_client, _webhook_payload(order_id, success=False)
    )
    assert response.status_code == 200, response.text
    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "failed"
    me = payments_client.get(
        "/api/v1/subscriptions/me", headers=paid_listener["headers"]
    ).json()
    assert me["entitlements"] == []


def test_a_listener_cannot_read_another_listeners_order(
    payments_client, paid_listener
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    other = payments_client.post(
        "/api/v1/auth/dev-login",
        json={"email": "other@example.test", "display_name": "Other"},
    ).json()
    response = payments_client.get(
        f"/api/v1/payments/orders/{order_id}",
        headers={"Authorization": f"Bearer {other['token']}"},
    )
    assert response.status_code == 404


def test_an_unknown_event_never_fails_the_order(payments_client, paid_listener):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    payload = _webhook_payload(order_id)
    payload["event"] = "transaction.pending"
    payload.pop("isPaymentSucces")

    response = _send_webhook(payments_client, payload)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ignored"
    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "pending"


def test_a_transient_verification_error_is_retried_on_the_next_webhook(
    payments_client, paid_listener, fake_provider
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]

    unavailable = _send_webhook(payments_client, _webhook_payload(order_id))
    assert unavailable.status_code == 503

    fake_provider.transactions["tx-1"] = _verified(order_id)
    retried = _send_webhook(payments_client, _webhook_payload(order_id))
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "processed"
    order = payments_client.get(
        f"/api/v1/payments/orders/{order_id}", headers=paid_listener["headers"]
    ).json()
    assert order["status"] == "paid"


def test_oversized_webhook_payload_is_rejected(payments_client, paid_listener):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    payload = _webhook_payload(order_id)
    payload["label"] = "x" * 70_000
    response = _send_webhook(payments_client, payload)
    assert response.status_code == 422
    assert response.json()["error"] == "WEBHOOK_PAYLOAD_TOO_LARGE"


def test_webhook_payload_is_sanitized_before_storage(
    payments_client, paid_listener, fake_provider
):
    order_id = _checkout(payments_client, paid_listener).json()["order"]["id"]
    fake_provider.transactions["tx-1"] = _verified(order_id)
    _send_webhook(payments_client, _webhook_payload(order_id))

    with payments_client.app.state.db.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT payload FROM payment_events")
        payload = cur.fetchone()["payload"]
    assert payload["transactionId"] == "tx-1"
    assert payload["event"] == "transaction.success"
    assert "account" not in payload
    assert "label" not in payload
