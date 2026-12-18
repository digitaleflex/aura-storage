"""Cover-curation use-cases for admin routes (#349).

Keeps cover review/search/apply orchestration testable without FastAPI while
routes handle transport, authentication, HTTP mapping, and audit.
"""
from __future__ import annotations

import base64
import binascii
import logging
import re
import struct
import time
from collections.abc import Callable

log = logging.getLogger("uvicorn.error")

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# The request schema caps image_png at 4_500_000 base64 characters (see
# api/schemas/maintenance.py); this is the tighter limit on decoded bytes.
MAX_GENERATED_PNG_BYTES = 3_000_000
# A small compressed PNG can declare huge dimensions (decompression bomb):
# bound the pixels before ffmpeg/Pillow ever decodes them.
MAX_GENERATED_PNG_DIMENSION = 4096
MAX_GENERATED_PNG_PIXELS = 16_000_000


class CoverObjectNotFoundError(LookupError):
    """The target catalogue object was not found in scope."""


class CoverBookNotFoundError(LookupError):
    """The book is not present in the cover review."""


class CoverValidationError(ValueError):
    """The cover operation request is invalid."""


def _default_split_audio_name(display_name: str) -> tuple[str, str]:
    from ..main import _split_audio_name

    return _split_audio_name(display_name)


def list_cover_candidates(repo) -> dict:
    """Return the public cover review enriched with emblematic flags."""
    from .. import cover_review as cr

    review = cr.public_review(cr.read_review())
    for book in review["books"]:
        obj = repo.get_object_unscoped(str(book.get("object_id") or ""))
        book["emblematic_cover"] = bool(obj and obj["emblematic_cover"])
    return review


