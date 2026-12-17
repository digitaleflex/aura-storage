"""Use-case level tests for bookmarks/playlists (#349).

Exercises bookmark and playlist rules directly, without FastAPI routes.
"""
from __future__ import annotations

import os
import time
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
from api.usecases.bookmarks_playlists import (  # noqa: E402
    BookmarkLimitError,
    BookmarkNotFoundError,
    InvalidIdError,
    PlaylistItemNotFoundError,
    PlaylistNotFoundError,
    PlaylistValidationError,
    PublishedBookNotFoundError,
    add_bookmark,
    add_playlist_item,
    create_playlist,
    create_playlist_form,
    delete_bookmark,
    delete_playlist,
    delete_playlist_form,
    list_bookmarks,
    list_playlist_items,
    remove_playlist_item,
    rename_playlist,
)


def _admin_headers():
    c = TestClient(main.app)
    r = c.post(
        "/api/v1/login",
        json={"username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"]},
    )
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _user(prefix: str = "u") -> str:
    name = f"{prefix}-{uuid.uuid4().hex[:10]}"
    main.repo.create_user(name, "x" * 60, role="public")
    row = main.repo.get_user_by_name(name)
    return str(row["id"])


def _published_book(name: str = "Auteur - Titre.mp3") -> str:
    c, headers = _admin_headers()
    r = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": name, "size_bytes": 123, "content_type": "audio/mpeg"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    main.repo.mark_available(
        oid, 123, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    ph = "%s" if "psycopg" in type(main.repo.conn).__module__ else "?"
    main.repo.conn.execute(
        f"UPDATE objects SET published_at = {ph}, public_slug = {ph}, duration_seconds = 600 WHERE id = {ph}",
        (int(time.time()), f"slug-{oid[:8]}", oid),
    )
    main.repo.conn.commit()
    return oid


def test_bookmarks_require_published_book_and_enforce_limit_and_sanitization():
    user_id = _user()
    missing = str(uuid.uuid4())
    with pytest.raises(PublishedBookNotFoundError):
        list_bookmarks(main.repo, user_id=user_id, object_id=missing)

    oid = _published_book()
    now = 1_700_000_000
    saved = add_bookmark(
        main.repo,
        user_id=user_id,
        object_id=oid,
        position_seconds=12.34,
        note="  hello\x00world  ",
        bookmarks_per_book=2,
        now=now,
    )
    assert saved["position_seconds"] == 12.3
    assert saved["note"] == "helloworld"

    add_bookmark(
        main.repo,
        user_id=user_id,
        object_id=oid,
        position_seconds=1,
        note="second",
        bookmarks_per_book=2,
        now=now + 1,
    )
    with pytest.raises(BookmarkLimitError):
        add_bookmark(
            main.repo,
            user_id=user_id,
            object_id=oid,
            position_seconds=2,
            note="third",
            bookmarks_per_book=2,
            now=now + 2,
        )

    listed = list_bookmarks(main.repo, user_id=user_id, object_id=oid)
    assert listed["object_id"] == oid
    assert [b["note"] for b in listed["bookmarks"]] == ["second", "helloworld"]

    with pytest.raises(InvalidIdError):
        delete_bookmark(main.repo, user_id=user_id, bookmark_id="not-a-uuid")
    with pytest.raises(BookmarkNotFoundError):
        delete_bookmark(main.repo, user_id=user_id, bookmark_id=str(uuid.uuid4()))
    assert delete_bookmark(main.repo, user_id=user_id, bookmark_id=saved["id"]) == {"ok": True}


def test_playlists_validate_name_scope_and_items():
    owner = _user('owner')
    other = _user('other')
    oid = _published_book("A - B.mp3")

    with pytest.raises(PlaylistValidationError):
        create_playlist(main.repo, user_id=owner, name="   ", now=1)

    created = create_playlist(main.repo, user_id=owner, name="  Voyage  ", now=1)
    pid = created["playlist"]["id"]
    assert created["playlist"]["name"] == "Voyage"

    with pytest.raises(PlaylistNotFoundError):
        rename_playlist(main.repo, user_id=other, playlist_id=pid, name="X", now=2)

    renamed = rename_playlist(main.repo, user_id=owner, playlist_id=pid, name=" Train ", now=2)
    assert renamed == {"playlist": {"id": pid, "name": "Train"}}

    added = add_playlist_item(main.repo, user_id=owner, playlist_id=pid, object_id=oid, now=3)
    assert added == {"object_id": oid, "added": True}
    added_again = add_playlist_item(main.repo, user_id=owner, playlist_id=pid, object_id=oid, now=4)
    assert added_again == {"object_id": oid, "added": False}

    items = list_playlist_items(main.repo, user_id=owner, playlist_id=pid)
    assert items["playlist_id"] == pid
    assert [i["object_id"] for i in items["items"]] == [oid]

    with pytest.raises(PlaylistItemNotFoundError):
        remove_playlist_item(
            main.repo, user_id=owner, playlist_id=pid, object_id=str(uuid.uuid4()), now=5
        )
    assert remove_playlist_item(
        main.repo, user_id=owner, playlist_id=pid, object_id=oid, now=6
    ) == {"ok": True}

    assert delete_playlist(main.repo, user_id=owner, playlist_id=pid) == {"ok": True}
    with pytest.raises(PlaylistNotFoundError):
        list_playlist_items(main.repo, user_id=owner, playlist_id=pid)


