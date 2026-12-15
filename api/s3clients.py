"""S3 client singletons built from settings (M1).

Extracted from api.main so routes and services depend on this focused module
instead of lazily importing the composition root. api.main re-exports
``s3``, ``s3ops`` and ``s3probe`` for backward-compatible reads.
"""
from __future__ import annotations

from .config import settings
from .s3 import make_clients, make_probe_client

s3, s3ops = make_clients(
    settings.s3_endpoint, settings.s3_internal_endpoint,
    settings.s3_access_key, settings.s3_secret_key, settings.s3_region,
)
# Supervision only: answers within seconds when the storage is down.
s3probe = make_probe_client(
    settings.s3_internal_endpoint, settings.s3_access_key,
    settings.s3_secret_key, settings.s3_region,
)
