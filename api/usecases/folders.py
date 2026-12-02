"""Folder CRUD use-cases (#349).

Routes own HTTP transport, authorization, and audit mapping. These functions keep
folder business rules testable without FastAPI.
"""
from __future__ import annotations

from ..serializers import folder_public as _folder_public

MAX_FOLDER_DEPTH = 32


class FolderNotFoundError(LookupError):
    """The folder does not exist in the caller scope."""


class FolderValidationError(ValueError):
    """The folder request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class FolderConflictError(RuntimeError):
    """The folder mutation conflicts with current state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _folder_depth(repo, fid: str, owner_id: str) -> int:
    depth = 0
    current: str | None = fid
    while current is not None:
        depth += 1
        if depth > MAX_FOLDER_DEPTH:
            return depth
        row = repo.get_folder(current, owner_id=owner_id)
        current = row["parent_id"] if row else None
    return depth


def _folder_subtree_height(repo, fid: str, owner_id: str) -> int:
    height = 1
    frontier = [fid]
    while frontier:
        nxt: list[str] = []
        for node in frontier:
            nxt.extend(
                c["id"] for c in repo.list_folders(owner_id=owner_id, parent_id=node)
            )
        if nxt:
            height += 1
        frontier = nxt
    return height


def list_folders(
    repo,
    *,
    owner_id: str,
    parent_id: str | None = None,
    all: bool = False,
) -> dict:
    """List folders for an owner scope.

    ``parent_id`` is expected to be canonical when provided.
    """
    if all and parent_id is not None:
        raise FolderValidationError("all cannot be combined with parent_id")
    if all:
        rows = repo.list_all_folders(owner_id=owner_id)
        return {
            "items": [
                _folder_public(
                    r,
                    size_bytes=repo.get_folder_size(folder_id=r["id"], owner_id=owner_id),
                )
                for r in rows
            ]
        }
    if parent_id is not None:
        if repo.get_folder(parent_id, owner_id=owner_id) is None:
            raise FolderNotFoundError("folder not found")
    rows = repo.list_folders(owner_id=owner_id, parent_id=parent_id)
    return {
        "items": [
            _folder_public(
                r,
                size_bytes=repo.get_folder_size(folder_id=r["id"], owner_id=owner_id),
            )
            for r in rows
        ]
    }


def get_folder(repo, folder_id: str, *, owner_id: str) -> dict:
    """Return one folder public projection with computed size."""
    row = repo.get_folder(folder_id, owner_id=owner_id)
    if row is None:
        raise FolderNotFoundError("folder not found")
    return _folder_public(
        row, size_bytes=repo.get_folder_size(folder_id=folder_id, owner_id=owner_id)
    )


def create_folder(
    repo,
    *,
    owner_id: str,
    name: str,
    parent_id: str | None = None,
) -> dict:
    """Create a folder, enforcing depth and name uniqueness."""
    if parent_id is not None:
        if repo.get_folder(parent_id, owner_id=owner_id) is None:
            raise FolderNotFoundError("parent folder not found")
        if _folder_depth(repo, parent_id, owner_id) >= MAX_FOLDER_DEPTH:
            raise FolderConflictError("folder depth limit reached")
    if repo.folder_name_exists(owner_id=owner_id, parent_id=parent_id, name=name):
        raise FolderConflictError("folder name already exists")
    fid = repo.create_folder(owner_id, name, parent_id)
    return {
        "id": fid,
        "folder": _folder_public(repo.get_folder(fid, owner_id=owner_id)),
    }


def update_folder(
    repo,
    folder_id: str,
    *,
    owner_id: str,
    fields: set[str],
    name: str | None = None,
    parent_id: str | None = None,
) -> dict:
    """Patch a folder name and/or parent, preserving move invariants."""
    row = repo.get_folder(folder_id, owner_id=owner_id)
    if row is None:
        raise FolderNotFoundError("folder not found")
    row = _as_dict(row)
    if not fields:
        raise FolderValidationError("no fields to update")
    if "name" in fields and name is None:
        raise FolderValidationError("name cannot be null")
    new_name = name if "name" in fields else row["name"]
    new_parent = parent_id if "parent_id" in fields else row["parent_id"]

    if "parent_id" in fields and new_parent is not None:
        if new_parent == folder_id:
            raise FolderConflictError("folder cannot be its own parent")
        current: str | None = new_parent
        depth = 0
        while current is not None:
            if current == folder_id:
                raise FolderConflictError(
                    "cannot move a folder into its own subtree"
                )
            depth += 1
            if depth > MAX_FOLDER_DEPTH:
                raise FolderConflictError("folder depth limit reached")
            parent_row = repo.get_folder(current, owner_id=owner_id)
            if parent_row is None:
                raise FolderNotFoundError("parent folder not found")
            current = parent_row["parent_id"]
        if depth + _folder_subtree_height(repo, folder_id, owner_id) > MAX_FOLDER_DEPTH:
            raise FolderConflictError("folder depth limit reached")

    if (new_name != row["name"] or new_parent != row["parent_id"]) and (
        repo.folder_name_exists(
            owner_id=owner_id, parent_id=new_parent, name=new_name, exclude_id=folder_id
        )
    ):
        raise FolderConflictError("folder name already exists")

    if "name" in fields and new_name != row["name"]:
        repo.rename_folder(folder_id, owner_id=owner_id, name=new_name)
    if "parent_id" in fields and new_parent != row["parent_id"]:
        repo.set_folder_parent(folder_id, owner_id=owner_id, parent_id=new_parent)
    return _folder_public(repo.get_folder(folder_id, owner_id=owner_id))


def delete_folder(repo, folder_id: str, *, owner_id: str) -> dict:
    """Delete an empty folder after detaching hidden leftover objects."""
    if repo.get_folder(folder_id, owner_id=owner_id) is None:
        raise FolderNotFoundError("folder not found")
    if repo.folder_child_count(folder_id, owner_id=owner_id) > 0:
        raise FolderConflictError("folder is not empty")
    if repo.folder_object_count(folder_id, owner_id=owner_id) > 0:
        raise FolderConflictError("folder is not empty")
    # Hidden leftovers are detached before the row disappears so the FK does
    # not refuse the delete; they survive until an explicit trash purge.
    repo.release_folder_objects(folder_id, owner_id=owner_id)
    repo.delete_folder(folder_id, owner_id=owner_id)
    return {"id": folder_id, "status": "deleted"}
