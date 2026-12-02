"""Domain serialization/public projections (#341).

Pure functions mapping internal rows to API-safe dicts. No FastAPI, no repo,
no IO. Keep signatures and output shapes stable; callers rely on them.
"""
from __future__ import annotations

from .normalizers import as_dict


def folder_public(row, size_bytes: int | None = None) -> dict:
    row = as_dict(row)
    return {
        "id": row["id"],
        "name": row["name"],
        "parent_id": row["parent_id"],
        "created_at": row["created_at"],
        "size_bytes": size_bytes,
    }


def application_public(row) -> dict:
    row = as_dict(row)
    return {
        "id": row["id"],
        "name": row["name"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def space_public(row) -> dict:
    row = as_dict(row)
    return {
        "id": row["id"],
        "application_id": row["application_id"],
        "name": row["name"],
        "environment": row["environment"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def bucket_public(row) -> dict:
    row = as_dict(row)
    # A bucket row carries no S3 credential: the access key/secret live only in
    # the deployment environment and are never part of the catalogue (#M04).
    return {
        "id": row["id"],
        "space_id": row["space_id"],
        "name": row["name"],
        "is_default": bool(row["is_default"]),
        "created_at": row["created_at"],
    }


def object_public(row, tags: list | None = None) -> dict:
    row = as_dict(row)
    # Only catalogue metadata that is safe to surface. ``bucket`` and
    # ``object_key`` are internal storage coordinates and are never returned.
    return {
        "id": row["id"],
        "display_name": row["display_name"],
        "content_type": row["content_type"],
        "size_bytes": row["size_bytes"],
        "expected_size_bytes": row.get("expected_size_bytes"),
        "checksum_sha256": row["checksum_sha256"],
        "checksum_algorithm": "sha256",
        "status": row["status"],
        "folder_id": row["folder_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        # Publication and generated preview metadata. The storage key of the
        # thumbnail is never exposed, only whether one exists.
        "public_slug": row.get("public_slug"),
        "published_at": row.get("published_at"),
        "thumbnail": bool(row.get("thumbnail_key")),
        "duration_seconds": row.get("duration_seconds"),
        "hls_status": row.get("hls_status"),
        "subtitle": bool(row.get("subtitle_object_id")),
        "tags": list(tags or []),
    }


def transfer_public(row) -> dict:
    """Safe projection of a terminal transfer journal row (#246).

    Deliberately no bucket, object key, storage path, presigned URL or token:
    the journal never stores them, and this projection cannot invent them.
    """
    row = as_dict(row)
    return {
        "id": row["id"],
        "transfer_session_id": row.get("transfer_session_id"),
        "object_id": row.get("object_id"),
        "space_id": row.get("space_id"),
        "owner_id": row.get("owner_id"),
        "actor_id": row.get("actor_id"),
        "actor_kind": row.get("actor_kind"),
        "display_name": row.get("display_name") or "",
        "content_type": row.get("content_type") or "",
        "expected_size_bytes": row.get("expected_size_bytes"),
        "final_size_bytes": row.get("final_size_bytes"),
        "status": row.get("status"),
        "failure_kind": row.get("failure_kind"),
        "error_message": row.get("error_message"),
        "checksum_sha256": row.get("checksum_sha256") or "",
        "created_at": row.get("created_at"),
        "terminal_at": row.get("terminal_at"),
    }


def collection_admin_public(col: dict) -> dict:
    """Collection projection for owner/admin CRUD routes."""
    row = as_dict(col)
    return {
        "id": row["id"],
        "space_id": row["space_id"],
        "owner_id": row["owner_id"],
        "slug": row["slug"],
        "title": row["title"],
        "description": row.get("description") or "",
        "published_at": row.get("published_at"),
        "item_count": int(row.get("item_count") or 0),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
