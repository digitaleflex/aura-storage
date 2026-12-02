"""Collection request schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import Uuid4, normalize_slug


class CollectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(min_length=2, max_length=63)
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str) -> str:
        return normalize_slug(value)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("title must not be blank")
        return cleaned


class CollectionPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    published: bool | None = None


class CollectionItemsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_ids: list[Uuid4] = Field(default_factory=list, max_length=500)
