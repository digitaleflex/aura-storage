"""C5: keyset (cursor) pagination of the objects catalogue (offline, SQLite).

Cursor mode is opt-in: absent ``cursor`` keeps the historical offset mode and
response shape. Seeding follows ``tests/test_objects_search_filter.py``
(upload intents plus catalogue-only ``mark_available`` / created_at updates),
scoped to a unique name tag so tests sharing the in-memory catalogue stay
independent.
"""
import base64
import json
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

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from tests import catalogue_sql  # noqa: E402
from api import authz  # noqa: E402
from api.pagination_cursor import decode_cursor, encode_cursor  # noqa: E402

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _reset_limiters():
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    yield
    main.reset_login_attempts()
    authz.reset_m2m_attempts()


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _upload(c, headers, name):
    r = c.post("/api/v1/objects/upload-intents", json={
        "display_name": name, "size_bytes": 1,
    }, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


# Seeded rows are dated in the distant past: the suite shares one in-memory
# catalogue, and fresh rows would push other modules' rows out of their
# default first page (newest first, limit 50).
_OLD_BASE = 946684800  # 2000-01-01


def _seed_25(c, headers):
    """25 objects with tied created_at, tied sizes and case-tied names."""
    tag = uuid.uuid4().hex[:12]
    base = _OLD_BASE
    variants = ["Item", "ITEM", "item", "ItEm", "iTEM"]
    seed = []
    for i in range(25):
        group, slot = divmod(i, 5)
        oid = _upload(c, headers, f"{variants[slot]}{group}-{tag}.txt")
        main.repo.mark_available(oid, (slot + 1) * 100, uuid.uuid4().hex)
        catalogue_sql.execute(
            "UPDATE objects SET created_at = ? WHERE id = ?",
            (base + group * 100, oid),
        )
        seed.append(oid)
    return tag, seed


def _ids(payload):
    return [item["id"] for item in payload["items"]]


def _cursor_pages(c, headers, params, size):
    pages = []
    cursor = ""
    for _guard in range(100):
        r = c.get("/api/v1/objects", params={
            **params, "limit": size, "cursor": cursor,
        }, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        pages.append(body)
        cursor = body["next_cursor"]
        if cursor is None:
            return pages
    raise AssertionError("cursor pagination did not terminate")


# ---------------------------------------------------------------------------
# Equivalence with offset mode, on every sort x order
# ---------------------------------------------------------------------------
def test_cursor_pages_match_offset_order_for_every_sort():
    c, headers = _admin()
    tag, seed = _seed_25(c, headers)

    for sort in ("created_at", "display_name", "size_bytes"):
        for order in ("asc", "desc"):
            params = {"q": tag, "sort": sort, "order": order}
            full = c.get(
                "/api/v1/objects", params={**params, "limit": 100}, headers=headers
            )
            assert full.status_code == 200, full.text
            offset_ids = _ids(full.json())
            assert len(offset_ids) == 25
            assert set(offset_ids) == set(seed)

            pages = _cursor_pages(c, headers, params, size=7)
            cursor_ids = [oid for page in pages for oid in _ids(page)]
            assert cursor_ids == offset_ids, (sort, order)
            assert len(set(cursor_ids)) == 25
            assert len(pages) == 4  # ceil(25 / 7)
            assert pages[-1]["next_cursor"] is None
            assert pages[-1]["has_more"] is False
            assert all(page["has_more"] for page in pages[:-1])


def test_cursor_pagination_is_stable_when_a_newer_row_is_inserted():
    c, headers = _admin()
    tag = uuid.uuid4().hex[:12]
    base = _OLD_BASE
    seeded = []
    for i in range(8):
        oid = _upload(c, headers, f"stab-{tag}-{i}.txt")
        main.repo.mark_available(oid, 1, uuid.uuid4().hex)
        catalogue_sql.execute(
            "UPDATE objects SET created_at = ? WHERE id = ?", (base + i * 10, oid)
        )
        seeded.append(oid)
    params = {"q": tag, "sort": "created_at", "order": "desc"}

    page1 = c.get(
        "/api/v1/objects", params={**params, "limit": 5, "cursor": ""}, headers=headers
    ).json()
    assert page1["has_more"] is True and page1["next_cursor"]
    expected_first = [seeded[i] for i in (7, 6, 5, 4, 3)]
    expected_rest = [seeded[i] for i in (2, 1, 0)]
    assert _ids(page1) == expected_first

    newer = _upload(c, headers, f"stab-{tag}-newer.txt")
    main.repo.mark_available(newer, 1, uuid.uuid4().hex)
    catalogue_sql.execute(
        "UPDATE objects SET created_at = ? WHERE id = ?", (base + 10_000, newer)
    )

    page2 = c.get(
        "/api/v1/objects",
        params={**params, "limit": 5, "cursor": page1["next_cursor"]},
        headers=headers,
    ).json()
    # The inserted row sorts before the cursor: page 2 is exactly the rows
    # that followed page 1 before the insert, with no repeat from page 1.
    assert _ids(page2) == expected_rest
    assert set(_ids(page2)).isdisjoint(expected_first)
    assert newer not in _ids(page2)
    assert page2["next_cursor"] is None and page2["has_more"] is False

    # Offset mode, by contrast, repeats the last row of page 1 here - that
    # repeat is precisely what the cursor mode above avoids.
    offset_page2 = c.get(
        "/api/v1/objects", params={**params, "limit": 5, "offset": 5}, headers=headers
    ).json()
    assert seeded[3] in _ids(offset_page2)


# ---------------------------------------------------------------------------
# HTTP validation and response shape
# ---------------------------------------------------------------------------
def test_empty_cursor_returns_first_page_with_next_cursor():
    c, headers = _admin()
    tag, _seed = _seed_25(c, headers)
    r = c.get(
        "/api/v1/objects", params={"q": tag, "limit": 2, "cursor": ""}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 2
    assert body["has_more"] is True
    assert isinstance(body["next_cursor"], str) and body["next_cursor"]


def test_offset_mode_response_has_no_cursor_fields():
    c, headers = _admin()
    tag, _seed = _seed_25(c, headers)
    r = c.get("/api/v1/objects", params={"q": tag, "limit": 2}, headers=headers)
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"items"}


@pytest.mark.parametrize("raw", [
    "@@@not-a-cursor@@@",
    base64.urlsafe_b64encode(b"[]").decode("ascii"),
    base64.urlsafe_b64encode(b'{"v":"oops","id":"x","s":"created_at","o":"desc"}').decode("ascii"),
])
def test_malformed_cursors_are_refused(raw):
    c, headers = _admin()
    r = c.get("/api/v1/objects", params={"cursor": raw}, headers=headers)
    assert r.status_code == 422, r.text


def test_cursor_with_unhashable_sort_is_refused_not_500():
    # Regression: "s":[] used to raise TypeError (unhashable) in decode_cursor,
    # surfacing as a 500 instead of the 422 every other bad cursor gets.
    c, headers = _admin()
    raw = base64.urlsafe_b64encode(
        b'{"v":3,"id":"x","s":[],"o":"asc"}'
    ).decode("ascii")
    r = c.get("/api/v1/objects", params={"cursor": raw}, headers=headers)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "invalid cursor"


def test_cursor_minted_for_another_sort_is_refused():
    c, headers = _admin()
    tag, _seed = _seed_25(c, headers)
    first = c.get(
        "/api/v1/objects",
        params={"q": tag, "limit": 2, "cursor": "", "sort": "created_at"},
        headers=headers,
    ).json()
    r = c.get(
        "/api/v1/objects",
        params={"q": tag, "limit": 2, "cursor": first["next_cursor"], "sort": "size_bytes"},
        headers=headers,
    )
    assert r.status_code == 422, r.text


def test_cursor_limit_is_clamped_to_100():
    c, headers = _admin()
    tag = uuid.uuid4().hex[:12]
    for i in range(105):
        oid = _upload(c, headers, f"clamp-{tag}-{i:03d}.txt")
        # Available and old, not pending: the pending-upload cap must not
        # throttle seeding, and fresh rows would crowd other modules.
        main.repo.mark_available(oid, 1, uuid.uuid4().hex)
        catalogue_sql.execute(
            "UPDATE objects SET created_at = ? WHERE id = ?", (_OLD_BASE + i, oid)
        )
    r = c.get(
        "/api/v1/objects", params={"q": tag, "limit": 500, "cursor": ""}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["items"]) == 100
    assert body["has_more"] is True and body["next_cursor"]


# ---------------------------------------------------------------------------
# Cursor codec validation (unit level)
# ---------------------------------------------------------------------------
def test_cursor_codec_roundtrip():
    oid = str(uuid.uuid4())
    assert decode_cursor(encode_cursor(42, oid, "created_at", "desc")) == (
        42, oid, "created_at", "desc"
    )
    assert decode_cursor(encode_cursor("zebra", oid, "display_name", "asc")) == (
        "zebra", oid, "display_name", "asc"
    )


@pytest.mark.parametrize("payload", [
    {"v": None, "id": "x", "s": "created_at", "o": "desc"},
    {"v": 1.5, "id": "x", "s": "created_at", "o": "desc"},
    {"v": True, "id": "x", "s": "size_bytes", "o": "asc"},
    {"v": "text", "id": "x", "s": "size_bytes", "o": "asc"},
    {"v": 3, "id": "x", "s": "display_name", "o": "asc"},
    {"v": 3, "id": "", "s": "created_at", "o": "asc"},
    {"v": 3, "id": "x", "s": "bucket", "o": "asc"},
    {"v": 3, "id": "x", "s": "created_at", "o": "sideways"},
    {"v": 3, "id": "x", "s": "created_at"},
    {"v": 3, "id": "x", "s": "created_at", "o": "asc", "extra": 1},
    {"v": 3, "id": "x", "s": [], "o": "asc"},
    {"v": 3, "id": "x", "s": "created_at", "o": {}},
    {"v": [3], "id": "x", "s": "created_at", "o": "asc"},
])
def test_cursor_codec_rejects_wrongly_typed_payloads(payload):
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode("ascii")
    with pytest.raises(ValueError):
        decode_cursor(raw)
