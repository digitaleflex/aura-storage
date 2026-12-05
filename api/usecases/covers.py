"""Cover-curation use-cases for admin routes (#349).

Keeps cover review/search/apply orchestration testable without FastAPI while
routes handle transport, authentication, HTTP mapping, and audit.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable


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
