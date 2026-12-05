"""HLS/subtitle request schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class SubtitleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subtitle_object_id: str | None = None
