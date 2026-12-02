"""Share-link request schemas (#340)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ShareIn(BaseModel):
    """Create a public read-only share link for one object.

    ``expires_in`` is optional but never unbounded: the server refuses anything
    above ``AURA_SHARE_TTL_MAX``. ``max_uses`` turns the link into a
    burn-after-N-read link.
    """
    model_config = ConfigDict(extra="forbid")
    expires_in: int | None = Field(default=None, ge=60)
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)
    # `attachment` is the default so a share link downloads rather than renders.
    content_disposition: Literal["attachment", "inline"] = "attachment"


class FolderShareIn(BaseModel):
    """Create a public read-only link for a whole folder subtree.

    Bounded like an object share: ``expires_in`` is optional but never above
    ``AURA_SHARE_TTL_MAX``, and ``max_uses`` (when set) counts file downloads,
    not page views. Subfolders are always included.
    """
    model_config = ConfigDict(extra="forbid")
    expires_in: int | None = Field(default=None, ge=60)
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)
