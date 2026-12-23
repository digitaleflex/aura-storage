"""PostgreSQL persistence for the audiobook bounded context.

The implementation is split by concern (identity, catalog, library/entitlements,
playback, audit) while preserving ``Repository`` as the single public entrypoint.
"""
from __future__ import annotations

from .analytics import AnalyticsRepository
from .announcements import AnnouncementsRepository
from .audio_fingerprint import AudioFingerprintRepository
from .audio_quality import AudioQualityRepository
from .audit import AuditRepository
from .base import _jsonable
from .catalog import CatalogRepository
from .downloads import DownloadsRepository
from .identity import IdentityRepository
from .ingestion import IngestRepository
from .library import LibraryRepository
from .metadata import MetadataRepository
from .notes import NotesRepository
from .notifications import NotificationsRepository
from .payments import PaymentsRepository
from .playback import PlaybackRepository
from .recommendations import RecommendationsRepository
from .shelves import ShelvesRepository
from .transcripts import TranscriptionRepository


class Repository(
    AudioFingerprintRepository,
    AudioQualityRepository,
    IdentityRepository,
    CatalogRepository,
    DownloadsRepository,
    IngestRepository,
    LibraryRepository,
    MetadataRepository,
    NotesRepository,
    NotificationsRepository,
    PaymentsRepository,
    PlaybackRepository,
    AnalyticsRepository,
    AnnouncementsRepository,
    AuditRepository,
    RecommendationsRepository,
    ShelvesRepository,
    TranscriptionRepository,
):
    """Facade repository composing all audiobook persistence concerns."""


__all__ = ["Repository", "_jsonable"]
