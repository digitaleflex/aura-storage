"""Application services for the audiobook bounded context.

Split by concern while preserving ``AudiobookService`` as the single facade
used by the HTTP layer and tests.
"""
from __future__ import annotations

from .account import AccountService
from .admin_catalog import AdminCatalogService
from .audio_fingerprint import AudioFingerprintService
from .audio_quality import AudioQualityService
from .backfill import BackfillService
from .analytics import AnalyticsService
from .auth import AuthService
from .catalog import CatalogService
from .downloads import DownloadsService
from .entitlements import EntitlementsService
from .ingestion import IngestService
from .library import LibraryService
from .metadata import MetadataService
from .notes import NotesService
from .notifications import NotificationService
from .payments import PaymentsService
from .personal_collections import PersonalCollectionsService
from .playback import PlaybackService
from .recommendations import RecommendationsService
from .serialization import SerializationService
from .transcription import TranscriptionService


class AudiobookService(
    AuthService,
    AudioFingerprintService,
    AudioQualityService,
    BackfillService,
    CatalogService,
    DownloadsService,
    LibraryService,
    PlaybackService,
    EntitlementsService,
    IngestService,
    AccountService,
    PersonalCollectionsService,
    AdminCatalogService,
    AnalyticsService,
    MetadataService,
    NotesService,
    NotificationService,
    PaymentsService,
    RecommendationsService,
    SerializationService,
    TranscriptionService,
):
    """Facade service composing audiobook application use cases."""


__all__ = ["AudiobookService"]
