"""Portal subscriptions paid with KKiaPay: checkout, verification, plan.

Offline: KKiaPay is replaced by a fake provider (or a fake HTTP transport for
the adapter), no network call is made and no real key is used.
"""
import json
import os
import time
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")

from datetime import UTC, datetime  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import routes_subscriptions  # noqa: E402
from api.auth import hash_password  # noqa: E402
from api.payments_kkiapay import (  # noqa: E402
    KKiaPayProvider,
    PaymentProviderError,
    VerifiedTransaction,
)
from api.subscription_plans import add_months, next_period  # noqa: E402

WEBHOOK_SECRET = "test-webhook-secret"


class FakeProvider:
    name = "kkiapay"

    def __init__(self):
        self.transactions: dict[str, VerifiedTransaction] = {}
        self.calls: list[str] = []
        self.down = False

    def pay(self, tx_id, order, *, amount=None, status="SUCCESS", partner=None):
        self.transactions[tx_id] = VerifiedTransaction(
            transaction_id=tx_id, status=status,
            amount=int(order["amount_xof"]) if amount is None else amount,
            fees=30, currency="XOF",
            partner_id=order["id"] if partner is None else partner,
            method="MOBILE_MONEY",
        )

    def verify_transaction(self, transaction_id):
        self.calls.append(transaction_id)
        if self.down:
            raise PaymentProviderError("down", code="PAYMENT_PROVIDER_UNREACHABLE")
        tx = self.transactions.get(transaction_id)
        if tx is None:
            raise PaymentProviderError("unknown", code="PAYMENT_PROVIDER_HTTP_ERROR")
        return tx


@pytest.fixture
def provider(monkeypatch):
    fake = FakeProvider()
    monkeypatch.setattr(main.settings, "kkiapay_public_key", "pk_test_public")
    monkeypatch.setattr(main.settings, "kkiapay_private_key", "pk_test_private")
    monkeypatch.setattr(main.settings, "kkiapay_secret_key", "sk_test_secret")
    monkeypatch.setattr(main.settings, "kkiapay_webhook_secret", WEBHOOK_SECRET)
    monkeypatch.setattr(routes_subscriptions, "get_payment_provider", lambda: fake)
    main.reset_login_attempts()
    return fake


def _listener():
    subject = uuid.uuid4().hex
    uid = main.repo.create_oauth_user(
        f"google-{subject[:24]}", hash_password("unused-secret"), "google", subject,
        f"{subject[:8]}@example.com", role="public", plan="free",
    )
    token = main.repo.create_session(uid, "csrf-token", int(time.time()) + 3600)
    client = TestClient(main.app)
    client.cookies.set("aura_public_session", token)
    return client, uid, {"X-CSRF-Token": "csrf-token"}


