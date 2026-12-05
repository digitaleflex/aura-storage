"""Folder request schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import Uuid4, validate_folder_name


class FolderIn(BaseModel):
    # Logical folder creation (#61). `parent_id` is omitted/null for a root folder.
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    parent_id: Uuid4 | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return validate_folder_name(value)


class FolderPatchIn(BaseModel):
    # Partial update. `model_fields_set` distinguishes "not sent" from an explicit
    # null (which moves the folder back to the root level).
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: Uuid4 | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else validate_folder_name(value)
