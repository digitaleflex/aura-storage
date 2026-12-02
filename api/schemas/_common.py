"""Shared schema helpers and constants (#340)."""
from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator

from api import ids


# Pydantic v4-strict UUID: accepts any uuid.UUID input (including v7
# generated client-side) and normalizes to the canonical lowercase form.
# The previous regex accepted only v4; that was a compat regression (#328).
def _canonical_uuid(value: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise ValueError("must be a canonical UUID v4")
    return canonical


Uuid4 = Annotated[str, AfterValidator(_canonical_uuid)]

# Lifecycle values accepted by the admin registry (#M04). Applications and spaces
# are soft-disabled, never deleted.
APPLICATION_STATUSES = frozenset({"active", "disabled"})
SPACE_STATUSES = frozenset({"active", "disabled"})

_PUBLIC_SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
_TAG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")


def normalize_slug(value: str) -> str:
    slug = value.strip().lower()
    if not _PUBLIC_SLUG_RE.fullmatch(slug):
        raise ValueError(
            "slug must be 2-63 characters: lowercase letters, digits and dashes"
        )
    return slug


def normalize_tags(values: list[str]) -> list[str]:
    out: list[str] = []
    for raw in values:
        tag = raw.strip().lower()
        if not tag:
            continue
        if not _TAG_RE.fullmatch(tag):
            raise ValueError(
                "tags must be 1-32 characters: lowercase letters, digits and dashes"
            )
        if tag not in out:
            out.append(tag)
    if len(out) > 20:
        raise ValueError("at most 20 tags per object")
    return out


def trim_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ValueError("name must not be blank")
    return name


def validate_folder_name(value: str) -> str:
    name = value.strip()
    if not name or name in (".", ".."):
        raise ValueError("invalid folder name")
    if any(ch in name for ch in ("/", "\\")) or any(ord(ch) < 32 for ch in name):
        raise ValueError("invalid folder name")
    return name
