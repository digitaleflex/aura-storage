from __future__ import annotations

from dataclasses import replace
from urllib.parse import unquote

from starlette.responses import Response

from audiobook.config import Settings
from audiobook.repository import Repository
from audiobook.routes.sso import _clear_sso_cookies


def _standalone_settings(**overrides) -> Settings:
    return replace(
        Settings(dsn="postgresql://test/test", cookie_secure=False), **overrides
    )


def test_sso_configured_requires_the_api_base_url() -> None:
    settings = _standalone_settings(
        aura_public_url="https://aura.test",
        aura_sso_secret="sso-secret",
        aura_api_base_url="",
    )
    assert settings.sso_configured is False
    assert replace(settings, aura_api_base_url="https://api.test").sso_configured


def test_sso_cookies_are_cleared_with_the_domain_they_were_set_with() -> None:
    response = Response()
    _clear_sso_cookies(
        response, _standalone_settings(cookie_domain=".aura.test")
    )
    headers = response.headers.getlist("set-cookie")
    for cookie in ("aura_sso_state", "aura_sso_return"):
        matching = [header for header in headers if header.startswith(cookie + "=")]
        assert matching, f"{cookie} was not cleared"
        assert "Domain=.aura.test" in matching[0]
        assert "Path=/api/v1/auth" in matching[0]


def _enable_sso(client, monkeypatch) -> None:
    monkeypatch.setattr(
        client.app.state,
        "settings",
        replace(
            client.app.state.settings,
            aura_public_url="https://aura.test",
            aura_sso_secret="sso-secret",
            aura_api_base_url="https://api.test",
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
    # The target is percent-encoded so the cookie serializer never quotes it.
    assert unquote(client.cookies.get("aura_sso_return")) == "/"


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
