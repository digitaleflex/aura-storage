"""Audio classification request schemas (#340)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AudioClassificationEnqueueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_ids: list[str] = Field(default_factory=list, max_length=100)


class AudioClassificationEnqueueUnclassifiedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=100, ge=1, le=500)


class AudioClassificationReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "reject"]
    corrected_category: str | None = Field(default=None, max_length=64)
    corrected_themes: list[str] | None = None
    corrected_folder: str | None = Field(default=None, max_length=256)
