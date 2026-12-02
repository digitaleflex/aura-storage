"""Admin/registry request schemas (#340)."""
from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._common import APPLICATION_STATUSES, SPACE_STATUSES, Uuid4, trim_name

OBJECTS_READ = "objects:read"


def _normalize_partner_url(value: str) -> str:
    """An https origin (optionally with a base path) and nothing else.

    The URL is documentation/metadata for operators, not an enforcement point,
    but it must be a copy-pasteable origin: no credentials, query or fragment,
    and no cleartext http.
    """
    parts = urlsplit(value.strip())
    if (
        parts.scheme != "https"
        or not parts.netloc
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
    ):
        raise ValueError("site_url must be an https origin without credentials, query or fragment")
    return f"https://{parts.netloc}{parts.path.rstrip('/')}"


class ApplicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=63)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return trim_name(value)


class SpaceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application_id: Uuid4
    name: str = Field(min_length=1, max_length=63)
    environment: str = Field(min_length=1, max_length=32)
    default_bucket: str | None = Field(default=None, max_length=63)

    @field_validator("name", "environment")
    @classmethod
    def _label(cls, value: str) -> str:
        return trim_name(value)


class ApplicationPatchIn(BaseModel):
    # Partial update of an application (#M04). `name` is the only mutable label;
    # `status` carries activation/deactivation. `model_fields_set` tells "not
    # sent" apart from an explicit null (which is refused for both fields).
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=63)
    status: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else trim_name(value)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str | None) -> str | None:
        if value is not None and value not in APPLICATION_STATUSES:
            raise ValueError("invalid status")
        return value


class SpacePatchIn(BaseModel):
    # Controlled modification of a space (#M04). `application_id` is deliberately
    # absent: reassigning a space to another application would move every object,
    # bucket and identity to a different tenant, so it is not an editable field.
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=63)
    environment: str | None = Field(default=None, min_length=1, max_length=32)
    status: str | None = None

    @field_validator("name", "environment")
    @classmethod
    def _label(cls, value: str | None) -> str | None:
        return None if value is None else trim_name(value)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str | None) -> str | None:
        if value is not None and value not in SPACE_STATUSES:
            raise ValueError("invalid status")
        return value


class SpaceQuotasIn(BaseModel):
    """Monthly ceilings for one space. Explicit null clears a quota.

    Storage is enforced at upload intent. Egress is an estimate (issued intents
    and share redemptions), because AURA never proxies object bytes.
    """
    model_config = ConfigDict(extra="forbid")
    storage_bytes: int | None = Field(default=None, ge=0, le=10**15)
    egress_bytes_monthly: int | None = Field(default=None, ge=0, le=10**15)


class BucketIn(BaseModel):
    # Register an additional bucket for an existing space (#M04). The name is
    # validated against the S3 naming rules before it can be used by a client.
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=63)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return trim_name(value)


class BucketPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_default: bool


class IdentityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    space_id: Uuid4
    name: str = Field(min_length=1, max_length=63)
    scopes: list[str] = Field(default_factory=list)
    ttl_seconds: int | None = Field(default=None, ge=1)


class PartnerSiteIn(BaseModel):
    """Create a partner integration: metadata + its dedicated service identity.

    The identity is the credential (rotated/revoked through the identity routes);
    this row only records which external site consumes which space, and the TTL
    its media route should target. Scopes stay data-plane only.
    """
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=63)
    site_url: str = Field(min_length=8, max_length=255)
    space_id: Uuid4
    scopes: list[str] = Field(default_factory=lambda: [OBJECTS_READ])
    ttl_seconds: int | None = Field(default=None, ge=60)
    default_ttl_seconds: int | None = Field(default=None, ge=60, le=604_800)
    notes: str = Field(default="", max_length=2000)

    @field_validator("site_url")
    @classmethod
    def valid_site_url(cls, value: str) -> str:
        return _normalize_partner_url(value)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str) -> str:
        return value.strip()


class PartnerSitePatchIn(BaseModel):
    """Edit the trust metadata. The identity and the space are not editable:
    moving a site to another space means a new identity and a new key."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=63)
    site_url: str | None = Field(default=None, min_length=8, max_length=255)
    default_ttl_seconds: int | None = Field(default=None, ge=60, le=604_800)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("site_url")
    @classmethod
    def valid_site_url(cls, value: str | None) -> str | None:
        return None if value is None else _normalize_partner_url(value)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        return None if value is None else value.strip()
