"""Maintenance/admin operation schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class BulkIdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1)


class CoverSelectionIn(BaseModel):
    object_id: str = Field(min_length=1, max_length=64)
    candidate_url: str | None = Field(default=None, max_length=2048)
    model_config = ConfigDict(extra="forbid")


class CoverSearchIn(BaseModel):
    object_id: str = Field(min_length=1, max_length=64)
    isbn: str | None = Field(default=None, max_length=32)
    limit: int = Field(default=12, ge=1, le=20)
    model_config = ConfigDict(extra="forbid")


class GeneratedCoverIn(BaseModel):
    """A typographic cover rendered in the browser (PNG, base64) by an operator."""

    object_id: str = Field(min_length=1, max_length=64)
    image_png: str = Field(min_length=1, max_length=4_500_000)
    template_id: str | None = Field(default=None, max_length=64)
    model_config = ConfigDict(extra="forbid")


class CoverApplyIn(BaseModel):
    dry_run: bool = True
    confirm: bool = False
    limit: int = Field(default=50, ge=1, le=200)
    model_config = ConfigDict(extra="forbid")


class EmblematicCoverIn(BaseModel):
    emblematic: bool
    model_config = ConfigDict(extra="forbid")


class OrphanUploadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=1024)
    upload_id: str = Field(min_length=1, max_length=1024)


class OrphanCleanupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bucket: str = Field(min_length=1, max_length=63)
    keys: list[str] = Field(default_factory=list, max_length=100)
    uploads: list[OrphanUploadIn] = Field(default_factory=list, max_length=100)
