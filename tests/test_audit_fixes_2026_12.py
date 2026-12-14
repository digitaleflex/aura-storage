"""Regression tests for the 2026-12-12 audit fixes (H3, H4, H5)."""
import contextlib

import pytest

from api import public_ui
from api.usecases import object_commit
from api.usecases.access import PortalSettings, can_listen_full, portal_settings_from_store


# -- H4: console settings drive the access policy ---------------------------
def test_portal_settings_from_store_reads_console_values():
    policy = portal_settings_from_store(
        {"preview_seconds": "90", "grandfather_until": "2000000000", "book_of_month": "livre-x"},
        default_preview_seconds=60,
    )
    assert policy == PortalSettings(preview_seconds=90, book_of_month="livre-x",
                                    grandfather_until=2000000000)


def test_portal_settings_from_store_tolerates_missing_or_bad_values():
    policy = portal_settings_from_store({"preview_seconds": "abc", "grandfather_until": ""},
                                        default_preview_seconds=45)
    assert policy == PortalSettings(preview_seconds=45, book_of_month=None, grandfather_until=None)
    assert portal_settings_from_store(None).preview_seconds == 60


def test_grandfathering_from_store_grants_full_listening():
    policy = portal_settings_from_store({"grandfather_until": "2000000000"})
    book = {"access": "premium"}
    user = {"plan": "free"}
    assert can_listen_full(user, book, policy, 1_900_000_000, has_progress=True)
    assert not can_listen_full(user, book, policy, 1_900_000_000, has_progress=False)


# -- H5: author is escaped in the carousel accessible name ------------------
def test_carousel_escapes_author_in_aria_label():
    html = public_ui.carousel_shelf({
        "slug": "s", "label": "Sélection",
        "items": [{"id": "x", "title": "Titre", "author": 'A" onmouseover="x'}],
    })
    assert 'onmouseover="x' not in html
    assert "de A&quot; onmouseover=&quot;x" in html


# -- H3: a CAS conflict must not destroy the replacement intent -------------
class _ConflictRepo:
    """PostgreSQL-shaped fake: ``_run`` returns an int row count."""

    def __init__(self):
        self.deleted = []
        self.rolled_back = False
        self.target = {"id": "t", "status": "available", "object_key": "old", "version": 1,
                       "bucket": "b", "checksum_sha256": "a" * 64, "size_bytes": 5,
                       "content_type": "audio/mpeg", "revision_count": 0}
        self._pending = []

    @contextlib.contextmanager
    def _transaction(self):
        self._pending = []
        try:
            yield
        except Exception:
            self.rolled_back = True
            self._pending = []
            raise
        self.deleted.extend(self._pending)

    def _run(self, sql, params=()):
        if sql.startswith("DELETE"):
            self._pending.append(params[0])
            return 1
        return 0  # the target changed concurrently: no row matches the CAS

    def get_object(self, oid, space_id=None):
        return dict(self.target)

    def list_revisions(self, oid):
        return [{"id": "r1", "revision_number": 1, "storage_key": "old",
                 "checksum_sha256": "a" * 64, "size_bytes": 5}]


def test_replacement_conflict_keeps_the_intent():
    repo = _ConflictRepo()
    intent = {"id": "intent-1", "replace_target_id": "t", "space_id": "s",
              "bucket": "b", "object_key": "new"}
    with pytest.raises(object_commit.CommitError) as exc:
        object_commit.finalize_replacement_commit(
            repo, object(), intent, 5, "d" * 64, principal={"id": "u", "kind": "user"},
        )
    assert exc.value.status_code == 409
    assert repo.rolled_back
    assert repo.deleted == []