def set_emblematic_cover(
    repo, oid: str, *, space_id: str, owner_id: str | None, emblematic: bool,
) -> dict:
    """Set the editorial emblematic-cover flag for a catalogue object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise CoverObjectNotFoundError("object not found")
    repo.set_object_emblematic(oid, bool(emblematic))
    return {"id": oid, "emblematic_cover": bool(emblematic)}


def select_cover(object_id: str, candidate_url: str | None) -> dict:
    """Record or clear one operator cover decision."""
    from .. import cover_review as cr

    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        try:
            book = cr.select_cover(review, object_id, candidate_url)
        except LookupError as exc:
            raise CoverBookNotFoundError("book not in review") from exc
        except ValueError as exc:
            raise CoverValidationError(str(exc)) from exc
        cr.write_review(review, path)
    return cr.public_review({"books": [book]})["books"][0]


def search_cover(
    object_id: str,
    isbn: str | None,
    limit: int,
    *,
    split_audio_name: Callable[[str], tuple[str, str]] = _default_split_audio_name,
) -> dict:
    """Search external cover candidates for a review book."""
    from .. import cover_enrichment as ce
    from .. import cover_review as cr

    isbn = (isbn or "").strip()
    if isbn and not re.fullmatch(r"[0-9Xx\- ]{8,20}", isbn):
        raise CoverValidationError("invalid ISBN")

    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        book = cr.find_book(review, object_id)
        if book is None:
            raise CoverBookNotFoundError("book not in review")

        title, author = split_audio_name(
            str(book.get("display_name") or book.get("title") or "")
        )
        found = ce.search_candidates(title, author, isbn, limit)
        chosen_url = book.get("chosen_url")
        if chosen_url and not any(candidate.get("url") == chosen_url for candidate in found):
            previous = next(
                (candidate for candidate in (book.get("candidates") or [])
                 if candidate.get("url") == chosen_url),
                None,
            )
            if previous:
                found.append(previous)
        merged = []
        seen_urls = set()
        for candidate in found + list(book.get("candidates") or []):
            url = candidate.get("url")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            merged.append(candidate)
        book["candidates"] = merged
        book["last_search_at"] = int(time.time())
        book["search_isbn"] = isbn or None
        book["search_title"] = title
        book["search_author"] = author
        cr.write_review(review, path)
        updated = cr.public_review({"books": [book]})["books"][0]
    return updated


def _decode_generated_png(image_png: str) -> bytes:
    raw = (image_png or "").strip()
    if raw.startswith("data:"):
        header, separator, raw = raw.partition(",")
        if (not separator or not header.lower().startswith("data:image/png")
                or not header.rstrip().endswith(";base64")):
            raise CoverValidationError("invalid generated cover image")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CoverValidationError("invalid generated cover image") from exc
    if not data or len(data) > MAX_GENERATED_PNG_BYTES or not data.startswith(PNG_SIGNATURE):
        raise CoverValidationError("invalid generated cover image")
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise CoverValidationError("invalid generated cover image")
    width, height = struct.unpack(">II", data[16:24])
    if (
        width == 0 or height == 0
        or width > MAX_GENERATED_PNG_DIMENSION
        or height > MAX_GENERATED_PNG_DIMENSION
        or width * height > MAX_GENERATED_PNG_PIXELS
    ):
        raise CoverValidationError("generated cover image is too large")
    return data


def publish_generated_cover(object_id: str, image_png: str, template_id: str | None = None) -> dict:
    """Publish an operator-rendered typographic cover through the cover pipeline.

    The browser renders the PNG locally (no external artwork is fetched); the
    server reuses the same resize/store/link steps as a selected candidate.
    """
    from .. import cover_enrichment as ce
    from .. import cover_review as cr

    png = _decode_generated_png(image_png)
    path = cr.review_path()

    # Validate under the lock, but keep only this short read inside it.
    with cr.review_lock(path):
        try:
            review = cr.read_review(path, strict=True)
        except FileNotFoundError as exc:
            raise CoverBookNotFoundError("book not in review") from exc
        except ValueError as exc:
            raise CoverValidationError(str(exc)) from exc
        if cr.find_book(review, object_id) is None:
            raise CoverBookNotFoundError("book not in review")

    # Resize, upload and catalogue-link outside the lock: they are slow and do
    # not touch the review file.
    obj = ce.find_object(object_id)
    if obj is None:
        raise CoverObjectNotFoundError("object not found")
    jpeg = ce.resize_image(png)
    if not jpeg:
        raise CoverValidationError("unreadable generated cover image")
    try:
        key = ce.publish_cover(obj, jpeg, ce.s3_client(), apply=True)
    except Exception as exc:
        # Keep the HTTP mapping stable (the admin UI shows a 400), but never
        # lose the real cause: an S3 or database fault is not a bad request.
        log.exception("generated cover publication failed for object %s", object_id)
        raise CoverValidationError("generated cover publication failed") from exc

    # Reacquire the lock and re-read: the review may have changed meanwhile.
    with cr.review_lock(path):
        try:
            review = cr.read_review(path, strict=True)
        except FileNotFoundError as exc:
            raise CoverBookNotFoundError("book not in review") from exc
        except ValueError as exc:
            raise CoverValidationError(str(exc)) from exc
        book = cr.find_book(review, object_id)
        if book is None:
            raise CoverBookNotFoundError("book not in review")
        book["status"] = "applied"
        book["cover_key"] = key
        book["chosen_provider"] = "studio"
        # A studio cover has no candidate URL: keep the review honest.
        book["chosen_url"] = None
        book["chosen_candidate"] = None
        book["generated_template"] = (template_id or "").strip() or None
        book["applied_at"] = int(time.time())
        book.pop("error", None)
        cr.write_review(review, path)
        published = cr.public_review({"books": [book]})["books"][0]
    return {"book": published, "cover_key": key}


def apply_covers(*, dry_run: bool, limit: int, confirm: bool) -> dict:
    """Publish selected cover candidates as a bounded, resumable batch."""
    from .. import cover_review as cr

    if not confirm:
        raise CoverValidationError("confirm must be true")
    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        out = cr.apply_selected(review, dry_run=dry_run, limit=limit)
        if not dry_run:
            cr.write_review(review, path)
    return out
