"""Portal/public-facing request schemas (#340)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import Uuid4, normalize_slug


class PublicationIn(BaseModel):
    """Publish or unpublish an object under a stable public slug.

    The slug is the permanent capability: it survives a content replacement, so
    course sites never have to be edited when a file is updated.
    """
    model_config = ConfigDict(extra="forbid")
    slug: str | None = Field(default=None, max_length=63)
    published: bool = True

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str | None) -> str | None:
        return None if value is None else normalize_slug(value)


class ProgressIn(BaseModel):
    """Playback position posted by the public player (CSRF-protected).

    ``kind`` is advisory: the server decides ``start`` for a first sample or a
    backward seek, and only accepts ``end`` from the player. ``client_event_id``
    is an optional deduplication key for retried samples (#320).
    """
    model_config = ConfigDict(extra="forbid")
    object_id: Uuid4
    position_seconds: float = Field(ge=0, le=864000)
    kind: Literal["start", "position", "end"] = "position"
    client_event_id: str = Field(default="", max_length=120)
    # Cross-device resume (#506): the client timestamp decides which position
    # wins; the device family is only shown back to the listener.
    client_ts: int | None = Field(default=None, ge=0)
    device: str = Field(default="", max_length=60)


class BookmarkIn(BaseModel):
    """A named position in a book, posted by the public player (CSRF-protected)."""
    model_config = ConfigDict(extra="forbid")
    object_id: Uuid4
    position_seconds: float = Field(ge=0, le=864000)
    note: str = Field(default="", max_length=200)


class BookmarkNoteIn(BaseModel):
    """Editable bookmark note (#446), plain text, escaped at render time."""
    model_config = ConfigDict(extra="forbid")
    note: str = Field(default="", max_length=500)


class PlaylistIn(BaseModel):
    """A private playlist name (CSRF-protected)."""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)


class PlaylistOrderIn(BaseModel):
    """Exact permutation of a playlist's books (#447)."""
    model_config = ConfigDict(extra="forbid")
    object_ids: list[Uuid4] = Field(min_length=1, max_length=500)


class PublicProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(default="", max_length=120)


GOAL_CHOICES = (30, 60, 120, 180, 300)


class ListenGoalIn(BaseModel):
    """Weekly listening goal (#442): one of the fixed choices, or null."""
    model_config = ConfigDict(extra="forbid")
    minutes: int | None = None

    @field_validator("minutes")
    @classmethod
    def allowed(cls, value: int | None) -> int | None:
        if value is not None and value not in GOAL_CHOICES:
            raise ValueError("minutes must be 30, 60, 120, 180, 300 or null")
        return value


class CheckoutIn(BaseModel):
    """Start a KKiaPay checkout for a plan of the current catalogue.

    The amount is never sent by the client: the server freezes it in the order.
    """
    model_config = ConfigDict(extra="forbid")
    plan_code: str = Field(min_length=1, max_length=40)
    idempotency_key: str = Field(default="", max_length=200)


class PaymentConfirmIn(BaseModel):
    """Transaction id returned by the KKiaPay widget, verified server-side."""
    model_config = ConfigDict(extra="forbid")
    transaction_id: str = Field(min_length=1, max_length=200)
