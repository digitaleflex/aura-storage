"""One-time SSO codes exchanged between the portal and the audiobook service.

A code is bound to one client and one exact redirect URI, expires in 60 s, is
consumed once and is stored only as its SHA-256 digest.

Offline: disposable SQLite catalogue, no S3 endpoint.
"""
import os
import time

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from api import sso  # noqa: E402
from api.db import Repository  # noqa: E402


def test_code_is_single_use_and_short_lived(tmp_path):
    repo = Repository(str(tmp_path / "sso.db"))
    uid = repo.create_user("sso-user", "hash", role="public")
    now = int(time.time())
    code = sso.mint_code(repo, uid, "audiobook", "https://audiobook.test/cb", now=now)
    assert sso.consume_code(
        repo, code, "audiobook", "https://audiobook.test/cb", now=now + 1
    ) == uid
    assert sso.consume_code(
        repo, code, "audiobook", "https://audiobook.test/cb", now=now + 2
    ) is None


def test_expired_or_wrong_client_code_is_refused(tmp_path):
    repo = Repository(str(tmp_path / "sso.db"))
    uid = repo.create_user("sso-user-2", "hash", role="public")
    now = int(time.time())
    code = sso.mint_code(repo, uid, "audiobook", "https://audiobook.test/cb", now=now)
    assert sso.consume_code(
        repo, code, "other", "https://audiobook.test/cb", now=now
    ) is None
    assert sso.consume_code(
        repo, code, "audiobook", "https://audiobook.test/cb", now=now + 61
    ) is None


def test_only_the_code_digest_is_stored(tmp_path):
    repo = Repository(str(tmp_path / "sso.db"))
    uid = repo.create_user("sso-user-3", "hash", role="public")
    now = int(time.time())
    code = sso.mint_code(repo, uid, "audiobook", "https://audiobook.test/cb", now=now)
    stored = [row["code_hash"] for row in repo.conn.execute("SELECT code_hash FROM sso_codes")]
    assert stored == [sso.code_hash(code)]
    assert code not in stored
