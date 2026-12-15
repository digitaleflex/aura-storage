"""Object bytes integrity invariant (S10), extracted from api.main (M1)."""
from __future__ import annotations

import logging

from fastapi import HTTPException

from .config import settings
from .s3 import SSE_ALGORITHM
from .store import repo

log = logging.getLogger("uvicorn.error")


def _assert_bytes_intact(oid: str, row: dict) -> None:
    """Invariant S10: published bytes must still match the catalogue.

    A divergence marks the object ``suspect`` and blocks reading until an
    operator re-verifies it (``POST /api/v1/admin/objects/{oid}/reverify``).
    An unreachable backend is *not* treated as corruption: availability wins
    over a transient HEAD failure, as before.
    """
    from .s3clients import s3ops

    try:
        head = s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
        if int(head.get("ContentLength", -1)) != int(row["size_bytes"]) or (
            settings.require_sse and head.get("ServerSideEncryption") != SSE_ALGORITHM
        ):
            repo.set_status(oid, "suspect")
            raise HTTPException(status_code=409, detail="object integrity suspect")
    except HTTPException:
        raise
    except Exception as exc:
        # Availability wins over a transient HEAD failure (see docstring),
        # but the skipped check must stay visible in the logs.
        log.warning(
            "bytes integrity check skipped oid=%s error=%s: %s",
            oid, type(exc).__name__, exc,
        )
