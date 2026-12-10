from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from audiobook.main import create_app


@pytest.fixture
def ui_settings(settings):
    return replace(
        settings,
        kkiapay_public_key="pk_test",
        kkiapay_private_key="pr_test",
        kkiapay_secret_key="sk_test",
        kkiapay_webhook_secret="whsec_test",
        kkiapay_sandbox=True,
        google_client_id="google-client-id",
        google_client_secret="google-client-secret",
    )


@pytest.fixture
def ui_client(ui_settings, db, storage):
    app = create_app(
        ui_settings,
        db,
        storage,
        initialize_schema=False,
        metadata_providers=(),
    )
    with TestClient(app) as client:
        yield client


def _login(client) -> dict:
    response = client.post(
        "/api/v1/auth/dev-login",
        json={"email": "buyer@example.test", "display_name": "Buyer"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_subscription_page_without_session_offers_google_login(ui_client):
    response = ui_client.get("/abonnement")
    assert response.status_code == 200, response.text
    body = response.text
    assert "Se connecter avec Google" in body
    assert "1 500 FCFA" in body
    assert "8 000 FCFA" in body
    assert "15 000 FCFA" in body
    assert "7 500 FCFA" not in body
    for forbidden in ("pr_test", "sk_test", "whsec_test", "google-client-secret"):
        assert forbidden not in body


def test_subscription_page_with_session_exposes_the_widget(ui_client):
    session = _login(ui_client)
    response = ui_client.get(
        "/abonnement", cookies={"audiobook_session": session["token"]}
    )
    assert response.status_code == 200, response.text
    body = response.text
    assert "https://cdn.kkiapay.me/k.js" in body
    assert "openKkiapayWidget" in body
    assert 'data-plan="essentiel"' in body
    assert 'data-plan="plus"' in body
    assert 'data-plan="premium"' in body
    assert "pk_test" in body
    assert '"sandbox": true' in body
    assert "audiobook_csrf" in body
    assert "pr_test" not in body
    assert "sk_test" not in body
    assert "whsec_test" not in body


def test_return_page_polls_the_server_side_order(ui_client):
    session = _login(ui_client)
    order_id = "00000000-0000-4000-8000-000000000123"
    response = ui_client.get(
        f"/abonnement/retour?order_id={order_id}",
        cookies={"audiobook_session": session["token"]},
    )
    assert response.status_code == 200, response.text
    body = response.text
    assert order_id in body
    assert "/api/v1/payments/orders/" in body
    assert "Vérification en cours" in body


def test_return_page_without_session_does_not_leak_an_order(ui_client):
    order_id = "00000000-0000-4000-8000-000000000123"
    response = ui_client.get(f"/abonnement/retour?order_id={order_id}")
    assert response.status_code == 200
    assert "Se connecter avec Google" in response.text
    assert order_id not in response.text
