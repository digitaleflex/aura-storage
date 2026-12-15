"""HTTP boundary for identifier validation.

``api.ids`` stays pure (no FastAPI): :func:`api.ids.require_canonical`
raises :class:`api.ids.InvalidIdError`. This adapter translates that error
into the HTTP 422 response the routes have always returned, so route modules
share one ``canonical_id`` instead of copying the same check.
"""
from fastapi import HTTPException

from . import ids


def canonical_id(value: str, field: str) -> str:
    """Return ``value`` as a canonical UUID v4, or raise HTTP 422."""
    try:
        return ids.require_canonical(value, field)
    except ids.InvalidIdError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None
