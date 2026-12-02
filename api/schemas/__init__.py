"""Pydantic request/response schemas by domain (#340)."""
from typing import Literal

from ._common import Uuid4
from .admin import (
    ApplicationIn,
    ApplicationPatchIn,
    BucketIn,
    BucketPatchIn,
    IdentityIn,
    PartnerSiteIn,
    PartnerSitePatchIn,
    SpaceIn,
    SpacePatchIn,
    SpaceQuotasIn,
)
from .audio import (
    AudioClassificationEnqueueIn,
    AudioClassificationEnqueueUnclassifiedIn,
    AudioClassificationReviewIn,
)
from .auth import LoginIn, MasterModeIn
from .collections import CollectionIn, CollectionItemsIn, CollectionPatchIn
from .folders import FolderIn, FolderPatchIn
from .hls import SubtitleIn
from .imports import ImportJobIn, ImportJobOut
from .maintenance import (
    BulkIdsIn,
    CoverApplyIn,
    CoverSearchIn,
    CoverSelectionIn,
    EmblematicCoverIn,
    OrphanCleanupIn,
    OrphanUploadIn,
)
from .objects import ObjectPatchIn, ReplaceObjectIn, TagsIn
from .portal import BookmarkIn, PlaylistIn, ProgressIn, PublicationIn, PublicProfilePatch
from .shares import FolderShareIn, ShareIn
from .transfers import DuplicateScanIn, DuplicateScanItemIn, PartUrlsIn, UploadIntentIn

# Compatibility aliases (old api.schemas module exposed these).
ObjectStatus = Literal[
    "pending", "verifying", "available", "suspect", "deleted", "expired", "failed",
    "aborted", "purging",
]
ObjectSort = Literal["created_at", "display_name", "size_bytes"]
SortOrder = Literal["asc", "desc"]
TransferStatus = Literal["available", "failed", "aborted", "expired"]

_COMPAT: dict[str, tuple[str, str]] = {}


def __getattr__(name: str):
    target = _COMPAT.get(name)
    if target is None:
        raise AttributeError(name)
    mod_name, attr = target
    import importlib

    mod = importlib.import_module(mod_name)
    return getattr(mod, attr)


__all__ = [
    "ApplicationIn",
    "ApplicationPatchIn",
    "AudioClassificationEnqueueIn",
    "AudioClassificationEnqueueUnclassifiedIn",
    "AudioClassificationReviewIn",
    "BookmarkIn",
    "BucketIn",
    "BucketPatchIn",
    "BulkIdsIn",
    "CollectionIn",
    "CollectionItemsIn",
    "CollectionPatchIn",
    "CoverApplyIn",
    "CoverSearchIn",
    "CoverSelectionIn",
    "DuplicateScanIn",
    "DuplicateScanItemIn",
    "EmblematicCoverIn",
    "FolderIn",
    "FolderPatchIn",
    "FolderShareIn",
    "IdentityIn",
    "ImportJobIn",
    "ImportJobOut",
    "LoginIn",
    "MasterModeIn",
    "ObjectPatchIn",
    "ObjectSort",
    "ObjectStatus",
    "OrphanCleanupIn",
    "OrphanUploadIn",
    "PartUrlsIn",
    "PartnerSiteIn",
    "PartnerSitePatchIn",
    "PlaylistIn",
    "ProgressIn",
    "PublicationIn",
    "PublicProfilePatch",
    "ReplaceObjectIn",
    "ShareIn",
    "SortOrder",
    "SpaceIn",
    "SpacePatchIn",
    "SpaceQuotasIn",
    "SubtitleIn",
    "TagsIn",
    "TransferStatus",
    "UploadIntentIn",
    "Uuid4",
]
