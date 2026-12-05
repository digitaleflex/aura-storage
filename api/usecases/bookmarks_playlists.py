"""Bookmark and playlist use-cases (#349).

Routes own HTTP transport, auth, rate checks, and response mapping. These
functions keep bookmark/playlist rules testable without FastAPI.
"""
from __future__ import annotations

import time

from .. import ids
from ..transfer import AVAILABLE


class PublishedBookNotFoundError(LookupError):
    """The object is missing, unpublished, or unavailable."""

    def __init__(self, detail: str = "object not found"):
        super().__init__(detail)
        self.detail = detail


class BookmarkNotFoundError(LookupError):
    """The bookmark does not exist for the caller."""

    def __init__(self, detail: str = "bookmark not found"):
        super().__init__(detail)
        self.detail = detail


class BookmarkLimitError(RuntimeError):
    """The caller reached the bookmark limit for the book."""

    def __init__(self, detail: str = "too many bookmarks on this book"):
        super().__init__(detail)
        self.detail = detail


class InvalidIdError(ValueError):
    """A path/body identifier is not a canonical UUID4."""

    def __init__(self, field: str):
        detail = f"invalid {field}"
        super().__init__(detail)
        self.field = field
        self.detail = detail


class PlaylistNotFoundError(LookupError):
    """The playlist does not exist for the caller."""

    def __init__(self, detail: str = "playlist not found"):
        super().__init__(detail)
        self.detail = detail


class PlaylistValidationError(ValueError):
    """The playlist request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class PlaylistItemNotFoundError(LookupError):
    """The playlist item does not exist in the playlist."""

    def __init__(self, detail: str = "item not found in playlist"):
        super().__init__(detail)
        self.detail = detail


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise InvalidIdError(field)
    return canonical


def published_book_id(repo, object_id: str) -> str:
    oid = canonical_id(object_id, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise PublishedBookNotFoundError()
    return oid


def list_bookmarks(repo, *, user_id: str, object_id: str) -> dict:
    oid = published_book_id(repo, object_id)
    return {"object_id": oid, "bookmarks": repo.list_bookmarks(user_id, oid)}


def add_bookmark(
    repo,
    *,
    user_id: str,
    object_id: str,
    position_seconds: float,
    note: str,
    bookmarks_per_book: int,
    now: int | None = None,
) -> dict:
    oid = published_book_id(repo, object_id)
    clean_note = "".join(ch for ch in note if ch.isprintable()).strip()
    saved = repo.add_bookmark(
        user_id,
        oid,
        round(position_seconds, 1),
        clean_note,
        int(time.time()) if now is None else int(now),
        bookmarks_per_book,
    )
    if saved is None:
        raise BookmarkLimitError()
    return saved


def delete_bookmark(repo, *, user_id: str, bookmark_id: str) -> dict:
    bid = canonical_id(bookmark_id, "bookmark id")
    if not repo.delete_bookmark(user_id, bid):
        raise BookmarkNotFoundError()
    return {"ok": True}


def list_playlists(repo, *, user_id: str) -> dict:
    return {"playlists": repo.list_listen_playlists(user_id)}


def _normalize_playlist_name(name: str) -> str:
    normalized = " ".join(name.split())
    if not normalized:
        raise PlaylistValidationError("name must not be empty")
    return normalized


def create_playlist(repo, *, user_id: str, name: str, now: int | None = None) -> dict:
    normalized = _normalize_playlist_name(name)
    return {
        "playlist": repo.create_listen_playlist(
            user_id, normalized, int(time.time()) if now is None else int(now)
        )
    }


def _own_playlist(repo, *, user_id: str, playlist_id: str) -> dict:
    pid = canonical_id(playlist_id, "playlist id")
    playlist = repo.get_listen_playlist(user_id, pid)
    if playlist is None:
        raise PlaylistNotFoundError()
    return _as_dict(playlist)


def rename_playlist(
    repo,
    *,
    user_id: str,
    playlist_id: str,
    name: str,
    now: int | None = None,
) -> dict:
    current = _own_playlist(repo, user_id=user_id, playlist_id=playlist_id)
    normalized = _normalize_playlist_name(name)
    if not repo.rename_listen_playlist(
        user_id, current["id"], normalized, int(time.time()) if now is None else int(now)
    ):
        raise PlaylistNotFoundError()
    return {"playlist": {"id": current["id"], "name": normalized}}


def delete_playlist(repo, *, user_id: str, playlist_id: str) -> dict:
    current = _own_playlist(repo, user_id=user_id, playlist_id=playlist_id)
    if not repo.delete_listen_playlist(user_id, current["id"]):
        raise PlaylistNotFoundError()
    return {"ok": True}


def list_playlist_items(repo, *, user_id: str, playlist_id: str) -> dict:
    current = _own_playlist(repo, user_id=user_id, playlist_id=playlist_id)
    return {
        "playlist_id": current["id"],
        "items": repo.list_listen_playlist_items(current["id"]),
    }


def add_playlist_item(
    repo,
    *,
    user_id: str,
    playlist_id: str,
    object_id: str,
    now: int | None = None,
) -> dict:
    current = _own_playlist(repo, user_id=user_id, playlist_id=playlist_id)
    oid = published_book_id(repo, object_id)
    items = repo.list_listen_playlist_items(current["id"])
    position = max((int(i["position"]) for i in items), default=-1) + 1
    added = repo.add_listen_playlist_item(
        current["id"], oid, position, int(time.time()) if now is None else int(now)
    )
    return {"object_id": oid, "added": added}


def remove_playlist_item(
    repo,
    *,
    user_id: str,
    playlist_id: str,
    object_id: str,
    now: int | None = None,
) -> dict:
    current = _own_playlist(repo, user_id=user_id, playlist_id=playlist_id)
    oid = canonical_id(object_id, "object id")
    if not repo.remove_listen_playlist_item(
        current["id"], oid, int(time.time()) if now is None else int(now)
    ):
        raise PlaylistItemNotFoundError()
    return {"ok": True}


def create_playlist_form(repo, *, user_id: str, name: str, now: int | None = None) -> None:
    normalized = " ".join(str(name or "").split())[:80]
    if normalized:
        repo.create_listen_playlist(
            user_id, normalized, int(time.time()) if now is None else int(now)
        )


def delete_playlist_form(repo, *, user_id: str, playlist_id: str) -> None:
    pid = canonical_id(playlist_id, "playlist id")
    playlist = repo.get_listen_playlist(user_id, pid)
    if playlist is not None:
        repo.delete_listen_playlist(user_id, playlist["id"])
