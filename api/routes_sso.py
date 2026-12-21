"""Browser authorize endpoint and server-to-server token exchange for SSO.

The visitor signs in on the portal only; the audiobook service receives a
short-lived one-time code and exchanges it, with a signed server call, for the
account it represents. No cookie is shared between the two origins.
"""
import json
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from . import sso
from .authz import authenticate_public
from .config import settings
from .service_auth import verify_signature
from .store import repo

router = APIRouter()


@router.get("/connexion/sso")
def sso_authorize(request: Request, client: str = "", redirect_uri: str = "", state: str = ""):
    """Mint a one-time code for a signed-in visitor, or send it to sign-in first."""
    if not sso.allowed_redirect(client, redirect_uri):
        raise HTTPException(status_code=400, detail="unknown client")
    try:
        principal = authenticate_public(request)
    except HTTPException:
        next_url = "/connexion/sso?" + urlencode(
            {"client": client, "redirect_uri": redirect_uri, "state": state}
        )
        return RedirectResponse(
            "/api/public/auth/google?" + urlencode({"next": next_url}), status_code=302
        )
    code = sso.mint_code(repo, principal["id"], client, redirect_uri)
    query = urlencode({"code": code, "state": state})
    separator = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(
        f"{redirect_uri}{separator}{query}",
        status_code=302,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/api/v1/internal/sso/token")
async def sso_token(request: Request):
    """Exchange a signed, single-use code for the account it represents."""
    if not settings.sso_secret:
        raise HTTPException(status_code=503, detail="sso disabled")
    body = await request.body()
    stamp = request.headers.get("x-aura-timestamp", "")
    signature = request.headers.get("x-aura-signature", "")
    if not verify_signature(settings.sso_secret, stamp, body, signature, skew=settings.sso_skew):
        raise HTTPException(status_code=401, detail="invalid signature")
    try:
        payload = json.loads(body)
        code = str(payload["code"])
        client = str(payload["client"])
        redirect_uri = str(payload["redirect_uri"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=400, detail="invalid payload") from None
    user_id = sso.consume_code(repo, code, client, redirect_uri)
    if user_id is None:
        raise HTTPException(status_code=401, detail="invalid code")
    user = repo.get_user(user_id)
    if user is None:
        # The account may have been deleted since the code was minted.
        raise HTTPException(status_code=401, detail="invalid code")
    return {
        "user_id": user_id,
        "email": str(user["email"] or ""),
        "display_name": str(user["display_name"] or ""),
    }
