"""Pydantic request schemas for the audiobook API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

class DevLoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(default="", max_length=200)


class WorkIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    language: str = Field(min_length=2, max_length=16)
    description: str = Field(default="", max_length=20_000)
    publication_year: int | None = Field(default=None, ge=1000, le=3000)


class ContributorIn(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    role: Literal["author", "narrator", "translator", "adapter", "illustrator", "other"]
    position: int = Field(default=0, ge=0, le=10_000)
    sort_name: str = Field(default="", max_length=500)


class EditionIn(BaseModel):
    work_id: UUID
    title: str = Field(min_length=1, max_length=500)
    language: str = Field(min_length=2, max_length=16)
    description: str = Field(min_length=1, max_length=50_000)
    duration_ms: int = Field(default=0, ge=0)
    slug: str | None = Field(default=None, max_length=140)
    publisher: str = Field(default="", max_length=300)
    publication_date: date | None = None
    cover_asset_id: UUID | None = None
    access_model: Literal["free", "paid", "subscription"] = "free"
    publication_kind: Literal["audiobook", "ebook"] = "audiobook"

    @model_validator(mode="after")
    def _kind_consistency(self) -> EditionIn:
        if self.publication_kind == "audiobook" and self.duration_ms <= 0:
            raise ValueError("audiobook editions require a positive duration_ms")
        if self.publication_kind == "ebook" and self.duration_ms > 0:
            raise ValueError("ebook editions must not declare a duration_ms")
        return self


class EbookAssetIn(BaseModel):
    asset_id: UUID
    format: Literal["epub", "pdf"]


class AssetIn(BaseModel):
    storage_object_id: str = Field(min_length=1, max_length=200)
    kind: Literal["source", "hls", "cover", "subtitle", "derivative", "ebook"] = "source"
    content_type: str = Field(default="", max_length=200)
    size_bytes: int = Field(default=-1, ge=-1)
    checksum_sha256: str = Field(default="", max_length=128)
    duration_ms: int | None = Field(default=None, ge=0)
    codec: str = Field(default="", max_length=100)
    status: Literal[
        "initiated", "uploaded", "quarantined", "validating", "ready",
        "rejected", "blocked", "superseded", "deleted",
    ] = "ready"


class TrackIn(BaseModel):
    position: int = Field(ge=1, le=100_000)
    title: str = Field(default="", max_length=500)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    asset_id: UUID | None = None
    status: Literal["pending", "ready", "unavailable", "blocked"] = "ready"


class ChapterIn(BaseModel):
    position: int = Field(ge=1, le=100_000)
    title: str = Field(default="", max_length=500)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)


class RightsIn(BaseModel):
    starts_at: datetime
    ends_at: datetime
    territory_code: str = Field(default="WORLD", min_length=2, max_length=32)
    channel: Literal["stream", "download", "preview"] = "stream"
    status: Literal["planned", "active", "suspended", "expired", "terminated"] = "active"
    contract_id: UUID | None = None
    max_downloads: int | None = Field(default=None, ge=0)
    allowed_formats: list[str] | None = None


class EntitlementIn(BaseModel):
    listener_id: UUID
    source_type: Literal[
        "purchase", "subscription", "free", "promotion", "manual", "personal_import"
    ]
    source_id: str = Field(default="", max_length=200)
    scope_type: Literal["edition", "work", "plan_catalog", "personal_asset"]
    scope_id: str = Field(min_length=1, max_length=200)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    status: Literal["pending", "active", "suspended", "revoked", "expired", "canceled"] = "active"


class LibraryIn(BaseModel):
    work_id: UUID
    preferred_edition_id: UUID | None = None
    source: Literal["manual", "purchase", "subscription", "import", "promotion"] = "manual"


class SessionIn(BaseModel):
    edition_id: UUID
    device_id: UUID | None = None
    takeover: bool = False


class EventIn(BaseModel):
    event_id: UUID | None = None
    client_seq: int = Field(ge=1, le=2_147_483_647)
    kind: Literal["start", "heartbeat", "seek", "pause", "resume", "ended", "takeover"]
    position_ms: int = Field(ge=0)
    track_id: UUID | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    occurred_at_client: datetime | None = None
    playback_rate: float = Field(default=1.0, ge=0.25, le=4.0)


class ProfileIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, max_length=1000)
    marketing_opt_in: bool | None = None
    locale: str | None = Field(default=None, min_length=2, max_length=16)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    territory_code: str | None = Field(default=None, min_length=2, max_length=32)


class PreferencesIn(BaseModel):
    preferred_languages: list[str] = Field(default_factory=list, max_length=20)
    preferred_category_slugs: list[str] = Field(default_factory=list, max_length=50)
    preferred_authors: list[str] = Field(default_factory=list, max_length=50)
    preferred_narrators: list[str] = Field(default_factory=list, max_length=50)
    min_duration_ms: int | None = Field(default=None, ge=0)
    max_duration_ms: int | None = Field(default=None, ge=0)
    prefer_completed: bool = False


class RecommendationDismissalIn(BaseModel):
    kind: Literal["author", "category", "reason"]
    value: str = Field(min_length=1, max_length=200)


class RecommendationEventIn(BaseModel):
    event: Literal["impression", "click", "play"]
    edition_id: UUID
    section: str = Field(default="", max_length=50)
    reason: str = Field(default="", max_length=80)


class RecommendationEventsIn(BaseModel):
    events: list[RecommendationEventIn] = Field(default_factory=list, max_length=20)


class DeviceIn(BaseModel):
    name: str = Field(default="", max_length=200)
    platform: str = Field(default="", max_length=100)


class PersonalCollectionIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class PersonalCollectionItemIn(BaseModel):
    work_id: UUID
    position: int = Field(default=0, ge=0, le=100_000)


class CategoryIn(BaseModel):
    slug: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class EditorialCollectionIn(BaseModel):
    slug: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


class EditorialCollectionItemIn(BaseModel):
    edition_id: UUID
    position: int = Field(default=0, ge=0, le=100_000)


class ContractIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    licensor: str = Field(default="", max_length=300)
    territory_scope: str = Field(default="WORLD", min_length=2, max_length=32)
    starts_at: datetime
    ends_at: datetime
    status: Literal["draft", "active", "suspended", "expired", "terminated"] = "draft"
    notes: str = Field(default="", max_length=5000)


class EntitlementRevokeIn(BaseModel):
    reason: str = Field(default="revoked", max_length=500)

class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(default="", max_length=10000)
    active: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class AnnouncementUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, max_length=10000)
    active: bool | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    clear_starts: bool = False
    clear_ends: bool = False


class ShelfIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    position: int = Field(default=0, ge=0, le=100_000)
    visible: bool = True
    limit: int = Field(default=0, ge=0, le=100_000)
    featured_edition_ids: list[UUID] = Field(default_factory=list)
    status: Literal["draft", "published"] = "draft"


class ShelfUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    position: int | None = Field(default=None, ge=0, le=100_000)
    visible: bool | None = None
    limit: int | None = Field(default=None, ge=0, le=100_000)
    featured_edition_ids: list[UUID] | None = None
    status: Literal["draft", "published"] | None = None


class CheckoutIn(BaseModel):
    plan_code: str = Field(min_length=1, max_length=80)
    idempotency_key: str = Field(default="", max_length=200)
    promo_code: str = Field(default="", max_length=50)


class MetadataSearchIn(BaseModel):
    text: str = Field(default="", max_length=500)
    kind: Literal["ebook", "audiobook", "unknown"] = "unknown"
    language: str = Field(default="", max_length=16)
    limit: int = Field(default=10, ge=1, le=50)
    identifier: str = Field(default="", max_length=200)
    identifier_kind: Literal[
        "", "isbn", "isbn10", "isbn13", "asin", "openlibrary", "itunes", "google_books"
    ] = ""

    @model_validator(mode="after")
    def _requires_term(self) -> MetadataSearchIn:
        if not self.text and not self.identifier:
            raise ValueError("text or identifier is required")
        return self


class MetadataReviewIn(BaseModel):
    decision: Literal["link_existing", "reject"]
    target_entity_type: Literal["work", "edition"] | None = None
    target_entity_id: UUID | None = None
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _target_required_for_link(self) -> MetadataReviewIn:
        if self.decision == "link_existing" and (
            not self.target_entity_type or not self.target_entity_id
        ):
            raise ValueError("link_existing requires a work or edition target")
        return self


class IngestStartIn(BaseModel):
    source: Literal["manual", "shelfmark", "partner"] = "manual"
    source_ref: str = Field(default="", max_length=200)
    filename: str = Field(min_length=1, max_length=255)
    staged_path: str = Field(min_length=1, max_length=2000)
    declared_content_type: str = Field(default="", max_length=200)
    batch_id: UUID | None = None
    target_edition_id: UUID | None = None
    track_position: int | None = Field(default=None, ge=1, le=100_000)
    track_title: str = Field(default="", max_length=500)
    duration_ms: int | None = Field(default=None, ge=0)


class IngestRejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


# ---------------------------------------------------------------------------


class PromoCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    discount_type: Literal["percent", "fixed"]
    discount_value: int = Field(gt=0)
    scope: Literal["all", "plan"] = "all"
    plan_code: str | None = None
    max_uses: int | None = None
    one_per_listener: bool = True


class TranscriptionRequestIn(BaseModel):
    asset_id: UUID | None = None
    edition_id: UUID | None = None

    @model_validator(mode="after")
    def _target_required(self) -> TranscriptionRequestIn:
        if self.asset_id is None and self.edition_id is None:
            raise ValueError("asset_id or edition_id is required")
        return self


class ChapterProposalReviewIn(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)


class TranscriptSummaryIn(BaseModel):
    summary: str = Field(min_length=1, max_length=20_000)


# ----------------------------------------------------------------------
# AURA Mind: private notes and audio bookmarks
# ----------------------------------------------------------------------
MAX_NOTE_TAGS = 10
MAX_NOTE_TAG_LENGTH = 40


def _normalize_tags(value: list[str]) -> list[str]:
    tags: list[str] = []
    for raw in value:
        tag = raw.strip()
        if not tag:
            continue
        if len(tag) > MAX_NOTE_TAG_LENGTH:
            raise ValueError(f"a tag may not exceed {MAX_NOTE_TAG_LENGTH} characters")
        if tag not in tags:
            tags.append(tag)
    if len(tags) > MAX_NOTE_TAGS:
        raise ValueError(f"at most {MAX_NOTE_TAGS} tags are allowed")
    return tags


class NoteIn(BaseModel):
    edition_id: UUID
    position_ms: int = Field(default=0, ge=0)
    chapter_id: UUID | None = None
    body: str = Field(min_length=1, max_length=10_000)
    tags: list[str] = Field(default_factory=list, max_length=MAX_NOTE_TAGS)

    @field_validator("body")
    @classmethod
    def _body_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("body may not be blank")
        return value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str]) -> list[str]:
        return _normalize_tags(value)


class NoteUpdateIn(BaseModel):
    position_ms: int | None = Field(default=None, ge=0)
    chapter_id: UUID | None = None
    body: str | None = Field(default=None, min_length=1, max_length=10_000)
    tags: list[str] | None = Field(default=None, max_length=MAX_NOTE_TAGS)

    @field_validator("body")
    @classmethod
    def _body_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("body may not be blank")
        return value

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _normalize_tags(value)


class BookmarkIn(BaseModel):
    edition_id: UUID
    position_ms: int = Field(ge=0)
    chapter_id: UUID | None = None
    label: str = Field(default="", max_length=200)


class BookmarkUpdateIn(BaseModel):
    position_ms: int | None = Field(default=None, ge=0)
    chapter_id: UUID | None = None
    label: str | None = Field(default=None, max_length=200)
