"""Object-related request schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import Uuid4, normalize_tags


class ReplaceObjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_object_id: Uuid4


class ObjectPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    folder_id: Uuid4 | None = None


class PurgeIn(BaseModel):
    """Confirmation for a single purge outside master mode (#590).

    ``confirm`` must repeat the object id, so a stray or replayed POST cannot
    erase bytes; master mode (password step-up) waives it, as for bulk purges.
    """
    model_config = ConfigDict(extra="forbid")
    confirm: str | None = Field(default=None, max_length=64)


class TagsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("tags")
    @classmethod
    def valid_tags(cls, value: list[str]) -> list[str]:
        return normalize_tags(value)
