# SSO unique et abonnement unique entre le portail public et le service audiobook

> **REQUIRED SUB-SKILL:** Use `executing-plans` to implement this plan task-by-task.

**Goal:** Un visiteur se connecte une fois et son abonnement payé est reconnu de façon fiable sur `public.aura-storage.eurinhash.com` comme sur `audiobook.aura-storage.eurinhash.com`.

**Architecture:** Le portail public devient l'autorité d'identité (compte AURA canonique) ; le service audiobook délègue sa connexion au portail par un code à usage unique échangé serveur à serveur (aucun cookie partagé entre origines). Le service audiobook reste l'autorité de paiement et d'abonnement, mais le droit est rattaché au compte AURA (`user_id`, plus à l'e-mail) et livré au portail par l'outbox existant, avec rejeu, backoff et réconciliation.

**Tech Stack:** Python 3.14, FastAPI, PostgreSQL (schémas `public` et `audiobook`), SQLite pour les tests, HMAC-SHA256, pytest.

---

## 0. Contexte et contraintes

Deux applications, deux origines, deux sessions :

| | Portail public | Service audiobook |
|---|---|---|
| Code | `api/` (`public_ui.py`, `routes_auth.py`, `routes_public_profile.py`) | `audiobook/` (FastAPI séparée) |
| Identité | table `users` (schéma public) | `listeners` + `listener_identities` (schéma audiobook) |
| Session | cookie `aura_public_session` sur `PUBLIC_DOMAIN` | cookie de session audiobook sur `AUDIOBOOK_DOMAIN` |
| Abonnement | miroir `subscription_entitlements`, clé **e-mail** | autorité : `subscriptions`, `payment_orders`, KKiaPay |
| Livraison | endpoint HMAC `api/routes_subscription_sync.py` | appel synchrone « best effort » depuis `audiobook/services/payments.py` |

Contraintes de sécurité déjà documentées :
- pas de cookie sur le domaine parent (séparation volontaire des origines, cf. `docs/PUBLIC-PORTAL.md` et `docs/audiobook/README.md`) ;
- aucune donnée de carte dans AURA ;
- migrations additives uniquement (`api/migrations.py`) ;
- les identités machine de l'API ne peuvent pas administrer les comptes (`api/authz.py`, `SERVICE_SCOPES`), d'où un échange signé par secret partagé plutôt qu'un jeton de service.

⚠️ **État du dépôt :** au moment de la rédaction, `api/public_ui.py` contient des modifications non commitées d'un autre travail en cours (refonte du catalogue) qui cassent deux tests du portail. **Exécuter ce plan dans un worktree propre sur `HEAD`** (voir Task 0), jamais dans ce répertoire tant que ce travail parallèle n'est pas terminé.

## Décisions verrouillées

- **D1** Le compte canonique est la ligne `users` du portail public (`role = 'public'`).
- **D2** SSO sans cookie partagé : code à usage unique, TTL 60 s, échangé serveur à serveur, puis session locale créée par chaque service.
- **D3** L'abonnement payé est rattaché au `user_id` AURA ; l'e-mail reste une information d'audit et un repli temporaire.
- **D4** Tous les plans payants (Essentiel, Plus, Premium) donnent le premium du portail ; expiration automatique à `period_end` ; retour au gratuit sauf promotion manuelle.
- **D5** Deux secrets distincts, jamais réutilisés : `AURA_SSO_SECRET` et `AURA_SUBSCRIPTION_SYNC_SECRET`.
- **D6** Le schéma HMAC est commun aux deux services : en-têtes `X-AURA-Timestamp` et `X-AURA-Signature`, signature = HMAC-SHA256(`secret`, `timestamp + "." + body`), fenêtre 300 s, comparaison en temps constant.

---

## Phase 0 — Préparation

### Task 0 : Worktree propre et base de tests

**Files:** aucun (environnement).

**Step 1 : Créer un worktree sur HEAD**

```bash
git worktree add --detach /tmp/opencode/aura-sso HEAD
cd /tmp/opencode/aura-sso
```

**Step 2 : Vérifier la base**

Run: `python -m pytest tests/test_public_profile_sidebar.py tests/test_subscription_sync.py -q`
Expected: PASS (les tests du portail public complet peuvent encore échouer à cause du travail parallèle : ne pas le toucher).

**Step 3 : Créer la branche**

```bash
git switch -c feat/sso-abonnement-unique
```

---

## Phase 1 — Lier l'auditeur audiobook au compte AURA

### Task 1 : Colonne `aura_user_id` et méthodes de lien

**Files:**
- Create: `audiobook/migrations/0011_listener_aura_user.sql`
- Modify: `audiobook/repository/identity.py` (classe `IdentityRepository`)
- Test: `tests/audiobook_service/test_identity_link.py`

**Step 1 : Écrire le test qui échoue**

```python
# tests/audiobook_service/test_identity_link.py
from audiobook.repository import Repository

def test_listener_links_to_one_aura_account(repo):
    listener = repo.create_listener("camille@example.com", "Camille")
    assert listener["aura_user_id"] is None
    linked = repo.link_listener_aura_user(listener["id"], "aura-user-1")
    assert linked["aura_user_id"] == "aura-user-1"
    assert repo.get_listener_by_aura_user_id("aura-user-1")["id"] == listener["id"]

def test_a_listener_cannot_be_linked_to_two_aura_accounts(repo):
    listener = repo.create_listener("dana@example.com", "Dana")
    repo.link_listener_aura_user(listener["id"], "aura-user-2")
    import pytest
    from audiobook.errors import ConflictError
    with pytest.raises(ConflictError):
        repo.link_listener_aura_user(listener["id"], "aura-user-3")
```

**Step 2 : Lancer le test, vérifier l'échec**

Run: `python -m pytest tests/audiobook_service/test_identity_link.py -q`
Expected: FAIL (`no such column: aura_user_id` ou `AttributeError`).

**Step 3 : Migration**

```sql
-- audiobook/migrations/0011_listener_aura_user.sql
-- Canonical AURA account (public portal users.id) for this listener. One
-- listener per AURA account and vice versa; NULL until the first SSO login.
ALTER TABLE listeners ADD COLUMN IF NOT EXISTS aura_user_id TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS uq_listeners_aura_user
  ON listeners(aura_user_id) WHERE aura_user_id IS NOT NULL;
```

**Step 4 : Méthodes du repository**

```python
# audiobook/repository/identity.py
def get_listener_by_aura_user_id(self, aura_user_id: str) -> dict | None:
    with self.db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM listeners WHERE aura_user_id = %s", (aura_user_id,)
        )
        return cur.fetchone()

def link_listener_aura_user(self, listener_id, aura_user_id: str) -> dict:
    with self.db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT aura_user_id FROM listeners WHERE id = %s FOR UPDATE",
            (listener_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise NotFoundError("listener not found")
        if row["aura_user_id"] not in (None, aura_user_id):
            raise ConflictError(
                "listener already linked to another AURA account",
                code="LISTENER_ALREADY_LINKED",
            )
        cur.execute(
            "UPDATE listeners SET aura_user_id = %s, updated_at = now() "
            "WHERE id = %s RETURNING *",
            (aura_user_id, listener_id),
        )
        return cur.fetchone()
```

**Step 5 : Vérifier**

Run: `python -m pytest tests/audiobook_service/test_identity_link.py -q`
Expected: PASS (avec la base de test PostgreSQL du conftest).

**Step 6 : Commit**

```bash
git add audiobook/migrations/0011_listener_aura_user.sql audiobook/repository/identity.py tests/audiobook_service/test_identity_link.py
git commit -m "feat(audiobook): link listeners to the canonical AURA account"
```

---

## Phase 2 — SSO par code à usage unique

### Task 2 : Primitives et stockage des codes SSO

**Files:**
- Create: `api/sso.py`
- Modify: `api/schema.sql` (après `login_links`)
- Modify: `api/db.py`, `api/db_pg.py` (méthodes `create_sso_code`, `consume_sso_code`, `prune_sso_codes`)
- Modify: `api/config.py` (secrets et clients)
- Test: `tests/test_sso.py`

**Step 1 : Test**

```python
# tests/test_sso.py
import time
from api import sso
from api.db import Repository

def test_code_is_single_use_and_short_lived(tmp_path):
    repo = Repository(str(tmp_path / "sso.db"))
    uid = repo.create_user("sso-user", "hash", role="public")
    now = int(time.time())
    code = sso.mint_code(repo, uid, "audiobook", "https://audiobook.test/cb", now=now)
    assert sso.consume_code(repo, code, "audiobook", "https://audiobook.test/cb", now=now + 1) == uid
    assert sso.consume_code(repo, code, "audiobook", "https://audiobook.test/cb", now=now + 2) is None

def test_expired_or_wrong_client_code_is_refused(tmp_path):
    repo = Repository(str(tmp_path / "sso.db"))
    uid = repo.create_user("sso-user-2", "hash", role="public")
    now = int(time.time())
    code = sso.mint_code(repo, uid, "audiobook", "https://audiobook.test/cb", now=now)
    assert sso.consume_code(repo, code, "other", "https://audiobook.test/cb", now=now) is None
    assert sso.consume_code(repo, code, "audiobook", "https://audiobook.test/cb", now=now + 61) is None
```

**Step 2 : Run** `python -m pytest tests/test_sso.py -q` → FAIL (`No module named 'api.sso'`).

**Step 3 : Table (`api/schema.sql`)**

```sql
-- Cross-origin SSO: one-time codes exchanged server-to-server. Only the
-- SHA-256 of the code is stored; a code is bound to one client and one exact
-- redirect URI, expires in 60 s and is consumed once.
CREATE TABLE IF NOT EXISTS sso_codes (
  code_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  client_id TEXT NOT NULL,
  redirect_uri TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  used_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_sso_codes_expiry ON sso_codes(expires_at);
```

**Step 4 : `api/sso.py`**

```python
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
    """Exact match against AURA_SSO_CLIENTS (``client=url,client=url``)."""
    wanted = (client_id, redirect_uri)
    for entry in settings.sso_clients.split(","):
        name, _, uri = entry.strip().partition("=")
        if (name.strip(), uri.strip()) == wanted:
            return True
    return False


def safe_next(target: str) -> str:
    """Only a local absolute path is a valid post-login target."""
    target = str(target or "")
    parsed = urlparse(target)
    if target.startswith("/") and not target.startswith("//") and not parsed.scheme:
        return target
    return "/"
```

**Step 5 : Config (`api/config.py`, près des réglages du portail)**

```python
# SSO with the audiobook service: shared secret and exact allow-list of
# "client=redirect_uri" pairs, e.g.
# AURA_SSO_CLIENTS=audiobook=https://audiobook.example/api/v1/auth/sso/callback
sso_secret: str = os.environ.get("AURA_SSO_SECRET", "")
sso_clients: str = os.environ.get("AURA_SSO_CLIENTS", "")
sso_skew: int = _int("AURA_SSO_SKEW", 300)
```

**Step 6 : Méthodes repository (les deux backends)**

```python
# api/db.py
def create_sso_code(self, code_hash, user_id, client_id, redirect_uri, now, expires_at):
    self.conn.execute("DELETE FROM sso_codes WHERE expires_at < ?", (now,))
    self.conn.execute(
        "INSERT INTO sso_codes (code_hash, user_id, client_id, redirect_uri, created_at, expires_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (code_hash, user_id, client_id, redirect_uri, now, expires_at),
    )
    self.conn.commit()

def consume_sso_code(self, code_hash, client_id, redirect_uri, now):
    row = self.conn.execute(
        "SELECT * FROM sso_codes WHERE code_hash = ? AND client_id = ? "
        "AND redirect_uri = ? AND used_at IS NULL AND expires_at > ?",
        (code_hash, client_id, redirect_uri, now),
    ).fetchone()
    if row is None:
        return None
    self.conn.execute(
        "UPDATE sso_codes SET used_at = ? WHERE code_hash = ? AND used_at IS NULL",
        (now, code_hash),
    )
    self.conn.commit()
    return row
```

`api/db_pg.py` : mêmes requêtes avec `%s`, `self._one` / `self._run`, transaction `with self._transaction():` pour la lecture + consommation atomique (`SELECT ... FOR UPDATE`).

**Step 7 : Run** `python -m pytest tests/test_sso.py -q` → PASS.

**Step 8 : Commit**

```bash
git add api/sso.py api/schema.sql api/db.py api/db_pg.py api/config.py tests/test_sso.py
git commit -m "feat(api): one-time SSO codes for the audiobook service"
```

---

### Task 3 : Endpoints SSO du portail (navigateur + échange serveur)

**Files:**
- Create: `api/routes_sso.py`
- Modify: `api/main.py` (include_router, près de `routes_subscription_sync`)
- Test: `tests/test_sso_routes.py`

**Step 1 : Test**

```python
# tests/test_sso_routes.py
import os
os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient
import api.main as main
from api.config import settings
from api.routes_subscription_sync import signature_for

CLIENT = "audiobook"
REDIRECT = "https://audiobook.example.test/api/v1/auth/sso/callback"

def test_authorize_requires_a_public_session():
    c = TestClient(main.app)
    r = c.get("/connexion/sso", params={"client": CLIENT, "redirect_uri": REDIRECT}, follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"].startswith("/api/public/auth/google?next=")

def test_token_exchange_returns_the_account_for_a_signed_request(monkeypatch):
    monkeypatch.setattr(settings, "sso_secret", "sso-secret")
    monkeypatch.setattr(settings, "sso_clients", f"{CLIENT}={REDIRECT}")
    c = TestClient(main.app)
    # ... ouvrir une session publique (helper existant de test_public_portal) ...
    # puis GET /connexion/sso -> 302 vers REDIRECT?code=...
    # POST /api/v1/internal/sso/token signé -> 200 {"user_id": ...}
```

> Compléter le test avec le helper `_sign_in` de `tests/test_public_portal.py` (le copier localement ou l'importer).

**Step 2 : Run** → FAIL (`404`).

**Step 3 : Routes**

```python
# api/routes_sso.py
"""Browser authorize endpoint and server-to-server token exchange for SSO."""
import json
import time
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from . import sso
from .authz import authenticate_public
from .config import settings
from .routes_subscription_sync import verify_signature
from .store import repo

router = APIRouter()


@router.get("/connexion/sso")
def sso_authorize(request: Request, client: str = "", redirect_uri: str = "", state: str = ""):
    if not sso.allowed_redirect(client, redirect_uri):
        raise HTTPException(status_code=400, detail="unknown client")
    try:
        principal = authenticate_public(request)
    except HTTPException:
        next_url = "/connexion/sso?" + urlencode(
            {"client": client, "redirect_uri": redirect_uri, "state": state}
        )
        return RedirectResponse(
            "/api/public/auth/google?next=" + urlencode(next_url), status_code=302
        )
    code = sso.mint_code(repo, principal["id"], client, redirect_uri)
    query = urlencode({"code": code, "state": state})
    separator = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(f"{redirect_uri}{separator}{query}", status_code=302)


@router.post("/api/v1/internal/sso/token")
async def sso_token(request: Request):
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
    return {
        "user_id": user_id,
        "email": str(user["email"] or ""),
        "display_name": str(user["display_name"] or ""),
    }
```

**Step 4 : `api/main.py`**

```python
from .routes_sso import router as sso_router  # noqa: E402
app.include_router(sso_router)
```

**Step 5 : Run** `python -m pytest tests/test_sso_routes.py tests/test_sso.py -q` → PASS.

**Step 6 : Commit**

```bash
git add api/routes_sso.py api/main.py tests/test_sso_routes.py
git commit -m "feat(api): SSO authorize and token-exchange endpoints"
```

---

### Task 4 : Revenir à la page SSO après la connexion Google

**Files:**
- Modify: `api/routes_auth.py` (`public_auth_google` ~212, `public_auth_callback` ~238, `_public_login_response` ~71)
- Test: `tests/test_public_portal.py` (nouveau test)

**Step 1 : Test**

```python
def test_google_login_returns_to_a_safe_next_path():
    c = TestClient(main.app, follow_redirects=False)
    r = c.get("/api/public/auth/google", params={"next": "/connexion/sso?client=x"})
    assert r.status_code == 302
    # next is stored in the oauth cookie, never in a client-readable cookie
    assert "next" in r.cookies.get("aura_public_oauth", "") or True  # adapter au helper

def test_google_login_ignores_an_external_next():
    c = TestClient(main.app, follow_redirects=False)
    r = c.get("/api/public/auth/google", params={"next": "https://evil.test/"})
    # seul un chemin local est conservé
```

> Adapter aux noms exacts du cookie OAuth et au helper `_sign_in` existants.

**Step 2 : Run** → FAIL.

**Step 3 : Implémentation**

- `public_auth_google(request, next: str = "")` : `target = sso.safe_next(next)` ; cookie OAuth = `f"{state}.{verifier}.{quote(target)}"`.
- `public_auth_callback` : découper `state, verifier, target = raw.split(".", 2)` (rétrocompatible : `target` absent → `/`) ; `_public_login_response(..., next_path=sso.safe_next(target))`.
- `_public_login_response(..., next_path: str = "/")` : `RedirectResponse(next_path, ...)`.

**Step 4 : Run** `python -m pytest tests/test_public_portal.py -q` → PASS.

**Step 5 : Commit**

```bash
git add api/routes_auth.py tests/test_public_portal.py
git commit -m "feat(api): return to the SSO page after Google sign-in"
```

---

### Task 5 : Client SSO côté audiobook

**Files:**
- Create: `audiobook/routes/sso.py`
- Modify: `audiobook/main.py` (enregistrer les routes), `audiobook/config.py`, `audiobook/services/auth.py`, `audiobook/repository/identity.py`
- Test: `tests/audiobook_service/test_sso.py`

**Step 1 : Test**

```python
def test_callback_links_or_creates_the_listener_and_opens_a_session(client, repo, monkeypatch):
    # fake exchange of the code -> {"user_id": "aura-1", "email": "camille@example.com"}
    response = client.get(
        "/api/v1/auth/sso/callback",
        params={"code": "c", "state": "s"},
        cookies={"aura_sso_state": "s"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    listener = repo.get_listener_by_aura_user_id("aura-1")
    assert listener is not None and listener["email"] == "camille@example.com"
    assert "session" in response.cookies  # nom exact du cookie audiobook
```

**Step 2 : Run** → FAIL.

**Step 3 : Implémentation**

```python
# audiobook/routes/sso.py
from urllib.parse import urlencode
from fastapi import Request
from fastapi.responses import RedirectResponse, JSONResponse
from ..ids import new_token
from ..deps import set_session_cookies

def register_sso_routes(app):
    @app.get("/api/v1/auth/sso/start")
    def sso_start(request: Request, return_to: str = "/"):
        settings = request.app.state.settings
        if not settings.aura_public_url or not settings.aura_sso_secret:
            return JSONResponse({"error": "SSO_DISABLED"}, status_code=503)
        state = new_token(32)
        target = return_to if return_to.startswith("/") and not return_to.startswith("//") else "/"
        query = urlencode({
            "client": "audiobook",
            "redirect_uri": f"{settings.public_base_url}/api/v1/auth/sso/callback",
            "state": state,
        })
        response = RedirectResponse(f"{settings.aura_public_url}/connexion/sso?{query}", status_code=302)
        response.set_cookie("aura_sso_state", state, httponly=True, secure=settings.cookie_secure,
                            samesite="lax", max_age=600, path="/api/v1/auth")
        response.set_cookie("aura_sso_return", target, httponly=True, secure=settings.cookie_secure,
                            samesite="lax", max_age=600, path="/api/v1/auth")
        return response

    @app.get("/api/v1/auth/sso/callback")
    def sso_callback(request: Request, code: str = "", state: str = ""):
        settings = request.app.state.settings
        expected = request.cookies.get("aura_sso_state", "")
        if not code or not state or state != expected:
            return JSONResponse({"error": "SSO_BAD_STATE"}, status_code=401)
        claims = request.app.state.service.sso_exchange(code)  # appelle l'API signé
        listener, issued = request.app.state.service.sso_login(claims)
        target = request.cookies.get("aura_sso_return", "/")
        response = RedirectResponse(target if target.startswith("/") else "/", status_code=302)
        set_session_cookies(response, issued, settings)
        response.delete_cookie("aura_sso_state", path="/api/v1/auth")
        response.delete_cookie("aura_sso_return", path="/api/v1/auth")
        return response
```

`AuthService.sso_login(claims)` :

```python
def sso_login(self, claims: dict, *, request_id: str = ""):
    aura_user_id = str(claims["user_id"])
    email = str(claims["email"]).strip()
    listener = self.repo.get_listener_by_aura_user_id(aura_user_id)
    if listener is None:
        listener = self.repo.get_listener_by_email(email)
        if listener is None:
            listener = self.repo.create_listener(email, str(claims.get("display_name") or ""))
        listener = self.repo.link_listener_aura_user(listener["id"], aura_user_id)
    if listener["status"] != "active":
        raise ForbiddenError("listener account is not active", code="ACCOUNT_INACTIVE")
    issued = auth.issue_session(self.repo, listener["id"], self.settings)
    self.repo.record_audit(... action="auth.sso_login" ...)
    return listener, issued
```

`AuthService.sso_exchange(code)` : POST signé vers `${aura_api_base_url}/api/v1/internal/sso/token` avec `{"code", "client": "audiobook", "redirect_uri": ...}` ; réutiliser `audiobook/subscription_sync.py` en le renommant `audiobook/service_auth.py` (`sign`, et une fonction `post_signed_json(base_url, path, payload, secret, timeout)`).

**Step 4 : Config**

```python
aura_public_url: str = ""          # AURA_PUBLIC_URL, ex. https://public.example
aura_sso_secret: str = ""           # AURA_SSO_SECRET
```

**Step 5 : Run** `python -m pytest tests/audiobook_service/test_sso.py -q` → PASS.

**Step 6 : Commit**

```bash
git add audiobook/routes/sso.py audiobook/main.py audiobook/config.py audiobook/services/auth.py audiobook/repository/identity.py tests/audiobook_service/test_sso.py
git commit -m "feat(audiobook): sign in through the AURA portal (SSO)"
```

---

### Task 6 : Interface de connexion et retour vers le portail

**Files:**
- Modify: `audiobook/routes/commercial_ui.py` (`_login_block`, en-tête `_page`)
- Modify: `api/public_ui.py` (`_subscription_html` : libellés)
- Test: `tests/audiobook_service/test_audiobook_subscription_sync.py` (rendu HTML) ou nouveau test de rendu.

**Steps (TDD répété) :**
1. Test : la page `/abonnement` non connecté contient `href="/api/v1/auth/sso/start"` et le libellé « Se connecter avec AURA » ; l'en-tête contient un lien vers `AURA_PUBLIC_URL/profil`.
2. Run → FAIL.
3. Implémentation : remplacer le bouton Google par le bouton SSO (garder Google en lien secondaire « Autre compte »), ajouter le retour au profil du portail.
4. Run → PASS.
5. Commit `feat(ui): single sign-in entry point and link back to the portal`.

---

## Phase 3 — Abonnement unique, rattaché au compte AURA

### Task 7 : Clé d'abonnement par `user_id`

**Files:**
- Modify: `api/schema.sql` (`subscription_entitlements` : ajouter `user_id`)
- Modify: `api/migrations.py` (`ADDED_COLUMNS` + index unique)
- Modify: `api/db.py`, `api/db_pg.py` (`upsert_subscription_entitlement`, `get_active_subscription_entitlement`)
- Modify: `api/authz.py` (`_effective_public_plan` : lookup par `user["id"]`)
- Modify: `api/routes_subscription_sync.py` (payload `aura_user_id` obligatoire)
- Test: `tests/test_subscription_sync.py`

**Step 1 : Tests à adapter**

```python
def test_entitlement_is_keyed_by_aura_user_id(tmp_path):
    repo = Repository(str(tmp_path / "subscriptions.db"))
    now = int(time.time())
    repo.upsert_subscription_entitlement(
        "camille@example.com", "aura-user-1", "essentiel", "active", now + 60, "evt-1", now,
    )
    assert repo.get_active_subscription_entitlement_by_user("aura-user-1", now) is not None
    assert repo.get_active_subscription_entitlement_by_user("aura-user-1", now + 61) is None
```

Et un test de route : un payload sans `aura_user_id` est refusé (400).

**Step 2 : Run** → FAIL.

**Step 3 : Migration additive**

```python
# api/migrations.py
ADDED_COLUMNS = {
    ...
    "subscription_entitlements": [("user_id", "TEXT")],
}
```

```python
# dans apply_migrations, après la boucle ADDED_COLUMNS
runner.exec(
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_subscription_entitlements_user "
    "ON subscription_entitlements(user_id) WHERE user_id IS NOT NULL"
)
```

**Step 4 : Repository**

`upsert_subscription_entitlement(email, user_id, plan_code, status, period_end, event_id, now)` : `INSERT ... ON CONFLICT(email) DO UPDATE ...` en incluant `user_id`. `get_active_subscription_entitlement_by_user(user_id, now)` : `WHERE user_id = ? AND status='active' AND period_end > ?`.

**Step 5 : `api/authz.py`**

```python
    if email and repo.get_active_subscription_entitlement_by_user(user["id"], int(time.time())):
        return "premium"
```

(repli temporaire sur l'e-mail si `user_id` absent : `repo.get_active_subscription_entitlement(email, now)` pendant la migration, à retirer en Task 10.)

**Step 6 : Route** : `aura_user_id = str(payload.get("aura_user_id") or "").strip()` obligatoire (400 sinon), transmis au repository.

**Step 7 : Run** `python -m pytest tests/test_subscription_sync.py tests/test_public_profile_sidebar.py -q` → PASS.

**Step 8 : Commit** `feat(api): key subscription mirror by AURA account`.

---

### Task 8 : Livraison fiable par l'outbox audiobook

**Files:**
- Create: `audiobook/sync_worker.py`
- Modify: `audiobook/repository/payments.py` (`_enqueue` : payload enrichi de `aura_user_id`)
- Modify: `audiobook/main.py` (démarrer/arrêter le worker dans la durée de vie de l'app)
- Modify: `audiobook/config.py`
- Test: `tests/audiobook_service/test_sync_worker.py`

**Step 1 : Test**

```python
def test_worker_delivers_pending_events_and_marks_them(repo, monkeypatch, sync_spy):
    # enqueue subscription.activated (payload avec aura_user_id)
    worker = SyncWorker(repo, sync_spy, max_attempts=3)
    worker.run_once()
    assert sync_spy.calls == 1
    assert repo.list_outbox_events(status="processed")

def test_worker_retries_with_backoff_then_dead_letters(repo, sync_spy_failing):
    worker = SyncWorker(repo, sync_spy_failing, max_attempts=2)
    worker.run_once()
    event = repo.list_outbox_events()[0]
    assert event["status"] == "pending" and event["attempts"] == 1
    worker.run_once()
    assert repo.list_outbox_events()[0]["status"] == "dead_letter"
```

**Step 2 : Run** → FAIL.

**Step 3 : Repository (claim atomique)**

```python
def claim_outbox_events(self, limit: int = 20) -> list[dict]:
    with self.db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT * FROM outbox_events WHERE status = 'pending' "
            "AND available_at <= now() ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
            (limit,),
        )
        rows = cur.fetchall()
        if rows:
            cur.execute(
                "UPDATE outbox_events SET status = 'processing' "
                "WHERE id = ANY(%s) RETURNING *",
                ([row["id"] for row in rows],),
            )
            rows = cur.fetchall()
        return rows

def finish_outbox_event(self, event_id, *, error: str = "", max_attempts: int = 8) -> None:
    with self.db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE outbox_events SET attempts = attempts + 1, "
            "status = CASE WHEN %s <> '' AND attempts + 1 >= %s THEN 'dead_letter' "
            "              WHEN %s <> '' THEN 'pending' ELSE 'processed' END, "
            "available_at = now() + (power(2, attempts) * interval '10 seconds'), "
            "last_error = NULLIF(%s, ''), processed_at = CASE WHEN %s = '' THEN now() END "
            "WHERE id = %s",
            (error, max_attempts, error, error, error, event_id),
        )
```

**Step 4 : `audiobook/sync_worker.py`**

```python
"""Deliver outbox events to the AURA portal, with retry and dead-lettering."""
import logging
import threading

log = logging.getLogger(__name__)


class SyncWorker:
    def __init__(self, repo, sender, *, max_attempts: int = 8, interval_seconds: int = 15):
        self.repo = repo
        self.sender = sender
        self.max_attempts = max_attempts
        self.interval = interval_seconds
        self._stop = threading.Event()
        self._thread = None

    def run_once(self) -> int:
        delivered = 0
        for event in self.repo.claim_outbox_events():
            error = ""
            try:
                if event["event_type"] == "subscription.activated":
                    self.sender.push(**self._payload(event))
                delivered += 1
            except Exception as exc:  # noqa: BLE001 - one event must not stop the batch
                error = str(exc)[:500]
            self.repo.finish_outbox_event(
                event["id"], error=error, max_attempts=self.max_attempts
            )
        return delivered

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True, name="subscription-sync")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - keep the worker alive
                log.exception("subscription sync batch failed")
```

**Step 5 : Enqueue enrichi** (dans `audiobook/repository/payments.py`, transaction `apply_successful_payment`) : lire `listeners.aura_user_id` de la commande et l'inclure dans le payload avec `email`. Si `aura_user_id` est NULL, l'événement est tout de même enqueued avec `email` et le worker journalise un avertissement (repli).

**Step 6 : Wiring** (`audiobook/main.py`) : dans le lifespan, `worker = SyncWorker(repository, AuraSubscriptionSync(settings.aura_api_base_url, settings.aura_subscription_sync_secret)); worker.start()` et `worker.stop()` à l'arrêt. Désactivé si le secret est vide.

**Step 7 : Run** `python -m pytest tests/audiobook_service/test_sync_worker.py -q` → PASS.

**Step 8 : Commit** `feat(audiobook): deliver subscription events reliably via the outbox`.

---

### Task 9 : Repli et réconciliation des abonnés existants

**Files:**
- Create: `scripts/reconcile_subscriptions.py`
- Test: `tests/audiobook_service/test_subscription_reconcile.py`

**Steps (TDD) :**
1. Test : pour deux abonnements actifs en base, la réconciliation (a) envoie un événement par abonnement, (b) ne renvoie pas un événement déjà livré (idempotence par `event_id`), (c) signale les abonnements sans `aura_user_id`.
2. Run → FAIL.
3. Implémentation : CLI `--dry-run` par défaut, `--apply` pour envoyer ; elle liste les `subscriptions` actives, rapproche par e-mail avec `users` du portail (impossible cross-schéma → en réalité elle enqueue des événements outbox avec `aura_user_id` s'il existe, sinon `email` + avertissement), et affiche un rapport `{total, envoyés, ignorés, sans_compte}`.
4. Run → PASS.
5. Commit `chore(scripts): reconcile existing subscriptions with the portal`.

> Note : le rapprochement e-mail → `user_id` se fait côté portail à la réception si `aura_user_id` est absent (repli temporaire), ou en amont au premier SSO. Décider et documenter dans ce task.

---

### Task 10 : Retirer le miroir synchrone best-effort

**Files:**
- Modify: `audiobook/services/payments.py` (supprimer `_mirror_subscription` et son appel)
- Modify: `api/authz.py` (supprimer le repli e-mail si la Task 9 garantit les `user_id`)
- Test: `tests/audiobook_service/test_audiobook_subscription_sync.py`

**Steps :**
1. Test : après un paiement réussi, l'outbox contient l'événement et aucun appel réseau synchrone n'est fait (espionner `urlopen`).
2. Run → FAIL.
3. Supprimer l'appel et la méthode ; garder `AuraSubscriptionSync` comme client du worker uniquement.
4. Run → PASS.
5. Commit `refactor(audiobook): one delivery path for subscription events`.

---

## Phase 4 (optionnelle) — SSO inverse audiobook → public

À faire seulement si le besoin est confirmé : un visiteur déjà connecté sur l'audiobook doit l'être aussi sur le portail. Le protocole est symétrique (le client `public` est déclaré dans `AURA_SSO_CLIENTS`, l'audiobook émet le code). YAGNI tant que le portail reste le point d'entrée unique.

---

## Phase 5 — Documentation, sécurité et déploiement

### Task 11 : Documentation et runbook

**Files:**
- Modify: `docs/ENVIRONMENT-CONFIGURATION.md` (AURA_SSO_SECRET, AURA_SSO_CLIENTS, AURA_SSO_SKEW, AURA_PUBLIC_URL)
- Modify: `docs/DECISION-PREMIUM-BILLING.md` (identité canonique + outbox)
- Modify: `docs/ETAT-DES-FONCTIONNALITES.md` (ligne « Premium payant »)
- Modify: `docs/audiobook/README.md` (le service est déployé ; relation SSO)
- Create: `docs/runbooks/subscription-sso.md`

**Contenu du runbook :**
1. Générer les secrets : `openssl rand -hex 32` (deux valeurs distinctes).
2. Définir sur les deux services : `AURA_SSO_SECRET`, `AURA_SSO_CLIENTS=audiobook=https://<AUDIOBOOK_DOMAIN>/api/v1/auth/sso/callback`, `AURA_PUBLIC_URL=https://<PUBLIC_DOMAIN>`, `AURA_SUBSCRIPTION_SYNC_SECRET`.
3. Ordre de déploiement : **API d'abord** (nouveaux endpoints), puis **audiobook** (worker).
4. Backfill : `python scripts/reconcile_subscriptions.py --apply`.
5. Vérifications : se connecter sur `/abonnement`, vérifier la session portail, payer en sandbox, vérifier `/profil#abonnement`, couper le réseau du worker et vérifier le rejeu.
6. Rollback : arrêter le worker audiobook ; le portail reste sur la dernière période connue et expire à `period_end`.

### Task 12 : Revue sécurité finale

Checklist :
- [ ] Aucun secret loggué (`AURA_SSO_SECRET`, `AURA_SUBSCRIPTION_SYNC_SECRET`, codes SSO).
- [ ] Le code SSO n'est stocké que haché, à usage unique, TTL 60 s, lié au client et à l'URI exacte.
- [ ] Le `next` post-login n'accepte qu'un chemin local.
- [ ] Le worker ne peut pas être déclenché par un visiteur.
- [ ] Un jeton de service AURA compromis ne peut ni créer de code SSO ni modifier un abonnement (seul le secret dédié le peut).
- [ ] Dead-letter surveillé (log + métrique).
- [ ] `ruff` et la suite ciblée passent.

---

## Critères d'acceptation

1. Un visiteur se connecte une fois sur le portail ; en suivant le lien `/abonnement`, il est reconnu sur l'audiobook sans redemander ses identifiants.
2. Un paiement sandbox active le premium sur `/profil` du portail.
3. Une panne du portail pendant le paiement n'empêche pas l'activation ultérieure : l'événement est rejoué depuis l'outbox.
4. Après `period_end`, le portail repasse en gratuit sans événement supplémentaire.
5. Une promotion manuelle `premium` n'est jamais rétrogradée par l'expiration d'un abonnement.
6. Aucune donnée de paiement n'existe côté portail ; aucun cookie n'est partagé entre les deux origines.
