"""Use-case level tests for object catalogue reads (#349).

Exercises list/get use-cases directly, without FastAPI route handlers.
"""
import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import authz  # noqa: E402
from api.usecases.objects import (  # noqa: E402
    ObjectNotFoundError,
    ObjectValidationError,
    get_object,
    list_objects,
    object_scope,
)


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
    headers = {"X-CSRF-Token": r.json()["csrf_token"]}
    me = c.get("/api/v1/me")
    assert me.status_code == 200, me.text
    body = me.json()
    principal = {
        "id": body["id"],
        "kind": "user",
        "space_id": body["space_id"],
        "role": body["role"],
    }
    return c, headers, principal


def _upload(c, headers, name, *, content_type="application/octet-stream", folder_id=None):
    body = {"display_name": name, "size_bytes": 1, "content_type": content_type}
    if folder_id is not None:
        body["folder_id"] = folder_id
    r = c.post("/api/v1/objects/upload-intents", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _folder(c, headers, name):
    r = c.post("/api/v1/folders", json={"name": name}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_object_scope_admin_is_space_wide():
    principal = {"id": "u1", "kind": "user", "space_id": "s1", "role": "admin"}
    assert object_scope(principal) == {"space_id": "s1", "owner_id": None}


def test_object_scope_plain_user_is_owner_scoped():
    principal = {"id": "u1", "kind": "user", "space_id": "s1", "role": "user"}
    assert object_scope(principal) == {"space_id": "s1", "owner_id": "u1"}


def test_list_objects_returns_public_shape_and_filters():
    c, headers, principal = _admin()
    tag = uuid.uuid4().hex[:8]
    oid = _upload(c, headers, f"uc-list-{tag}.txt", content_type="text/plain")
    other = _upload(c, headers, f"uc-other-{tag}.png", content_type="image/png")

    out = list_objects(main.repo, principal=principal, q=f"uc-list-{tag}", content_type="text/plain")
    ids = {item["id"] for item in out["items"]}
    assert oid in ids
    assert other not in ids
    item = next(i for i in out["items"] if i["id"] == oid)
    assert item["display_name"] == f"uc-list-{tag}.txt"
    assert "object_key" not in item and "bucket" not in item
    assert item["tags"] == []


def test_list_objects_folder_root_and_validation():
    c, headers, principal = _admin()
    tag = uuid.uuid4().hex[:8]
    fid = _folder(c, headers, f"f-{tag}")
    filed = _upload(c, headers, f"filed-{tag}.txt", folder_id=fid)
    root = _upload(c, headers, f"root-{tag}.txt")

    in_folder = list_objects(main.repo, principal=principal, folder_id=fid)
    assert {i["id"] for i in in_folder["items"]} >= {filed}
    assert root not in {i["id"] for i in in_folder["items"]}

    at_root = list_objects(main.repo, principal=principal, folder_id="root")
    root_ids = {i["id"] for i in at_root["items"]}
    assert root in root_ids and filed not in root_ids

    with pytest.raises(ObjectValidationError) as exc:
        list_objects(main.repo, principal=principal, folder_id="not-a-uuid")
    assert exc.value.detail == "invalid folder id"


def test_get_object_returns_public_shape_and_404():
    c, headers, principal = _admin()
    tag = uuid.uuid4().hex[:8]
    oid = _upload(c, headers, f"uc-get-{tag}.txt")

    got = get_object(main.repo, oid=oid, principal=principal)
    assert got["id"] == oid
    assert got["display_name"] == f"uc-get-{tag}.txt"
    assert "object_key" not in got

    with pytest.raises(ObjectNotFoundError):
        get_object(main.repo, oid=str(uuid.uuid4()), principal=principal)


def test_get_object_rejects_invalid_id():
    _c, _headers, principal = _admin()
    with pytest.raises(ObjectValidationError) as exc:
        get_object(main.repo, oid="not-a-uuid", principal=principal)
    assert exc.value.detail == "invalid object id"
