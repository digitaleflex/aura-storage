"""Health and network diagnostic routes extracted from api.main."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .authz import authorize
from .usecases.ops import (
    DIAG_CHUNK,  # noqa: F401
    DIAG_DEFAULT_DOWNLOAD,
    DIAG_MAX_BYTES,
    DiagPayloadTooLargeError,
    clamp_download_bytes,
    diag_random_stream as _diag_random_stream,
    live_status,
    measure_upload,
    ping_payload,
    ready_status,
)

router = APIRouter()

# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@router.get("/health/live")
def live():
    return live_status()


@router.get("/health/ready")
def ready():
    from .s3clients import s3ops

    ok, payload = ready_status(s3ops.list_buckets, now=time.time())
    if not ok:  # never leak backend details
        return JSONResponse(status_code=503, content=payload)
    return payload


# ---------------------------------------------------------------------------
# Diagnostic réseau (support)
# ---------------------------------------------------------------------------


@router.get("/api/v1/diag/ping")
def diag_ping(principal: dict = Depends(authorize(None))):
    """Aller-retour minimal : le client en déduit RTT et gigue."""
    return JSONResponse(ping_payload(), headers={"Cache-Control": "no-store"})


@router.get("/api/v1/diag/download")
def diag_download(
    count: int = Query(DIAG_DEFAULT_DOWNLOAD, alias="bytes", ge=0),
    principal: dict = Depends(authorize(None)),
):
    """Flux de `bytes` octets aléatoires (plafonné), pour mesurer la descente."""
    total = clamp_download_bytes(count)
    return StreamingResponse(
        _diag_random_stream(total),
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "Content-Encoding": "identity",
            "Content-Length": str(total),
        },
    )


@router.post("/api/v1/diag/upload")
async def diag_upload(request: Request, principal: dict = Depends(authorize(None))):
    """Consomme le corps en flux et renvoie le débit mesuré côté serveur.

    L'écart avec le débit vu par le navigateur dit s'il y a des octets perdus
    en route (transit, proxy) ou un simple bridage de l'uplink.
    """
    try:
        result = await measure_upload(request.stream(), max_bytes=DIAG_MAX_BYTES)
    except DiagPayloadTooLargeError:
        raise HTTPException(status_code=413, detail="payload too large")
    return JSONResponse(
        {
            "bytes": result.bytes,
            "duration_ms": result.duration_ms,
            "bytes_per_second": result.bytes_per_second,
        },
        headers={"Cache-Control": "no-store"},
    )
