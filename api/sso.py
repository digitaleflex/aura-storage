"""Cross-origin single sign-on between the public portal and the audiobook service.

No cookie is shared between the two origins: the portal mints a short-lived,
single-use code for an already signed-in visitor, the audiobook service
exchanges it server-to-server for the account it represents, then creates its
own local session.
"""
import hashlib
import secrets
import time
from urllib.parse import urlparse

from .config import settings

CODE_TTL_SECONDS = 60


def code_hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def mint_code(repo, user_id: str, client_id: str, redirect_uri: str, *, now=None) -> str:
    now = int(time.time()) if now is None else int(now)
    code = secrets.token_urlsafe(32)
    repo.create_sso_code(
        code_hash(code), user_id, client_id, redirect_uri, now, now + CODE_TTL_SECONDS
    )
    return code


def consume_code(repo, code: str, client_id: str, redirect_uri: str, *, now=None):
    now = int(time.time()) if now is None else int(now)
    row = repo.consume_sso_code(code_hash(code), client_id, redirect_uri, now)
    return row["user_id"] if row else None


def allowed_redirect(client_id: str, redirect_uri: str) -> bool:
    """Exact match against AURA_SSO_CLIENTS (``client=url,client=url``).

    Empty entries (a trailing comma, an empty configuration) are ignored, and
    an empty client id is never a valid match.
    """
    client_id = str(client_id or "")
    if not client_id:
        return False
    wanted = (client_id, str(redirect_uri or ""))
    for raw_entry in (settings.sso_clients or "").split(","):
        entry = raw_entry.strip()
        if not entry:
            continue
        name, _, uri = entry.partition("=")
        if (name.strip(), uri.strip()) == wanted:
            return True
    return False


def safe_next(target: str) -> str:
    """Only a local absolute path is a valid post-login target.

    Backslashes (``/\\evil.com`` is read as ``//evil.com`` by browsers) and
    control characters (``/<TAB>/evil.com``) are refused as well.
    """
    target = str(target or "")
    if "\\" in target or any(ord(char) < 0x20 for char in target):
        return "/"
    parsed = urlparse(target)
    if target.startswith("/") and not target.startswith("//") and not parsed.scheme:
        return target
    return "/"
