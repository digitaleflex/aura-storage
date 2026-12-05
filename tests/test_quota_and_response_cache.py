"""Unit tests for extracted quota and response cache modules (#349)."""
import os
import sys
import threading

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret456789012345678901234567890")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")

import pytest
from fastapi import HTTPException


def test_charge_quota_disabled_is_noop(monkeypatch):
    from api import quota
    from api.config import settings

    monkeypatch.setattr(settings, "quota_bytes_per_day", 0)
    monkeypatch.setattr(settings, "quota_files_per_day", 0)
    quota._QUOTA.clear()
    quota._charge_quota("s1", 10**12)  # should not raise
    assert quota._QUOTA == {}


def test_charge_quota_enforces_files_and_resets_day(monkeypatch):
    from api import quota
    from api.config import settings

    monkeypatch.setattr(settings, "quota_bytes_per_day", 0)
    monkeypatch.setattr(settings, "quota_files_per_day", 2)
    quota._QUOTA.clear()
    quota._charge_quota("s1", 1)
    quota._charge_quota("s1", 1)
    with pytest.raises(HTTPException) as exc:
        quota._charge_quota("s1", 1)
    assert exc.value.status_code == 429

    # Day rollover resets counters.
    quota._QUOTA["s1"]["day"] -= 1
    quota._charge_quota("s1", 1)
    assert quota._QUOTA["s1"]["files"] == 1


def test_charge_quota_atomic(monkeypatch):
    from api import quota
    from api.config import settings

    monkeypatch.setattr(settings, "quota_bytes_per_day", 0)
    monkeypatch.setattr(settings, "quota_files_per_day", 5)
    quota._QUOTA.clear()
    ok, refused = [], []

    def charge():
        try:
            quota._charge_quota("sx", 1)
            ok.append(1)
        except HTTPException:
            refused.append(1)

    threads = [threading.Thread(target=charge) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ok) == 5
    assert len(refused) == 35


def test_response_cache_key_scopes_by_principal():
    from api.response_cache import _cache_key

    assert _cache_key("commit", "o", "k", "alice") != _cache_key("commit", "o", "k", "bob")
    assert _cache_key("commit", "o", None, "alice") is None


def test_response_cache_set_get_and_bounded(monkeypatch):
    import api.response_cache as rc

    # Honor compat path: if api.main is loaded, it is the canonical state owner.
    state_owner = sys.modules.get("api.main", rc)
    monkeypatch.setattr(state_owner, "_RESP_CACHE_MAX", 3)
    rc._RESP_CACHE.clear()
    for i in range(10):
        rc._cache_set(f"k{i}", 200, {"i": i})
    assert len(rc._RESP_CACHE) <= 3
    assert rc._cache_get("k9") == (200, {"i": 9})
