"""Use-case level tests for HLS/subtitles/public media (#349)."""
import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")
os.environ.setdefault("AURA_MEDIA_WORKER", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.auth import hash_password  # noqa: E402
from api.usecases.hls import (  # noqa: E402
    HlsNotReadyError,
    HlsNotVideoError,
    ObjectNotFoundError,
    PublicMediaNotFoundError as HlsPublicMediaNotFoundError,
    SubtitleInvalidError,
    SubtitleNotFoundError,
    enqueue_hls,
    get_hls_segment_target,
    get_hls_status,
    resolve_public_hls_playlist,
    resolve_public_hls_segment,
    resolve_public_subtitle,
    rewrite_hls_playlist,
    set_subtitle,
)
from api.usecases.public_media import (  # noqa: E402
    PublicMediaNotFoundError,
    resolve_published_media,
)


@pytest.fixture(autouse=True)
def _reset_limiters():
    main.reset_login_attempts()
    yield
    main.reset_login_attempts()


def _admin():
    name = f"hlsuc-{uuid.uuid4().hex[:8]}"
    main.repo.create_user(name, hash_password("hls-test-password"), role="admin")
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={"username": name, "password": "hls-test-password"})
    assert r.status_code == 200
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _object(c, headers, ctype="video/mp4", name="cours.mp4", size=1000):
    r = c.post("/api/v1/objects/upload-intents", json={
        "display_name": name, "size_bytes": size, "content_type": ctype,
    }, headers=headers)
    oid = r.json()["id"]
    main.repo.mark_available(oid, size, uuid.uuid4().hex)
    return oid


def _scope(c, headers, oid):
    row = dict(main.repo.get_object_unscoped(oid))
    return {"space_id": row["space_id"], "owner_id": row["owner_id"]}


def test_enqueue_hls_usecase_validates_object():
    c, headers = _admin()
    video = _object(c, headers)
    scope = _scope(c, headers, video)
    res = enqueue_hls(main.repo, video, **scope, new_job_id=lambda: "job-1")
    assert res.object_id == video
    assert res.hls_status == "queued"
    assert main.repo.get_media_job(video, "hls")["status"] == "queued"

    pdf = _object(c, headers, ctype="application/pdf", name="x.pdf")
    with pytest.raises(HlsNotVideoError):
        enqueue_hls(main.repo, pdf, **_scope(c, headers, pdf), new_job_id=lambda: "job-2")

    with pytest.raises(ObjectNotFoundError):
        enqueue_hls(main.repo, str(uuid.uuid4()), **scope, new_job_id=lambda: "job-3")


def test_get_hls_status_usecase():
    c, headers = _admin()
    video = _object(c, headers)
    scope = _scope(c, headers, video)
    enqueue_hls(main.repo, video, **scope, new_job_id=lambda: "job-s")
    status = get_hls_status(main.repo, video, **scope)
    assert status.object_id == video
    assert status.status == "queued"
    assert status.attempts == 0


def test_rewrite_hls_playlist_and_auth_text():
    body = b"#EXTM3U\n#EXTINF:6.0,\nseg_00000.ts\n"
    text = rewrite_hls_playlist(
        {"bucket": "bkt", "hls_prefix": "a/b"},
        base="/api/v1/objects/o/hls",
        fetch_playlist=lambda bucket, key: body.decode("utf-8"),
    )
    assert "/api/v1/objects/o/hls/seg_00000.ts" in text
    assert text.startswith("#EXTM3U\n")

    with pytest.raises(HlsNotReadyError):
        rewrite_hls_playlist({"hls_prefix": ""}, base="/x", fetch_playlist=lambda b, k: "")


def test_get_hls_segment_target_validates():
    c, headers = _admin()
    video = _object(c, headers)
    scope = _scope(c, headers, video)
    main.repo.set_object_hls(video, "ready", "aura/test/cours.mp4.hls")
    target = get_hls_segment_target(main.repo, video, **scope, segment="seg_00000.ts")
    assert target["key"] == "aura/test/cours.mp4.hls/seg_00000.ts"

    with pytest.raises(HlsNotReadyError):
        get_hls_segment_target(main.repo, video, **scope, segment="../bad.ts")


def test_set_subtitle_usecase_validation():
    c, headers = _admin()
    video = _object(c, headers)
    vtt = _object(c, headers, ctype="text/vtt", name="fr.vtt", size=10)
    bad = _object(c, headers, ctype="text/plain", name="notes.txt", size=10)
    scope = _scope(c, headers, video)

    with pytest.raises(SubtitleInvalidError):
        set_subtitle(main.repo, video, **scope, subtitle_object_id=bad)
    with pytest.raises(SubtitleNotFoundError):
        set_subtitle(main.repo, video, **scope, subtitle_object_id=str(uuid.uuid4()))

    row = set_subtitle(main.repo, video, **scope, subtitle_object_id=vtt)
    assert row["subtitle_object_id"] == vtt


def test_public_hls_and_subtitle_resolution():
    c, headers = _admin()
    video = _object(c, headers)
    vtt = _object(c, headers, ctype="text/vtt", name="fr.vtt", size=10)
    scope = _scope(c, headers, video)
    main.repo.set_object_hls(video, "ready", "aura/test/cours.mp4.hls")
    set_subtitle(main.repo, video, **scope, subtitle_object_id=vtt)
    slug = f"uc-{uuid.uuid4().hex[:8]}"
    assert c.put(f"/api/v1/objects/{video}/publication",
                 json={"slug": slug, "published": True}, headers=headers).status_code == 200

    text = resolve_public_hls_playlist(
        main.repo, slug, base=f"/hls/{slug}",
        fetch_playlist=lambda b, k: "#EXTM3U\nseg_00000.ts\n",
    )
    assert f"/hls/{slug}/seg_00000.ts" in text

    seg = resolve_public_hls_segment(main.repo, slug, "seg_00000.ts")
    assert seg.hls_prefix == "aura/test/cours.mp4.hls"

    sub = resolve_public_subtitle(main.repo, slug)
    assert sub.object_key == dict(main.repo.get_object_unscoped(vtt))["object_key"]

    with pytest.raises(HlsPublicMediaNotFoundError):
        resolve_public_hls_segment(main.repo, "missing-slug", "seg_00000.ts")


def test_resolve_published_media_usecase():
    c, headers = _admin()
    video = _object(c, headers)
    slug = f"pm-{uuid.uuid4().hex[:8]}"
    assert c.put(f"/api/v1/objects/{video}/publication",
                 json={"slug": slug, "published": True}, headers=headers).status_code == 200
    target = resolve_published_media(main.repo, slug)
    assert target.object_id == video
    assert target.size_bytes == 1000

    with pytest.raises(PublicMediaNotFoundError):
        resolve_published_media(main.repo, "missing")
