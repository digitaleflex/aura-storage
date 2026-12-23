"""Environment-driven configuration for the audiobook service.

No secret is hard-coded. The service is intentionally separate from AURA:
it has its own DSN, its own schema and its own session cookies. AURA is reached
only through :class:`audiobook.storage.StoragePort`.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

_SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_HHMM_RE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


class ConfigError(RuntimeError):
    """Raised when the process cannot start with the current environment."""


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    return default if value is None else value


def _int(name: str, default: int) -> int:
    raw = _env(name, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc


def _bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "").strip().lower()
    if not raw:
        return default
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean")


def _float(name: str, default: float) -> float:
    raw = _env(name, "")
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings.

    Tests construct this directly; production uses :meth:`from_env`.
    """

    dsn: str
    schema: str = "audiobook"
    public_base_url: str = "http://localhost:8080"
    post_login_redirect: str = "/"
    google_client_id: str = ""
    google_client_secret: str = ""
    session_ttl_seconds: int = 60 * 60 * 24 * 30
    oauth_cookie_ttl_seconds: int = 600
    access_decision_ttl_seconds: int = 60
    playback_lease_seconds: int = 120
    heartbeat_timeout_seconds: int = 90
    max_devices_per_listener: int = 3
    max_simultaneous_playback_sessions: int = 2
    deletion_grace_days: int = 30
    dev_auth: bool = False
    admin_token: str = ""
    admin_break_glass_token: str = ""
    aura_api_base_url: str = ""
    aura_service_token: str = ""
    aura_public_url: str = ""
    aura_sso_secret: str = ""
    aura_subscription_sync_secret: str = ""
    aura_intent_ttl_seconds: int = 900
    metadata_cache_ttl_seconds: int = 300
    metadata_provider_timeout_seconds: int = 5
    metadata_itunes_country: str = "FR"
    google_books_api_key: str = ""
    kkiapay_public_key: str = ""
    kkiapay_private_key: str = ""
    kkiapay_secret_key: str = ""
    kkiapay_webhook_secret: str = ""
    kkiapay_sandbox: bool = True
    kkiapay_base_url: str = ""
    kkiapay_callback_url: str = ""
    kkiapay_timeout_seconds: int = 10
    payment_order_ttl_seconds: int = 1800
    ingest_staging_dir: str = ""
    ingest_max_bytes: int = 5_368_709_120
    ingest_av_command: str = ""
    ingest_ffprobe_command: str = ""
    ingest_timeout_seconds: int = 30
    ingest_retry_delay_seconds: int = 60
    ingest_retry_max_attempts: int = 5
    ingest_stale_import_seconds: int = 600
    fpcalc_command: str = "fpcalc"
    fingerprint_window_seconds: int = 120
    transcribe_enabled: bool = False
    transcribe_model: str = "small"
    transcribe_device: str = "cpu"
    transcribe_compute_type: str = "int8"
    transcribe_cpu_threads: int = 1
    transcribe_realtime_factor: float = 0.5
    transcribe_window_start: str = ""
    transcribe_window_end: str = ""
    transcribe_max_attempts: int = 3
    cookie_name: str = "audiobook_session"
    csrf_cookie_name: str = "audiobook_csrf"
    oauth_cookie_name: str = "audiobook_oauth"
    cookie_secure: bool = True
    cookie_domain: str = ""
    cors_origins: tuple[str, ...] = field(default_factory=tuple)
    policy_version: str = "lot1-2026-11"
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if not self.dsn:
            raise ConfigError("AUDIOBOOK_DSN is required")
        if not _SCHEMA_RE.fullmatch(self.schema):
            raise ConfigError(
                "AUDIOBOOK_SCHEMA must match [a-z_][a-z0-9_]{0,62}"
            )
        if self.session_ttl_seconds <= 0:
            raise ConfigError("session TTL must be positive")
        if self.playback_lease_seconds <= 0:
            raise ConfigError("playback lease must be positive")
        if self.access_decision_ttl_seconds <= 0:
            raise ConfigError("access decision TTL must be positive")
        if self.max_devices_per_listener <= 0:
            raise ConfigError("max_devices_per_listener must be positive")
        if self.max_simultaneous_playback_sessions <= 0:
            raise ConfigError("max_simultaneous_playback_sessions must be positive")
        if self.deletion_grace_days < 0:
            raise ConfigError("deletion_grace_days must be non-negative")
        if self.metadata_cache_ttl_seconds < 0:
            raise ConfigError("metadata cache TTL must not be negative")
        if self.metadata_provider_timeout_seconds <= 0:
            raise ConfigError("metadata provider timeout must be positive")
        if self.ingest_max_bytes <= 0:
            raise ConfigError("ingest max bytes must be positive")
        if self.ingest_timeout_seconds <= 0:
            raise ConfigError("ingest timeout must be positive")
        if self.ingest_retry_delay_seconds < 0:
            raise ConfigError("ingest retry delay must not be negative")
        if self.ingest_retry_max_attempts < 1:
            raise ConfigError("ingest retry max attempts must be positive")
        if self.ingest_stale_import_seconds <= 0:
            raise ConfigError("stale import timeout must be positive")
        if not str(self.transcribe_model).strip():
            raise ConfigError("AURA_TRANSCRIBE_MODEL must not be empty")
        if self.transcribe_cpu_threads < 1:
            raise ConfigError("AURA_TRANSCRIBE_CPU_THREADS must be at least 1")
        if self.transcribe_realtime_factor <= 0:
            raise ConfigError("AURA_TRANSCRIBE_REALTIME_FACTOR must be positive")
        if self.transcribe_max_attempts < 1:
            raise ConfigError("AURA_TRANSCRIBE_MAX_ATTEMPTS must be positive")
        if bool(self.transcribe_window_start) != bool(self.transcribe_window_end):
            raise ConfigError(
                "AURA_TRANSCRIBE_WINDOW_START and AURA_TRANSCRIBE_WINDOW_END "
                "must be set together"
            )
        for bound in (self.transcribe_window_start, self.transcribe_window_end):
            if bound and not _HHMM_RE.fullmatch(bound):
                raise ConfigError(
                    "transcription window bounds must use HH:MM (24-hour)"
                )
        if self.kkiapay_timeout_seconds <= 0:
            raise ConfigError("KKiaPay timeout must be positive")
        if self.payment_order_ttl_seconds <= 0:
            raise ConfigError("payment order TTL must be positive")
        supplied = [
            bool(self.kkiapay_public_key),
            bool(self.kkiapay_private_key),
            bool(self.kkiapay_secret_key),
        ]
        if any(supplied) and not all(supplied):
            raise ConfigError(
                "KKIAPAY_PUBLIC_KEY, KKIAPAY_PRIVATE_KEY and KKIAPAY_SECRET_KEY "
                "must be configured together"
            )
        if self.cookie_secure and urlparse(self.public_base_url).scheme != "https":
            # Never silently insecure: a secure session cookie on an HTTP base
            # URL means sign-in can never work. Local development must opt out
            # explicitly with AUDIOBOOK_COOKIE_SECURE=0.
            raise ConfigError(
                "COOKIE_SECURE=1 requires an https AUDIOBOOK_PUBLIC_BASE_URL; "
                "set AUDIOBOOK_COOKIE_SECURE=0 for local HTTP development"
            )

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def kkiapay_configured(self) -> bool:
        return bool(
            self.kkiapay_public_key
            and self.kkiapay_private_key
            and self.kkiapay_secret_key
        )

    @property
    def sso_configured(self) -> bool:
        return bool(
            self.aura_public_url and self.aura_sso_secret and self.aura_api_base_url
        )

    @property
    def sso_redirect_uri(self) -> str:
        return f"{self.public_base_url.rstrip('/')}/api/v1/auth/sso/callback"

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.public_base_url.rstrip('/')}/api/v1/auth/google/callback"

    @classmethod
    def from_env(cls) -> Settings:
        origins = tuple(
            origin.strip()
            for origin in _env("AUDIOBOOK_CORS_ORIGINS").split(",")
            if origin.strip()
        )
        return cls(
            dsn=_env("AUDIOBOOK_DSN"),
            schema=_env("AUDIOBOOK_SCHEMA", "audiobook"),
            public_base_url=_env(
                "AUDIOBOOK_PUBLIC_BASE_URL", "http://localhost:8080"
            ).rstrip("/"),
            post_login_redirect=_env("AUDIOBOOK_POST_LOGIN_REDIRECT", "/"),
            google_client_id=_env("GOOGLE_CLIENT_ID"),
            google_client_secret=_env("GOOGLE_CLIENT_SECRET"),
            session_ttl_seconds=_int(
                "AUDIOBOOK_SESSION_TTL_SECONDS", 60 * 60 * 24 * 30
            ),
            oauth_cookie_ttl_seconds=_int(
                "AUDIOBOOK_OAUTH_COOKIE_TTL_SECONDS", 600
            ),
            access_decision_ttl_seconds=_int(
                "AUDIOBOOK_ACCESS_DECISION_TTL_SECONDS", 60
            ),
            playback_lease_seconds=_int(
                "AUDIOBOOK_PLAYBACK_LEASE_SECONDS", 120
            ),
            heartbeat_timeout_seconds=_int(
                "AUDIOBOOK_HEARTBEAT_TIMEOUT_SECONDS", 90
            ),
            max_devices_per_listener=_int("AUDIOBOOK_MAX_DEVICES", 3),
            max_simultaneous_playback_sessions=_int(
                "AUDIOBOOK_MAX_SIMULTANEOUS_SESSIONS", 2
            ),
            deletion_grace_days=_int("AUDIOBOOK_DELETION_GRACE_DAYS", 30),
            dev_auth=_bool("AUDIOBOOK_DEV_AUTH", False),
            admin_token=_env("AUDIOBOOK_ADMIN_TOKEN"),
            admin_break_glass_token=_env("AUDIOBOOK_ADMIN_BREAK_GLASS_TOKEN"),
            aura_api_base_url=_env("AURA_API_BASE_URL").rstrip("/"),
            aura_service_token=_env("AURA_SERVICE_TOKEN"),
            aura_public_url=_env("AURA_PUBLIC_URL").rstrip("/"),
            aura_sso_secret=_env("AURA_SSO_SECRET"),
            aura_subscription_sync_secret=_env("AURA_SUBSCRIPTION_SYNC_SECRET"),
            aura_intent_ttl_seconds=_int("AUDIOBOOK_AURA_INTENT_TTL_SECONDS", 900),
            metadata_cache_ttl_seconds=_int("AUDIOBOOK_METADATA_CACHE_TTL_SECONDS", 300),
            metadata_provider_timeout_seconds=_int(
                "AUDIOBOOK_METADATA_TIMEOUT_SECONDS", 5
            ),
            metadata_itunes_country=_env("AUDIOBOOK_METADATA_ITUNES_COUNTRY", "FR"),
            google_books_api_key=_env("AURA_GOOGLE_BOOKS_API_KEY").strip(),
            kkiapay_public_key=_env("KKIAPAY_PUBLIC_KEY").strip(),
            kkiapay_private_key=_env("KKIAPAY_PRIVATE_KEY").strip(),
            kkiapay_secret_key=_env("KKIAPAY_SECRET_KEY").strip(),
            kkiapay_webhook_secret=_env("KKIAPAY_WEBHOOK_SECRET").strip(),
            kkiapay_sandbox=_bool("KKIAPAY_SANDBOX", True),
            kkiapay_base_url=_env("KKIAPAY_API_BASE_URL").rstrip("/"),
            kkiapay_callback_url=_env("KKIAPAY_CALLBACK_URL").strip(),
            kkiapay_timeout_seconds=_int("KKIAPAY_TIMEOUT_SECONDS", 10),
            payment_order_ttl_seconds=_int("AUDIOBOOK_PAYMENT_ORDER_TTL_SECONDS", 1800),
            ingest_staging_dir=_env("AUDIOBOOK_INGEST_STAGING_DIR").strip(),
            ingest_max_bytes=_int("AUDIOBOOK_INGEST_MAX_BYTES", 5_368_709_120),
            ingest_av_command=_env("AUDIOBOOK_INGEST_AV_CMD"),
            ingest_ffprobe_command=_env("AUDIOBOOK_INGEST_FFPROBE_CMD"),
            ingest_timeout_seconds=_int("AUDIOBOOK_INGEST_TIMEOUT_SECONDS", 30),
            ingest_retry_delay_seconds=_int(
                "AUDIOBOOK_INGEST_RETRY_DELAY_SECONDS", 60
            ),
            ingest_retry_max_attempts=_int(
                "AUDIOBOOK_INGEST_RETRY_MAX_ATTEMPTS", 5
            ),
            ingest_stale_import_seconds=_int(
                "AUDIOBOOK_INGEST_STALE_IMPORT_SECONDS", 600
            ),
            fpcalc_command=_env("AUDIOBOOK_FPCALC_CMD", "fpcalc").strip() or "fpcalc",
            fingerprint_window_seconds=_int("AUDIOBOOK_FINGERPRINT_WINDOW_SECONDS", 120),
            transcribe_enabled=_bool("AURA_TRANSCRIBE", False),
            transcribe_model=_env("AURA_TRANSCRIBE_MODEL", "small").strip(),
            transcribe_device=_env("AURA_TRANSCRIBE_DEVICE", "cpu").strip(),
            transcribe_compute_type=_env(
                "AURA_TRANSCRIBE_COMPUTE_TYPE", "int8"
            ).strip(),
            transcribe_cpu_threads=_int("AURA_TRANSCRIBE_CPU_THREADS", 1),
            transcribe_realtime_factor=_float(
                "AURA_TRANSCRIBE_REALTIME_FACTOR", 0.5
            ),
            transcribe_window_start=_env(
                "AURA_TRANSCRIBE_WINDOW_START", ""
            ).strip(),
            transcribe_window_end=_env("AURA_TRANSCRIBE_WINDOW_END", "").strip(),
            transcribe_max_attempts=_int("AURA_TRANSCRIBE_MAX_ATTEMPTS", 3),
            cookie_name=_env("AUDIOBOOK_COOKIE_NAME", "audiobook_session"),
            csrf_cookie_name=_env(
                "AUDIOBOOK_CSRF_COOKIE_NAME", "audiobook_csrf"
            ),
            oauth_cookie_name=_env(
                "AUDIOBOOK_OAUTH_COOKIE_NAME", "audiobook_oauth"
            ),
            cookie_secure=_bool("AUDIOBOOK_COOKIE_SECURE", True),
            cookie_domain=_env("AUDIOBOOK_COOKIE_DOMAIN"),
            cors_origins=origins,
            policy_version=_env("AUDIOBOOK_POLICY_VERSION", "lot1-2026-11"),
            log_level=_env("AUDIOBOOK_LOG_LEVEL", "INFO").upper(),
        )
