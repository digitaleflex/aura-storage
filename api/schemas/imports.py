"""Import job schemas (#340)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ImportJobIn(BaseModel):
    """Create a bulk import job. The API records the job; a worker (future)
    will process each item. The response omits secrets and storage paths."""
    model_config = ConfigDict(extra="forbid")
    total_items: int = Field(ge=1, le=10_000)


class ImportJobOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    space_id: str
    application_id: str
    created_by: str
    status: str
    total_items: int
    processed_items: int
    failed_items: int
    summary: str | None = None
    created_at: int
    updated_at: int
