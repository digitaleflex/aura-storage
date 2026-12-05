"""Folder share public redemption use-cases (#349).

Routes own HTTP transport, response mapping, and audit emission. These
functions keep folder share redemption rules testable without FastAPI.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from .. import folder_shares, ids, shares
from ..transfer import AVAILABLE


class FolderShareRedemptionDenied(LookupError):
    """A folder share redemption was denied; routes return a uniform 404 page."""

    def __init__(
        self,
        reason: str,
        share_id: str | None = None,
        folder_id: str | None = None,
    ):
        super().__init__(reason)
        self.reason = reason
        self.share_id = share_id
        self.folder_id = folder_id


@dataclass(slots=True)
class FolderShareViewResult:
    share_id: str
    folder_id: str
    token: str
    folder: dict
    chain: list[dict]
    folders: list[dict]
    objects: list[dict]
    page: int
    has_next: bool
    expires_at: int
    now: int


@dataclass(slots=True)
class FolderShareObjectResult:
    share_id: str
    folder_id: str
    object_id: str
    space_id: str
    size_bytes: int
    redirect_url: str
    use_count: int
    content_disposition: str


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def resolve_folder_share(
    repo,
    token: str,
    *,
    now: int | None = None,
    on_resolved=None,
) -> tuple[dict, dict]:
    """Resolve a public folder share token to (share_row, folder_row).

    Raises ``FolderShareRedemptionDenied`` for any ineligible state so callers
    can map to the indistinguishable 404 page.
    """
    now = int(time.time()) if now is None else int(now)
    if not shares.is_well_formed(token):
        raise FolderShareRedemptionDenied("unknown")

    found = repo.get_folder_share_by_token_hash(shares.fingerprint(token))
    if found is None:
        raise FolderShareRedemptionDenied("unknown")
    row = _as_dict(found)

    if row.get("revoked_at"):
        raise FolderShareRedemptionDenied("revoked", row["id"], row["folder_id"])
    if int(row["expires_at"]) <= now:
        raise FolderShareRedemptionDenied("expired", row["id"], row["folder_id"])

    max_uses = row.get("max_uses")
    if max_uses is not None and int(row["use_count"]) >= int(max_uses):
        raise FolderShareRedemptionDenied("exhausted", row["id"], row["folder_id"])

    folder = repo.get_folder(row["folder_id"], owner_id=row["created_by"])
    if folder is None:
        raise FolderShareRedemptionDenied("folder_missing", row["id"], row["folder_id"])

    if on_resolved is not None:
        on_resolved(row)
    return row, _as_dict(folder)


def view_folder_share(
    repo,
    token: str,
    *,
    folder_query_id: str | None,
    page: int,
    now: int | None = None,
    on_resolved=None,
) -> FolderShareViewResult:
    """Build the data needed to render a shared folder page."""
    now = int(time.time()) if now is None else int(now)
    row, folder = resolve_folder_share(repo, token, now=now, on_resolved=on_resolved)

    owner_id = folder["owner_id"]
    root_id = folder["id"]
    current_id = root_id
    if folder_query_id is not None:
        canonical = ids.canonical(folder_query_id)
        if canonical is None or not folder_shares.folder_in_subtree(
            repo, canonical, root_id, owner_id
        ):
            raise FolderShareRedemptionDenied("outside_share", row["id"], row["folder_id"])
        current_id = canonical

    chain = folder_shares.folder_path(repo, current_id, root_id, owner_id)
    if chain is None:
        raise FolderShareRedemptionDenied("outside_share", row["id"], row["folder_id"])

    folders = [
        _as_dict(f)
        for f in repo.list_folders(owner_id=owner_id, parent_id=current_id)
    ]
    rows = repo.list_objects(
        space_id=row["space_id"],
        owner_id=owner_id,
        folder_id=current_id,
        status=AVAILABLE,
        sort="display_name",
        order="asc",
        limit=folder_shares.PAGE_SIZE + 1,
        offset=page * folder_shares.PAGE_SIZE,
    )
    objects = [_as_dict(o) for o in rows[: folder_shares.PAGE_SIZE]]
    has_next = len(rows) > folder_shares.PAGE_SIZE
    return FolderShareViewResult(
        share_id=row["id"],
        folder_id=current_id,
        token=token,
        folder=folder,
        chain=chain,
        folders=folders,
        objects=objects,
        page=page,
        has_next=has_next,
        expires_at=int(row["expires_at"]),
        now=now,
    )


def redeem_folder_share_object(
    repo,
    token: str,
    object_id: str,
    *,
    now: int | None = None,
    share_presign_ttl: int,
    public_download_require_premium: bool,
    download: bool = False,
    on_resolved=None,
    require_premium=None,
    check_egress_quota=None,
    record_egress=None,
    record_object_event=None,
    presign_get=None,
) -> FolderShareObjectResult:
    """Resolve a shared file to a short-lived presigned redirect target."""
    now = int(time.time()) if now is None else int(now)
    row, folder = resolve_folder_share(repo, token, now=now, on_resolved=on_resolved)

    canonical = ids.canonical(object_id)
    if canonical is None:
        raise FolderShareRedemptionDenied("object_unavailable", row["id"], row["folder_id"])
    target = repo.get_object(
        canonical, space_id=row["space_id"], owner_id=folder["owner_id"]
    )
    if target is None or target["status"] != AVAILABLE:
        raise FolderShareRedemptionDenied("object_unavailable", row["id"], row["folder_id"])
    obj = _as_dict(target)
    if not folder_shares.folder_in_subtree(
        repo, obj["folder_id"], folder["id"], folder["owner_id"]
    ):
        raise FolderShareRedemptionDenied("outside_share", row["id"], row["folder_id"])

    if public_download_require_premium and obj.get("published_at"):
        try:
            if require_premium is not None:
                require_premium()
        except Exception:
            raise FolderShareRedemptionDenied("premium_required", row["id"], row["folder_id"]) from None

    size_bytes = int(obj["size_bytes"])
    try:
        if check_egress_quota is not None:
            check_egress_quota(row["space_id"], size_bytes)
    except Exception:
        raise FolderShareRedemptionDenied("egress_quota", row["id"], row["folder_id"]) from None

    if not repo.consume_folder_share(row["id"], now):
        raise FolderShareRedemptionDenied("exhausted", row["id"], row["folder_id"])

    inline = shares.inline_allowed(obj["content_type"])
    disposition = "attachment" if download or not inline else "inline"
    remaining_grant = max(1, int(row["expires_at"]) - now)
    presign_ttl = min(int(share_presign_ttl), remaining_grant)
    url = presign_get(
        obj["bucket"],
        obj["object_key"],
        presign_ttl,
        content_disposition=shares.content_disposition_header(
            disposition, obj["display_name"]
        ),
        content_type=obj["content_type"],
    )
    if record_egress is not None:
        record_egress(row["space_id"], size_bytes, "share")
    if record_object_event is not None:
        record_object_event(obj["id"], size_bytes, "share")
    return FolderShareObjectResult(
        share_id=row["id"],
        folder_id=obj["folder_id"],
        object_id=obj["id"],
        space_id=row["space_id"],
        size_bytes=size_bytes,
        redirect_url=url,
        use_count=int(row["use_count"]) + 1,
        content_disposition=disposition,
    )
