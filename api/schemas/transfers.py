"""Transfer/upload request schemas (#340)."""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import Uuid4

DUPLICATE_SCAN_MAX_ITEMS = 5000
_SHA256_HEX = re.compile(r"^[0-9a-fA-F]{64}$")


class UploadIntentIn(BaseModel):
    # `bucket` is optional and validated against the caller's space (#36). Object
    # keys are always generated server-side; no client field can choose them.
    model_config = ConfigDict(extra="forbid")
    bucket: str | None = Field(default=None, max_length=63)
    display_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=127)
    # Declared upload size. It is bound into the presigned URL as a signed
    # Content-Length so an uploader cannot exceed it (#40); the API refuses a
    # declared size above the configured object cap before presigning. Zero is
    # accepted only when empty objects are enabled for this deployment.
    size_bytes: int = Field(ge=0)
    folder_id: Uuid4 | None = None
    content_encoding: str | None = Field(default=None, max_length=16)
    # Optional client-generated UUID identifying one upload batch/session
    # (#246). It is carried to the terminal transfer journal only; no storage
    # key, URL or credential is derived from it. Omitted keeps the old shape.
    transfer_session_id: Uuid4 | None = None


class PartUrlsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    part_numbers: list[int] = Field(min_length=1, max_length=100)


class DuplicateScanItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parentPath: str
    name: str = Field(min_length=1)
    sizeBytes: int = Field(ge=0)
    sha256: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be empty")
        return value

    @field_validator("sha256")
    @classmethod
    def _sha256(cls, value: str | None) -> str | None:
        if value is not None and not _SHA256_HEX.fullmatch(value):
            raise ValueError("sha256 must be 64 hexadecimal characters")
        return value


class DuplicateScanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[DuplicateScanItemIn] = Field(max_length=DUPLICATE_SCAN_MAX_ITEMS)