def _checkout(client, headers, plan="essentiel", key=None):
    r = client.post("/api/public/subscriptions/checkout", json={
        "plan_code": plan, "idempotency_key": key or uuid.uuid4().hex,
    }, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _plan(client):
    r = client.get("/api/public/me")
    assert r.status_code == 200, r.text
    return r.json()["plan"]


def _webhook(client, payload, secret=WEBHOOK_SECRET):
    return client.post(
        "/api/public/payments/kkiapay/webhook",
        content=json.dumps(payload), headers={"x-kkiapay-secret": secret},
    )


# -- catalogue and checkout ----------------------------------------------------
def test_plans_and_config_expose_no_secret(provider):
    c = TestClient(main.app)
    plans = c.get("/api/public/plans").json()
    assert {p["code"] for p in plans["items"]} >= {"essentiel", "plus", "premium"}
    cfg = c.get("/api/public/payments/config").json()
    assert cfg["configured"] is True and cfg["public_key"] == "pk_test_public"
    assert "sk_test_secret" not in json.dumps(cfg)
    assert "pk_test_private" not in json.dumps(cfg)


def test_checkout_requires_session_and_csrf(provider):
    anon = TestClient(main.app)
    r = anon.post("/api/public/subscriptions/checkout", json={"plan_code": "essentiel"})
    assert r.status_code == 401
    client, _uid, _headers = _listener()
    r = client.post("/api/public/subscriptions/checkout", json={"plan_code": "essentiel"})
    assert r.status_code == 403


def test_checkout_freezes_server_amount_and_is_idempotent(provider):
    client, _uid, headers = _listener()
    first = _checkout(client, headers, "plus", key="same-key")
    again = _checkout(client, headers, "plus", key="same-key")
    assert first["order"]["id"] == again["order"]["id"]
    assert first["payment"]["amount_xof"] == 8000
    assert first["payment"]["partner_id"] == first["order"]["id"]
    r = client.post("/api/public/subscriptions/checkout", json={
        "plan_code": "premium", "idempotency_key": "same-key",
    }, headers=headers)
    assert r.status_code == 409


def test_checkout_rejects_free_or_unknown_plan_and_unconfigured(provider, monkeypatch):
    client, _uid, headers = _listener()
    for plan in ("decouverte", "gold"):
        r = client.post("/api/public/subscriptions/checkout",
                        json={"plan_code": plan}, headers=headers)
        assert r.status_code == 422, plan
    monkeypatch.setattr(main.settings, "kkiapay_secret_key", "")
    r = client.post("/api/public/subscriptions/checkout",
                    json={"plan_code": "essentiel"}, headers=headers)
    assert r.status_code == 503


# -- browser confirmation -------------------------------------------------------
def test_confirmed_payment_makes_the_listener_premium_until_the_period_end(provider):
    client, uid, headers = _listener()
    assert _plan(client) == "free"
    order = _checkout(client, headers)["order"]
    provider.pay("tx-ok-1", order)
    r = client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                    json={"transaction_id": "tx-ok-1"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "processed"
    assert _plan(client) == "premium"
    me = client.get("/api/public/subscriptions/me").json()
    assert me["plan"] == "premium"
    assert me["subscription"]["plan_code"] == "essentiel"
    end = me["premium_until"]
    assert 27 * 86400 < end - int(time.time()) <= 31 * 86400
    # Replaying the same confirmation changes nothing.
    r = client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                    json={"transaction_id": "tx-ok-1"}, headers=headers)
    assert r.status_code == 200
    assert client.get("/api/public/subscriptions/me").json()["premium_until"] == end
    # Stored plan is untouched: premium is derived from the subscription.
    assert main.repo.get_user(uid)["plan"] == "free"


@pytest.mark.parametrize("change", [
    {"amount": 100}, {"status": "FAILED"}, {"partner": "another-order"},
])
def test_unverified_payment_grants_nothing(provider, change):
    client, _uid, headers = _listener()
    order = _checkout(client, headers)["order"]
    provider.pay("tx-bad", order, **change)
    r = client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                    json={"transaction_id": "tx-bad"}, headers=headers)
    assert r.status_code == 402
    assert _plan(client) == "free"


def test_a_transaction_cannot_pay_two_orders(provider):
    client, _uid, headers = _listener()
    first = _checkout(client, headers)["order"]
    second = _checkout(client, headers)["order"]
    provider.pay("tx-shared", first)
    assert client.post(f"/api/public/payments/orders/{first['id']}/confirm",
                       json={"transaction_id": "tx-shared"},
                       headers=headers).status_code == 200
    # Even if the provider answered with the second order's id and amount.
    provider.pay("tx-shared", second)
    r = client.post(f"/api/public/payments/orders/{second['id']}/confirm",
                    json={"transaction_id": "tx-shared"}, headers=headers)
    assert r.status_code == 402


def test_another_listener_cannot_confirm_my_order(provider):
    client, _uid, headers = _listener()
    order = _checkout(client, headers)["order"]
    provider.pay("tx-steal", order)
    other, _ouid, other_headers = _listener()
    r = other.post(f"/api/public/payments/orders/{order['id']}/confirm",
                   json={"transaction_id": "tx-steal"}, headers=other_headers)
    assert r.status_code == 404
    assert other.get(f"/api/public/payments/orders/{order['id']}").status_code == 404