def test_playlist_form_helpers_match_nojs_contract():
    owner = _user('owner')
    create_playlist_form(main.repo, user_id=owner, name="   ", now=1)
    assert main.repo.list_listen_playlists(owner) == []

    create_playlist_form(main.repo, user_id=owner, name="  A relire  ", now=2)
    playlists = main.repo.list_listen_playlists(owner)
    assert len(playlists) == 1
    pid = playlists[0]["id"]

    delete_playlist_form(main.repo, user_id=owner, playlist_id=pid)
    assert main.repo.list_listen_playlists(owner) == []

    with pytest.raises(InvalidIdError):
        delete_playlist_form(main.repo, user_id=owner, playlist_id="bad-id")


# --- m2 except-narrowing regressions (routes_bookmarks_playlists) ---
# Handlers now catch only the domain errors _map_uc_error translates;
# an unexpected RuntimeError from a use-case must propagate unchanged
# (previously _map_uc_error re-raised it, so propagation is preserved).


def _boom(*args, **kwargs):
    raise RuntimeError("unexpected uc failure")


_HANDLER_CASES = [
    "public_bookmarks",
    "public_bookmark_add",
    "public_bookmark_delete",
    "public_bookmark_delete_form",
    "public_playlist_create",
    "public_playlist_rename",
    "public_playlist_delete",
    "public_playlist_items",
    "public_playlist_add_item",
    "public_playlist_remove_item",
    "public_playlist_delete_form",
]

_UC_ATTRS = [
    "list_bookmarks_uc",
    "add_bookmark_uc",
    "delete_bookmark_uc",
    "delete_bookmark_uc",
    "create_playlist_uc",
    "rename_playlist_uc",
    "delete_playlist_uc",
    "list_playlist_items_uc",
    "add_playlist_item_uc",
    "remove_playlist_item_uc",
    "delete_playlist_form_uc",
]


@pytest.mark.parametrize("index", range(len(_HANDLER_CASES)), ids=_HANDLER_CASES)
def test_bookmark_playlist_handlers_propagate_unexpected_errors(monkeypatch, index):
    import asyncio
    from types import SimpleNamespace

    import api.routes_bookmarks_playlists as routes
    from api.schemas.portal import BookmarkIn, PlaylistIn

    # Note: the bookmark delete form handler shares delete_bookmark_uc
    # with the API twin; monkeypatch is function-scoped per case.
    monkeypatch.setattr(routes, _UC_ATTRS[index], _boom)
    monkeypatch.setattr(routes, "_rate_check", lambda request: None)

    principal = {"id": "user-1"}
    request = SimpleNamespace()
    bookmark_in = BookmarkIn(object_id=str(uuid.uuid4()), position_seconds=1.0)
    playlist_in = PlaylistIn(name="Ma liste")
    calls = [
        lambda: routes.public_bookmarks("obj-1", principal),
        lambda: routes.public_bookmark_add(bookmark_in, request, principal),
        lambda: routes.public_bookmark_delete("bm-1", request, principal),
        lambda: routes.public_bookmark_delete_form("bm-1", request, principal),
        lambda: routes.public_playlist_create(playlist_in, request, principal),
        lambda: routes.public_playlist_rename("pl-1", playlist_in, request, principal),
        lambda: routes.public_playlist_delete("pl-1", request, principal),
        lambda: routes.public_playlist_items("pl-1", principal),
        lambda: routes.public_playlist_add_item("pl-1", "obj-1", request, principal),
        lambda: routes.public_playlist_remove_item("pl-1", "obj-1", request, principal),
        lambda: asyncio.run(
            routes.public_playlist_delete_form("pl-1", request, principal)
        ),
    ]
    with pytest.raises(RuntimeError, match="unexpected uc failure"):
        calls[index]()


def test_bookmark_playlist_handlers_still_map_domain_errors(monkeypatch):
    from fastapi import HTTPException

    import api.routes_bookmarks_playlists as routes

    def not_found(*args, **kwargs):
        raise PlaylistNotFoundError()

    monkeypatch.setattr(routes, "list_playlist_items_uc", not_found)
    with pytest.raises(HTTPException) as excinfo:
        routes.public_playlist_items("pl-1", {"id": "user-1"})
    assert excinfo.value.status_code == 404
