"""Service: Auth."""
from __future__ import annotations


from .. import auth
from ..errors import ForbiddenError, UnauthorizedError, UnavailableError
from ..service_auth import post_signed_json
from .base import BaseService


class AuthService(BaseService):
    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def dev_login(
        self, email: str, display_name: str = "", *, request_id: str = ""
    ) -> dict:
        if not self.settings.dev_auth:
            raise ForbiddenError(
                "development authentication is disabled",
                code="DEV_AUTH_DISABLED",
            )
        listener = self.repo.create_listener(email, display_name)
        if listener["status"] != "active":
            raise ForbiddenError("listener account is not active", code="ACCOUNT_INACTIVE")
        issued = auth.issue_session(self.repo, listener["id"], self.settings)
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(listener["id"]),
            action="auth.dev_login",
            target_type="listener",
            target_id=str(listener["id"]),
            outcome="success",
            request_id=request_id,
        )
        return {
            "listener": listener,
            "token": issued.token,
            "csrf_token": issued.csrf_token,
            "expires_at": issued.expires_at,
        }

    def google_login(
        self, claims: dict, *, request_id: str = ""
    ) -> tuple[dict, auth.IssuedSession]:
        subject = str(claims["sub"])
        email = str(claims["email"]).strip()
        listener = self.repo.get_listener_by_identity("google", subject)
        if listener is None:
            listener = self.repo.get_listener_by_email(email)
            if listener is None:
                listener = self.repo.create_listener(
                    email, str(claims.get("name") or "")
                )
            self.repo.create_identity(listener["id"], "google", subject)
            listener = self.repo.get_listener_by_identity("google", subject) or listener
        if listener["status"] != "active":
            raise ForbiddenError("listener account is not active", code="ACCOUNT_INACTIVE")
        issued = auth.issue_session(self.repo, listener["id"], self.settings)
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(listener["id"]),
            action="auth.google_login",
            target_type="listener",
            target_id=str(listener["id"]),
            outcome="success",
            request_id=request_id,
        )
        return listener, issued

    def sso_exchange(self, code: str, *, request_id: str = "") -> dict:
        """Exchange a one-time portal code for the AURA account it represents."""
        if not self.settings.aura_api_base_url or not self.settings.aura_sso_secret:
            raise UnavailableError("SSO is not configured", code="SSO_DISABLED")
        return post_signed_json(
            self.settings.aura_api_base_url,
            "/api/v1/internal/sso/token",
            {
                "code": code,
                "client": "audiobook",
                "redirect_uri": self.settings.sso_redirect_uri,
            },
            self.settings.aura_sso_secret,
        )

    def sso_login(
        self, claims: dict, *, request_id: str = ""
    ) -> tuple[dict, auth.IssuedSession]:
        aura_user_id = str(claims.get("user_id") or "").strip()
        if not aura_user_id:
            raise UnauthorizedError(
                "SSO response is missing the AURA user id",
                code="SSO_INVALID_CLAIMS",
            )
        email = str(claims.get("email") or "").strip()
        listener = self.repo.get_listener_by_aura_user_id(aura_user_id)
        if listener is None:
            if not email:
                raise UnauthorizedError(
                    "SSO response is missing the account email",
                    code="SSO_INVALID_CLAIMS",
                )
            listener = self.repo.get_listener_by_email(email)
            if listener is None:
                listener = self.repo.create_listener(
                    email, str(claims.get("display_name") or "")
                )
            listener = self.repo.link_listener_aura_user(
                listener["id"], aura_user_id
            )
        if listener["status"] != "active":
            raise ForbiddenError(
                "listener account is not active", code="ACCOUNT_INACTIVE"
            )
        issued = auth.issue_session(self.repo, listener["id"], self.settings)
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(listener["id"]),
            action="auth.sso_login",
            target_type="listener",
            target_id=str(listener["id"]),
            outcome="success",
            request_id=request_id,
        )
        return listener, issued

    def authenticate(self, raw_token: str, *, source: str) -> auth.Principal:
        return auth.authenticate(self.repo, raw_token, source=source)

    def logout(self, principal: auth.Principal, *, request_id: str = "") -> None:
        self.repo.revoke_session(principal.session_id)
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="auth.logout",
            target_type="session",
            target_id=str(principal.session_id),
            outcome="success",
            request_id=request_id,
        )

    # ------------------------------------------------------------------
