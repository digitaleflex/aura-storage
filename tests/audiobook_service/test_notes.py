"""AURA Mind notes and bookmarks: validation, ownership and isolation."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from audiobook.schemas import BookmarkIn, NoteIn, NoteUpdateIn

EDITION_ID = "11111111-1111-4111-8111-111111111111"


# ----------------------------------------------------------------------
# Pure schema tests (no PostgreSQL required)
# ----------------------------------------------------------------------
def test_note_tags_are_trimmed_deduplicated_and_bounded():
    note = NoteIn(
        edition_id=EDITION_ID,
        body="  Une idée  ",
        tags=["  idée ", "idée", "", "citation"],
    )
    assert note.tags == ["idée", "citation"]


def test_note_rejects_blank_body():
    with pytest.raises(ValidationError):
        NoteIn(edition_id=EDITION_ID, body="   ")


def test_note_rejects_too_long_body():
    with pytest.raises(ValidationError):
        NoteIn(edition_id=EDITION_ID, body="x" * 10_001)


def test_note_rejects_too_many_tags():
    with pytest.raises(ValidationError):
        NoteIn(edition_id=EDITION_ID, body="ok", tags=[f"t{i}" for i in range(11)])


def test_note_rejects_overlong_tag():
    with pytest.raises(ValidationError):
        NoteIn(edition_id=EDITION_ID, body="ok", tags=["x" * 41])


def test_note_update_normalizes_tags_and_allows_empty_patch():
    assert NoteUpdateIn().model_dump(exclude_unset=True) == {}
    assert NoteUpdateIn(tags=[" a ", "a"]).tags == ["a"]


def test_bookmark_rejects_negative_position():
    with pytest.raises(ValidationError):
        BookmarkIn(edition_id=EDITION_ID, position_ms=-1)


# ----------------------------------------------------------------------
# API tests (require AUDIOBOOK_TEST_DSN)
# ----------------------------------------------------------------------
def _note(client, listener, seeded, **overrides):
    payload = {
        "edition_id": seeded["edition_id"],
        "position_ms": 1200,
        "body": "Le silence n'est pas l'absence de bruit.",
        "tags": ["citation"],
    }
    payload.update(overrides)
    return client.post("/api/v1/me/notes", headers=listener["headers"], json=payload)


def _second_listener(client):
    response = client.post(
        "/api/v1/auth/dev-login",
        json={"email": "other-listener@example.test", "display_name": "Other"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return {"headers": {"Authorization": f"Bearer {body['token']}"}}


def test_notes_crud_search_and_pagination(client, seeded, listener):
    created = _note(client, listener, seeded)
    assert created.status_code == 201, created.text
    note_id = created.json()["id"]

    listed = client.get("/api/v1/me/notes", headers=listener["headers"])
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [n["id"] for n in items] == [note_id]
    assert items[0]["edition_title"] == "Les Voix de la Nuit"

    filtered = client.get(
        "/api/v1/me/notes",
        headers=listener["headers"],
        params={"edition_id": seeded["edition_id"]},
    )
    assert len(filtered.json()["items"]) == 1

    found = client.get(
        "/api/v1/me/notes", headers=listener["headers"], params={"q": "silence"}
    )
    assert len(found.json()["items"]) == 1
    missing = client.get(
        "/api/v1/me/notes", headers=listener["headers"], params={"q": "introuvable"}
    )
    assert missing.json()["items"] == []

    updated = client.patch(
        f"/api/v1/me/notes/{note_id}",
        headers=listener["headers"],
        json={"body": "Note corrigée", "tags": ["idée"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["body"] == "Note corrigée"

    fetched = client.get(f"/api/v1/me/notes/{note_id}", headers=listener["headers"])
    assert fetched.json()["tags"] == ["idée"]

    deleted = client.delete(f"/api/v1/me/notes/{note_id}", headers=listener["headers"])
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/me/notes/{note_id}", headers=listener["headers"]).status_code == 404
    assert client.get("/api/v1/me/notes", headers=listener["headers"]).json()["items"] == []


def test_notes_are_isolated_per_listener(client, seeded, listener):
    note_id = _note(client, listener, seeded).json()["id"]
    other = _second_listener(client)

    assert client.get("/api/v1/me/notes", headers=other["headers"]).json()["items"] == []
    assert client.get(f"/api/v1/me/notes/{note_id}", headers=other["headers"]).status_code == 404
    assert (
        client.patch(
            f"/api/v1/me/notes/{note_id}",
            headers=other["headers"],
            json={"body": "hijack"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/me/notes/{note_id}", headers=other["headers"]).status_code == 404

    # The owner still sees the untouched note.
    assert client.get(f"/api/v1/me/notes/{note_id}", headers=listener["headers"]).json()["body"] == (
        "Le silence n'est pas l'absence de bruit."
    )


def test_note_rejects_unknown_edition(client, listener):
    response = client.post(
        "/api/v1/me/notes",
        headers=listener["headers"],
        json={
            "edition_id": "99999999-9999-4999-8999-999999999999",
            "body": "orpheline",
        },
    )
    assert response.status_code == 404


def test_note_requires_authentication(client):
    assert client.get("/api/v1/me/notes").status_code == 401


def test_bookmarks_crud_and_isolation(client, seeded, listener):
    created = client.post(
        "/api/v1/me/bookmarks",
        headers=listener["headers"],
        json={
            "edition_id": seeded["edition_id"],
            "position_ms": 60_000,
            "label": "Passage clé",
        },
    )
    assert created.status_code == 201, created.text
    bookmark_id = created.json()["id"]

    listed = client.get("/api/v1/me/bookmarks", headers=listener["headers"]).json()
    assert [b["id"] for b in listed["items"]] == [bookmark_id]

    updated = client.patch(
        f"/api/v1/me/bookmarks/{bookmark_id}",
        headers=listener["headers"],
        json={"label": "Renommé", "position_ms": 61_000},
    )
    assert updated.status_code == 200
    assert updated.json()["label"] == "Renommé"

    other = _second_listener(client)
    assert client.get("/api/v1/me/bookmarks", headers=other["headers"]).json()["items"] == []
    assert client.get(f"/api/v1/me/bookmarks/{bookmark_id}", headers=other["headers"]).status_code == 404
    assert client.delete(f"/api/v1/me/bookmarks/{bookmark_id}", headers=other["headers"]).status_code == 404

    assert client.delete(f"/api/v1/me/bookmarks/{bookmark_id}", headers=listener["headers"]).status_code == 200
    assert client.get("/api/v1/me/bookmarks", headers=listener["headers"]).json()["items"] == []
