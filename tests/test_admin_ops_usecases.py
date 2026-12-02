"""Targeted use-case tests for admin ops (#349). No FastAPI/TestClient."""
from __future__ import annotations

import os
import types

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

import pytest

from api.usecases import admin_ops


class FakeRepo:
    def __init__(self):
        self.calls = []

    def integrity_summary(self):
        return {"ok": 1, "mismatch": 0}

    def list_integrity_problems(self, limit=100):
        self.calls.append(("list_integrity_problems", limit))
        return [{"object_id": "o1", "result": "mismatch"}]

    def list_available(self, limit=100):
        return [{"id": "o1", "display_name": "f", "space_id": "s", "application_id": "a",
                 "size_bytes": 1, "updated_at": 1, "bucket": "b", "object_key": "k"}][:limit]

    def stats(self):
        return {"objects": 1}

    def get_space(self, space_id):
        if space_id == "missing":
            return None
        return {"id": space_id, "name": "n", "environment": "prod", "application_id": "app1"}

    def list_spaces(self):
        return [self.get_space("s1")]

    def list_applications(self):
        return [{"id": "app1", "name": "A"}]

    def space_usage(self, space_id):
        return {"objects_by_status": {"available": 2}, "stored_bytes": 10,
                "available_count": 2, "pending_count": 0}

    def get_space_usage_monthly(self, space_id, period):
        return {"egress_bytes": 5, "download_intents": 1, "preview_intents": 0, "share_redemptions": 0}

    def get_space_quotas(self, space_id):
        return None

    def storage_commitment(self):
        return {"stored": 10, "reserved": 0}

    def ping(self):
        self.calls.append(("ping",))

    def portal_stats(self, period, available):
        return {"accounts": 1, "books": [{"id": "o1", "display_name": "Author - Title.mp3",
                                          "listeners": 2, "completed": 1, "favorites": 3,
                                          "views_month": 4}]}

    def list_all_buckets(self):
        return [{"name": "b1"}]

    def object_states_for_keys(self, bucket, keys):
        return {}


class FakeS3:
    def head_object(self, Bucket, Key):
        if Key == "missing":
            raise RuntimeError("no")
        return {"ContentLength": 1}


class Settings(types.SimpleNamespace):
    pass


def base_settings():
    return Settings(
        intent_ttl=60, intent_grace_s=30, reconcile_extra_grace_s=10,
        transfer_history_retention_days=7, scrub_interval_days=30,
        orphan_grace_s=3600, audit_max_scan_lines=1000, audit_retention_days=30,
        audit_error_window_s=3600, audit_error_scan_lines=100,
        multipart_enabled=False, max_object_bytes=1000, multipart_max_object_bytes=5000,
        max_pending_intents=10, intent_ttl_s=60, allow_empty_objects=False,
        storage_capacity_bytes=0, storage_high_watermark_pct=80,
        reconcile_enabled=True, reconcile_interval_s=60,
    )


def test_integrity_report_clamps_and_shapes():
    repo = FakeRepo()
    out = admin_ops.integrity_report(repo, base_settings(), limit=9999)
    assert repo.calls == [("list_integrity_problems", 500)]
    assert out["interval_days"] == 30
    assert out["results"] == {"ok": 1, "mismatch": 0}
    assert out["problems"][0]["object_id"] == "o1"


def test_storage_orphans_unknown_bucket_raises_not_found():
    with pytest.raises(admin_ops.AdminOpsNotFoundError):
        admin_ops.storage_orphans_report(FakeRepo(), FakeS3(), base_settings(), bucket="nope")


def test_search_audit_rejects_inverted_window():
    with pytest.raises(admin_ops.AdminOpsValidationError):
        admin_ops.search_audit(base_settings(), since=10, until=1)


def test_portal_stats_uses_usecase_split_and_available(monkeypatch):
    repo = FakeRepo()
    seen = {}

    original = repo.portal_stats

    def fake_portal_stats(period, available):
        seen["period"] = period
        seen["available"] = available
        return original(period, available)

    repo.portal_stats = fake_portal_stats
    out = admin_ops.portal_stats(repo, period="2026-05")
    assert seen == {"period": "2026-05", "available": "available"}
    assert out["books"][0]["title"] == "Title"
    assert out["books"][0]["author"] == "Author"


def test_admin_usage_unknown_space_raises_not_found():
    with pytest.raises(admin_ops.AdminOpsNotFoundError):
        admin_ops.admin_usage(FakeRepo(), base_settings(), space_id="missing")


def test_admin_health_reports_degraded_components(monkeypatch):
    repo = FakeRepo()

    class Probe:
        def list_buckets(self):
            raise RuntimeError("down")

    out = admin_ops.admin_health(
        repo, Probe(), base_settings(),
        boot_time=0, app_version="1.2.3", audit_path="/tmp/nope-aura-audit",
    )
    assert out["status"] == "degraded"
    assert out["components"]["storage"]["status"] == "down"
    assert out["components"]["api"]["version"] == "1.2.3"
