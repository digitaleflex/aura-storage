from __future__ import annotations

import random
import uuid

from audiobook.audio_fingerprint import encode_fingerprint


def _reencode(values: list[int], rng: random.Random, bit_error_rate: float = 0.08) -> list[int]:
    result = []
    for value in values:
        flipped = value
        for bit in range(32):
            if rng.random() < bit_error_rate:
                flipped ^= 1 << bit
        result.append(flipped & 0xFFFFFFFF)
    return result


def _random_windows(rng: random.Random, length: int = 323) -> dict[str, list[int]]:
    return {name: [rng.getrandbits(32) for _ in range(length)] for name in ("start", "middle", "end")}


def _store(repo, asset: dict, windows: dict[str, list[int]]) -> None:
    repo.replace_audio_fingerprints(
        asset["id"],
        {name: encode_fingerprint(values) for name, values in windows.items()},
        duration_ms=asset["duration_ms"],
        value_counts={name: len(values) for name, values in windows.items()},
    )


def _asset(repo, *, duration_ms: int) -> dict:
    return repo.create_asset(
        storage_object_id=f"obj-{uuid.uuid4().hex}",
        kind="source",
        content_type="audio/mpeg",
        size_bytes=1024,
        checksum_sha256=uuid.uuid4().hex,
        duration_ms=duration_ms,
        status="ready",
    )


def test_store_list_and_delete_fingerprints(repo):
    asset = _asset(repo, duration_ms=600_000)
    windows = {
        "start": encode_fingerprint([1, 2, 3]),
        "middle": encode_fingerprint([4, 5, 6]),
        "end": encode_fingerprint([7, 8, 9]),
    }
    stored = repo.replace_audio_fingerprints(
        asset["id"],
        windows,
        duration_ms=600_000,
        value_counts={name: 3 for name in windows},
    )
    assert stored == 3

    rows = repo.list_audio_fingerprints(asset["id"])
    assert {row["window"] for row in rows} == {"start", "middle", "end"}
    assert all(isinstance(row["fp"], bytes) for row in rows)
    assert repo.count_fingerprinted_assets() == 1

    # Replacing is idempotent and drops windows that are no longer present.
    repo.replace_audio_fingerprints(
        asset["id"], {"start": encode_fingerprint([42])}, duration_ms=600_000
    )
    rows = repo.list_audio_fingerprints(asset["id"])
    assert [row["window"] for row in rows] == ["start"]

    assert repo.delete_audio_fingerprints(asset["id"]) == 1
    assert repo.list_audio_fingerprints(asset["id"]) == []


def test_candidate_preselection_filters_on_duration(repo):
    target = _asset(repo, duration_ms=600_000)
    near = _asset(repo, duration_ms=612_000)
    far = _asset(repo, duration_ms=900_000)
    for asset in (target, near, far):
        repo.replace_audio_fingerprints(
            asset["id"],
            {"start": encode_fingerprint([1, 2, 3])},
            duration_ms=asset["duration_ms"],
        )

    rows = repo.list_fingerprint_candidates(600_000, exclude_asset_id=target["id"])
    asset_ids = {str(row["asset_id"]) for row in rows}
    assert str(near["id"]) in asset_ids
    assert str(far["id"]) not in asset_ids
    assert str(target["id"]) not in asset_ids


def test_service_detects_duplicate_across_catalog(repo, service):
    rng = random.Random(11)
    first = _asset(repo, duration_ms=600_000)
    second = _asset(repo, duration_ms=605_000)
    far = _asset(repo, duration_ms=900_000)
    base = _random_windows(rng)
    same = {name: _reencode(values, rng) for name, values in base.items()}
    _store(repo, first, base)
    _store(repo, second, same)
    _store(repo, far, base)

    matches = service.detect_duplicates_for_asset(first["id"])
    ids = {match["asset_id"] for match in matches}
    assert str(second["id"]) in ids
    assert str(far["id"]) not in ids
    best = matches[0]
    assert best["level"] == "certain"
    assert best["score"] >= 0.9
    assert "identique" in best["proof"]


def test_content_duplicate_between_editions(repo, service):
    rng = random.Random(12)
    base = _random_windows(rng)
    same = {name: _reencode(values, rng) for name, values in base.items()}

    work_a = repo.create_work("Livre A", "fr")
    edition_a = repo.create_edition(
        work_a["id"], title="A", language="fr", slug="livre-a",
        description="", duration_ms=600_000,
    )
    asset_a = _asset(repo, duration_ms=600_000)
    repo.create_track(
        edition_a["id"], position=1, title="A", start_ms=0, end_ms=600_000,
        asset_id=asset_a["id"],
    )
    _store(repo, asset_a, base)
    repo.publish_edition(edition_a["id"])

    work_b = repo.create_work("Livre B", "fr")
    edition_b = repo.create_edition(
        work_b["id"], title="B", language="fr", slug="livre-b",
        description="", duration_ms=600_000,
    )
    asset_b = _asset(repo, duration_ms=600_000)
    repo.create_track(
        edition_b["id"], position=1, title="B", start_ms=0, end_ms=600_000,
        asset_id=asset_b["id"],
    )
    _store(repo, asset_b, same)

    matches = service.find_content_duplicates(edition_b["id"])
    assert matches
    assert matches[0]["edition_id"] == str(edition_a["id"])
    assert matches[0]["score"] >= 0.9


def test_control_tower_exposes_fingerprint_capability(client, admin_headers):
    response = client.get("/api/v1/admin/control-tower", headers=admin_headers)
    assert response.status_code == 200, response.text
    feature = response.json()["features"]["audio_fingerprint"]
    assert set(feature) >= {"available", "command", "assets"}
    assert isinstance(feature["available"], bool)
