from __future__ import annotations

from dataclasses import replace

from audiobook.repository import Repository


def _enable_sso(client, monkeypatch) -> None:
    monkeypatch.setattr(
        client.app.state,
        "settings",
        replace(
            client.app.state.settings,
            aura_public_url="https://aura.test",
            aura_sso_secret="sso-secret",
        ),
    )


def test_start_redirects_to_the_portal_with_a_state_cookie(client, monkeypatch) -> None:
    _enable_sso(client, monkeypatch)
    response = client.get("/api/v1/auth/sso/start", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("https://aura.test/connexion/sso?")
    assert "client=audiobook" in location
    state = client.cookies.get("aura_sso_state")
    assert state
    assert f"state={state}" in location


def test_start_refuses_a_protocol_relative_return_to(client, monkeypatch) -> None:
    _enable_sso(client, monkeypatch)
    response = client.get(
        "/api/v1/auth/sso/start",
        params={"return_to": "//evil.example"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert client.cookies.get("aura_sso_return") == "/"


def test_callback_rejects_an_invalid_state(client) -> None:
    response = client.get(
        "/api/v1/auth/sso/callback",
        params={"code": "c", "state": "forged"},
        cookies={"aura_sso_state": "expected"},
        follow_redirects=False,
    )
    assert response.status_code == 401


def test_callback_links_or_creates_the_listener_and_opens_a_session(
    client, repo: Repository, monkeypatch
) -> None:
    def fake_exchange(code: str, **kwargs) -> dict:
        assert code == "c"
        return {
            "user_id": "aura-1",
            "email": "camille@example.com",
            "display_name": "Camille",
        }

    monkeypatch.setattr(client.app.state.service, "sso_exchange", fake_exchange)
    response = client.get(
        "/api/v1/auth/sso/callback",
        params={"code": "c", "state": "s"},
        cookies={"aura_sso_state": "s"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    listener = repo.get_listener_by_aura_user_id("aura-1")
    assert listener is not None
    assert listener["email"] == "camille@example.com"
    assert "audiobook_session" in response.cookies