def test_provider_outage_is_retryable(provider):
    client, _uid, headers = _listener()
    order = _checkout(client, headers)["order"]
    provider.pay("tx-later", order)
    provider.down = True
    r = client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                    json={"transaction_id": "tx-later"}, headers=headers)
    assert r.status_code == 503
    provider.down = False
    r = client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                    json={"transaction_id": "tx-later"}, headers=headers)
    assert r.status_code == 200


# -- webhook -----------------------------------------------------------------
def test_webhook_rejects_a_bad_secret(provider):
    c = TestClient(main.app)
    r = _webhook(c, {"transactionId": "tx-x", "event": "transaction.success"}, "nope")
    assert r.status_code == 403


def test_webhook_success_is_verified_and_deduplicated(provider):
    client, _uid, headers = _listener()
    order = _checkout(client, headers, "premium")["order"]
    provider.pay("tx-hook", order)
    payload = {
        "transactionId": "tx-hook", "event": "transaction.success",
        "isPaymentSucces": True, "partnerId": order["id"], "amount": 15000,
        "phone": "+22900000000",
    }
    c = TestClient(main.app)
    r = _webhook(c, payload)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "processed"
    assert _plan(client) == "premium"
    end = client.get("/api/public/subscriptions/me").json()["premium_until"]
    assert _webhook(c, payload).json()["status"] == "duplicate"
    assert client.get("/api/public/subscriptions/me").json()["premium_until"] == end
    assert provider.calls == ["tx-hook"]
    stored = main.repo.conn.execute(
        "SELECT payload FROM payment_events WHERE transaction_id = 'tx-hook'"
    ).fetchone()["payload"]
    assert "+22900000000" not in stored  # personal data is not kept


def test_webhook_failure_marks_the_order_failed(provider):
    client, _uid, headers = _listener()
    order = _checkout(client, headers)["order"]
    r = _webhook(TestClient(main.app), {
        "transactionId": "tx-fail", "event": "transaction.failed",
        "isPaymentSucces": False, "partnerId": order["id"], "failureCode": "insufficient_fund",
    })
    assert r.json()["status"] == "failed"
    assert client.get(f"/api/public/payments/orders/{order['id']}").json()["status"] == "failed"
    assert _plan(client) == "free"


# -- plan derivation and periods ----------------------------------------------
def test_premium_ends_with_the_subscription(provider):
    client, uid, headers = _listener()
    order = _checkout(client, headers)["order"]
    provider.pay("tx-expire", order)
    client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                json={"transaction_id": "tx-expire"}, headers=headers)
    assert _plan(client) == "premium"
    past = int(time.time()) - 10
    if main.repo.dialect == "sqlite":
        main.repo.conn.execute(
            "UPDATE subscriptions SET current_period_start = ?, current_period_end = ? "
            "WHERE user_id = ?", (past - 86400, past, uid),
        )
        main.repo.conn.commit()
    else:  # psycopg connection: go through the repository helper
        main.repo._run(
            "UPDATE subscriptions SET current_period_start = %s, current_period_end = %s "
            "WHERE user_id = %s", (past - 86400, past, uid),
        )
    assert _plan(client) == "free"


def test_renewal_stacks_after_the_current_period(provider):
    client, _uid, headers = _listener()
    first = _checkout(client, headers)["order"]
    provider.pay("tx-r1", first)
    client.post(f"/api/public/payments/orders/{first['id']}/confirm",
                json={"transaction_id": "tx-r1"}, headers=headers)
    end1 = client.get("/api/public/subscriptions/me").json()["premium_until"]
    second = _checkout(client, headers, "plus")["order"]
    provider.pay("tx-r2", second)
    client.post(f"/api/public/payments/orders/{second['id']}/confirm",
                json={"transaction_id": "tx-r2"}, headers=headers)
    me = client.get("/api/public/subscriptions/me").json()
    assert me["premium_until"] == add_months(end1, 6)
    assert me["plan"] == "premium"


def test_operator_premium_allow_list_still_works(provider):
    client, uid, _headers = _listener()
    main.repo.set_user_plan(uid, "premium")
    assert _plan(client) == "premium"
    assert client.get("/api/public/subscriptions/me").json()["premium_until"] is None


