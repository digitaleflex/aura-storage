"""Use-case level tests for folder CRUD (#349).

These tests exercise folder use-cases directly (no HTTP route handlers),
proving CRUD rules are testable outside FastAPI.
"""
from __future__ import annotations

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
from api.usecases.folders import (  # noqa: E402
    MAX_FOLDER_DEPTH,
    FolderConflictError,
    FolderNotFoundError,
    FolderValidationError,
    create_folder,
    delete_folder,
    get_folder,
    list_folders,
    update_folder,
)


def _owner():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    me = c.get("/api/v1/me", headers={"X-CSRF-Token": r.json()["csrf_token"]}).json()
    return me["id"]


def test_create_get_list_and_delete_folder():
    owner_id = _owner()
    name = f"root-{uuid.uuid4().hex[:8]}"

    created = create_folder(main.repo, owner_id=owner_id, name=name, parent_id=None)
    fid = created["id"]
    assert created["folder"]["id"] == fid
    assert created["folder"]["name"] == name
    assert created["folder"]["parent_id"] is None

    got = get_folder(main.repo, fid, owner_id=owner_id)
    assert got["id"] == fid
    assert got["size_bytes"] == 0

    listed = list_folders(main.repo, owner_id=owner_id, parent_id=None, all=False)
    assert any(item["id"] == fid for item in listed["items"])

    all_listed = list_folders(main.repo, owner_id=owner_id, parent_id=None, all=True)
    assert any(item["id"] == fid for item in all_listed["items"])

    out = delete_folder(main.repo, fid, owner_id=owner_id)
    assert out == {"id": fid, "status": "deleted"}
    with pytest.raises(FolderNotFoundError):
        get_folder(main.repo, fid, owner_id=owner_id)


def test_list_folders_validates_combination_and_parent():
    owner_id = _owner()
    with pytest.raises(FolderValidationError, match="all cannot be combined with parent_id"):
        list_folders(main.repo, owner_id=owner_id, parent_id=str(uuid.uuid4()), all=True)
    with pytest.raises(FolderNotFoundError):
        list_folders(main.repo, owner_id=owner_id, parent_id=str(uuid.uuid4()), all=False)


def test_create_folder_conflicts_and_parent_rules():
    owner_id = _owner()
    name = f"dup-{uuid.uuid4().hex[:8]}"
    root = create_folder(main.repo, owner_id=owner_id, name=name, parent_id=None)["id"]

    with pytest.raises(FolderConflictError, match="folder name already exists"):
        create_folder(main.repo, owner_id=owner_id, name=name, parent_id=None)

    with pytest.raises(FolderNotFoundError, match="parent folder not found"):
        create_folder(main.repo, owner_id=owner_id, name="x", parent_id=str(uuid.uuid4()))

    # Build a max-depth chain, then reject one more level.
    current = root
    for i in range(MAX_FOLDER_DEPTH - 1):
        current = create_folder(
            main.repo, owner_id=owner_id, name=f"d{i}-{uuid.uuid4().hex[:4]}", parent_id=current
        )["id"]
    with pytest.raises(FolderConflictError, match="folder depth limit reached"):
        create_folder(main.repo, owner_id=owner_id, name="too-deep", parent_id=current)


def test_update_folder_rename_move_cycle_and_conflicts():
    owner_id = _owner()
    a = create_folder(main.repo, owner_id=owner_id, name=f"a-{uuid.uuid4().hex[:6]}")["id"]
    b = create_folder(main.repo, owner_id=owner_id, name=f"b-{uuid.uuid4().hex[:6]}")["id"]
    child = create_folder(
        main.repo, owner_id=owner_id, name=f"c-{uuid.uuid4().hex[:6]}", parent_id=a
    )["id"]

    renamed = update_folder(
        main.repo, child, owner_id=owner_id, fields={"name"}, name="renamed", parent_id=None
    )
    assert renamed["name"] == "renamed"

    with pytest.raises(FolderValidationError, match="no fields to update"):
        update_folder(main.repo, child, owner_id=owner_id, fields=set(), name=None, parent_id=None)
    with pytest.raises(FolderValidationError, match="name cannot be null"):
        update_folder(main.repo, child, owner_id=owner_id, fields={"name"}, name=None, parent_id=None)
    with pytest.raises(FolderConflictError, match="own parent"):
        update_folder(main.repo, child, owner_id=owner_id, fields={"parent_id"}, name=None, parent_id=child)
    with pytest.raises(FolderConflictError, match="own subtree"):
        update_folder(main.repo, a, owner_id=owner_id, fields={"parent_id"}, name=None, parent_id=child)

    moved = update_folder(
        main.repo, child, owner_id=owner_id, fields={"parent_id"}, name=None, parent_id=b
    )
    assert moved["parent_id"] == b

    with pytest.raises(FolderConflictError, match="folder name already exists"):
        other = create_folder(main.repo, owner_id=owner_id, name="renamed", parent_id=b)["id"]
        assert other
        update_folder(main.repo, child, owner_id=owner_id, fields={"name"}, name="renamed", parent_id=None)


def test_delete_folder_rejects_non_empty_and_missing():
    owner_id = _owner()
    parent = create_folder(main.repo, owner_id=owner_id, name=f"p-{uuid.uuid4().hex[:6]}")["id"]
    create_folder(main.repo, owner_id=owner_id, name=f"c-{uuid.uuid4().hex[:6]}", parent_id=parent)

    with pytest.raises(FolderConflictError, match="folder is not empty"):
        delete_folder(main.repo, parent, owner_id=owner_id)
    with pytest.raises(FolderNotFoundError):
        delete_folder(main.repo, str(uuid.uuid4()), owner_id=owner_id)
