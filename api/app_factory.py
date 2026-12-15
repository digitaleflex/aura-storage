"""FastAPI application factory (#338).

Keeps app construction in one place so route modules can be registered
explicitly later. `api.main:app` remains the compatibility entrypoint.
"""
from __future__ import annotations

import time

from fastapi import FastAPI

# App metadata + process boot instant (M1): api.main builds the app through
# create_app() and supervision routes read these instead of importing main.
APP_VERSION = "0.2.0"
BOOT_TIME = int(time.time())


def create_app() -> FastAPI:
    # FastAPI 0.165+ enables native OTel telemetry by default. CI runners may
    # have an opentelemetry-api/sdk combination incompatible with FastAPI's
    # get_logger() call signature, which crashes every request before it
    # reaches app code. AURA does not configure OTel; disable until we opt in
    # explicitly with a pinned, tested otel stack.
    return FastAPI(
        title="AURA Management API",
        version=APP_VERSION,
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