def test_calendar_months_clamp_to_month_end():
    jan31 = int(datetime(2027, 1, 31, 12, tzinfo=UTC).timestamp())
    assert datetime.fromtimestamp(add_months(jan31, 1), UTC).date().isoformat() == "2027-02-28"
    assert next_period(100, 1, None)[0] == 100
    assert next_period(100, 1, jan31)[0] == jan31


# -- KKiaPay adapter -----------------------------------------------------------
class _Transport:
    def __init__(self, status, body):
        self.status, self.body, self.seen = status, body, None

    def post(self, url, *, headers, form, timeout):
        self.seen = (url, headers, form)
        return self.status, self.body


def test_adapter_sends_server_keys_and_checks_the_answer():
    body = json.dumps({"transactionId": "tx1", "status": "SUCCESS", "amount": 1500,
                       "fees": 30, "partnerId": "order-1", "source": "MOBILE_MONEY"})
    transport = _Transport(200, body.encode())
    adapter = KKiaPayProvider(public_key="pub", private_key="priv", secret_key="sec",
                              sandbox=True, transport=transport)
    tx = adapter.verify_transaction("tx1")
    assert tx.succeeded and tx.amount == 1500 and tx.partner_id == "order-1"
    url, headers, form = transport.seen
    assert url == "https://api-sandbox.kkiapay.me/api/v1/transactions/status"
    assert headers["X-SECRET-KEY"] == "sec" and form == {"transactionId": "tx1"}
    other = KKiaPayProvider(public_key="pub", private_key="priv", secret_key="sec",
                            transport=_Transport(200, body.replace("tx1", "tx2").encode()))
    with pytest.raises(PaymentProviderError):
        other.verify_transaction("tx1")
    with pytest.raises(PaymentProviderError):
        adapter.verify_transaction("bad id/../")


# -- « Choisir ma formule » page -------------------------------------------------
def test_subscription_page_requires_a_session(provider, monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    r = TestClient(main.app).get("/profil/abonnement", follow_redirects=False)
    assert r.status_code == 302


def test_subscription_page_lists_plans_and_opens_csp_to_kkiapay_only_there(provider, monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    client, _uid, _headers = _listener()
    r = client.get("/profil/abonnement")
    assert r.status_code == 200, r.text
    html = r.text
    for code in ("essentiel", "plus", "premium"):
        assert f'data-plan="{code}"' in html
    assert "decouverte" not in html
    assert "15 000 F CFA" in html
    assert 'data-csrf="csrf-token"' in html
    assert "https://cdn.kkiapay.me/k.js" in html
    assert "pk_test_private" not in html and "sk_test_secret" not in html
    csp = r.headers["content-security-policy"]
    assert "script-src 'self' https://cdn.kkiapay.me" in csp
    assert "frame-src https://*.kkiapay.me" in csp
    assert "frame-ancestors 'none'" in csp
    # Every other portal page keeps the strict policy.
    profile = client.get("/profil")
    assert "kkiapay" not in profile.headers["content-security-policy"]
    assert 'href="/profil/abonnement"' in profile.text and "S’abonner" in profile.text


def test_subscription_page_without_keys_loads_no_payment_script(provider, monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    monkeypatch.setattr(main.settings, "kkiapay_secret_key", "")
    client, _uid, _headers = _listener()
    r = client.get("/profil/abonnement")
    assert "cdn.kkiapay.me" not in r.text
    assert "kkiapay" not in r.headers["content-security-policy"]
    assert " disabled>" in r.text


def test_profile_shows_the_premium_end_date(provider, monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    client, _uid, headers = _listener()
    order = _checkout(client, headers, "premium")["order"]
    provider.pay("tx-page", order)
    client.post(f"/api/public/payments/orders/{order['id']}/confirm",
                json={"transaction_id": "tx-page"}, headers=headers)
    page = client.get("/profil/abonnement?etat=paye").text
    assert "Paiement confirmé" in page and "Premium actif" in page
    assert "Prolonger mon accès" in client.get("/profil").text
