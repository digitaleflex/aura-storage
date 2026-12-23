"""Service: AURA Mind notes and audio bookmarks."""
from __future__ import annotations

from uuid import UUID

from .. import auth
from ..errors import ConflictError, NotFoundError, ValidationError
from .base import BaseService

MAX_NOTES_PER_LISTENER = 2000
MAX_BOOKMARKS_PER_LISTENER = 5000

NOTE_UPDATABLE_FIELDS = ("position_ms", "chapter_id", "body", "tags")
BOOKMARK_UPDATABLE_FIELDS = ("position_ms", "chapter_id", "label")

# chapter_id may be cleared explicitly (null); the other fields are NOT NULL.
NULLABLE_UPDATE_FIELDS = ("chapter_id",)


def _filter_changes(changes: dict, allowed: tuple[str, ...]) -> dict:
    filtered: dict = {}
    for key, value in changes.items():
        if key not in allowed:
            continue
        if value is None and key not in NULLABLE_UPDATE_FIELDS:
            continue
        filtered[key] = value
    return filtered


class NotesService(BaseService):
    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _validate_edition(
        self,
        principal: auth.Principal,
        edition_id: UUID,
        *,
        request_id: str = "",
    ) -> None:
        """Require a positive access decision for the edition.

        Notes and bookmarks are private annotations of a book the listener can
        actually access. A missing edition, an unpublished one or one without
        active rights/entitlement all yield the same uniform 404 so the endpoint
        never reveals catalogue state the listener is not allowed to know.
        """
        if self.repo.get_edition(edition_id) is None:
            raise NotFoundError("edition not found", code="EDITION_NOT_FOUND")
        decision, _ = self.evaluate_access(
            principal, edition_id, action="stream", request_id=request_id
        )
        if not decision.allowed:
            raise NotFoundError("edition not found", code="EDITION_NOT_FOUND")

    def _validate_chapter(self, chapter_id: UUID | None, edition_id: UUID) -> None:
        if chapter_id is None:
            return
        if not self.repo.chapter_belongs_to_edition(chapter_id, edition_id):
            raise ValidationError(
                "chapter does not belong to this edition",
                code="CHAPTER_EDITION_MISMATCH",
            )

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    def create_note(
        self,
        principal: auth.Principal,
        *,
        edition_id: UUID,
        body: str,
        position_ms: int = 0,
        chapter_id: UUID | None = None,
        tags: list[str] | None = None,
        request_id: str = "",
    ) -> dict:
        self._validate_edition(principal, edition_id, request_id=request_id)
        self._validate_chapter(chapter_id, edition_id)
        note = self.repo.create_note(
            principal.listener_id,
            edition_id=edition_id,
            body=body,
            position_ms=position_ms,
            chapter_id=chapter_id,
            tags=tags,
            max_active=MAX_NOTES_PER_LISTENER,
        )
        if note is None:
            raise ConflictError("note limit reached", code="NOTE_LIMIT_REACHED")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="note.created",
            target_type="listening_note",
            target_id=str(note["id"]),
            outcome="success",
            request_id=request_id,
        )
        return note

    def list_notes(
        self,
        principal: auth.Principal,
        *,
        edition_id: UUID | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        return self.repo.list_notes(
            principal.listener_id,
            edition_id=edition_id,
            query=query,
            limit=limit,
            offset=offset,
        )

    def get_note(self, principal: auth.Principal, note_id: UUID) -> dict:
        note = self.repo.get_note(principal.listener_id, note_id)
        if note is None:
            # INV-01 / BR-USR-12: another listener's note is indistinguishable
            # from a missing one.
            raise NotFoundError("note not found", code="NOTE_NOT_FOUND")
        return note

    def update_note(
        self,
        principal: auth.Principal,
        note_id: UUID,
        *,
        changes: dict,
        request_id: str = "",
    ) -> dict:
        current = self.get_note(principal, note_id)
        filtered = _filter_changes(changes, NOTE_UPDATABLE_FIELDS)
        if not filtered:
            # An empty PATCH changes nothing and must not produce an audit
            # entry pretending that the note was updated.
            return current
        if "chapter_id" in filtered:
            self._validate_chapter(filtered["chapter_id"], current["edition_id"])
        note = self.repo.update_note(
            principal.listener_id, note_id, filtered
        )
        if note is None:
            raise NotFoundError("note not found", code="NOTE_NOT_FOUND")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="note.updated",
            target_type="listening_note",
            target_id=str(note_id),
            outcome="success",
            request_id=request_id,
        )
        return note

    def delete_note(
        self, principal: auth.Principal, note_id: UUID, *, request_id: str = ""
    ) -> None:
        deleted = self.repo.delete_note(principal.listener_id, note_id)
        if not deleted:
            raise NotFoundError("note not found", code="NOTE_NOT_FOUND")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="note.deleted",
            target_type="listening_note",
            target_id=str(note_id),
            outcome="success",
            request_id=request_id,
        )

    # ------------------------------------------------------------------
    # Bookmarks
    # ------------------------------------------------------------------
    def create_bookmark(
        self,
        principal: auth.Principal,
        *,
        edition_id: UUID,
        position_ms: int,
        chapter_id: UUID | None = None,
        label: str = "",
        request_id: str = "",
    ) -> dict:
        self._validate_edition(principal, edition_id, request_id=request_id)
        self._validate_chapter(chapter_id, edition_id)
        bookmark = self.repo.create_bookmark(
            principal.listener_id,
            edition_id=edition_id,
            position_ms=position_ms,
            chapter_id=chapter_id,
            label=label,
            max_active=MAX_BOOKMARKS_PER_LISTENER,
        )
        if bookmark is None:
            raise ConflictError("bookmark limit reached", code="BOOKMARK_LIMIT_REACHED")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="bookmark.created",
            target_type="listening_bookmark",
            target_id=str(bookmark["id"]),
            outcome="success",
            request_id=request_id,
        )
        return bookmark

    def list_bookmarks(
        self,
        principal: auth.Principal,
        *,
        edition_id: UUID | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        return self.repo.list_bookmarks(
            principal.listener_id,
            edition_id=edition_id,
            query=query,
            limit=limit,
            offset=offset,
        )

    def get_bookmark(self, principal: auth.Principal, bookmark_id: UUID) -> dict:
        bookmark = self.repo.get_bookmark(principal.listener_id, bookmark_id)
        if bookmark is None:
            raise NotFoundError("bookmark not found", code="BOOKMARK_NOT_FOUND")
        return bookmark

    def update_bookmark(
        self,
        principal: auth.Principal,
        bookmark_id: UUID,
        *,
        changes: dict,
        request_id: str = "",
    ) -> dict:
        current = self.get_bookmark(principal, bookmark_id)
        filtered = _filter_changes(changes, BOOKMARK_UPDATABLE_FIELDS)
        if not filtered:
            return current
        if "chapter_id" in filtered:
            self._validate_chapter(filtered["chapter_id"], current["edition_id"])
        bookmark = self.repo.update_bookmark(
            principal.listener_id, bookmark_id, filtered
        )
        if bookmark is None:
            raise NotFoundError("bookmark not found", code="BOOKMARK_NOT_FOUND")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="bookmark.updated",
            target_type="listening_bookmark",
            target_id=str(bookmark_id),
            outcome="success",
            request_id=request_id,
        )
        return bookmark

    def delete_bookmark(
        self, principal: auth.Principal, bookmark_id: UUID, *, request_id: str = ""
    ) -> None:
        deleted = self.repo.delete_bookmark(principal.listener_id, bookmark_id)
        if not deleted:
            raise NotFoundError("bookmark not found", code="BOOKMARK_NOT_FOUND")
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="bookmark.deleted",
            target_type="listening_bookmark",
            target_id=str(bookmark_id),
            outcome="success",
            request_id=request_id,
        )
