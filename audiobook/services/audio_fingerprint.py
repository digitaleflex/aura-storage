"""Service: Chromaprint fingerprints and near-duplicate detection (issue #508)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..audio_fingerprint import (
    DEFAULT_WINDOW_SECONDS,
    MATCH_THRESHOLD,
    compare_fingerprints,
    compute_window_fingerprints,
    decode_fingerprint,
    describe_match,
    duration_within_tolerance,
    encode_fingerprint,
    fpcalc_available,
)
from .base import BaseService

# Below this aggregate score a duration-twin is not reported at all.
REPORT_THRESHOLD = 0.5


def _group(rows: list[dict]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row["asset_id"])
        entry = grouped.setdefault(
            key,
            {"windows": {}, "duration_ms": row.get("duration_ms"), "edition_id": row.get("edition_id")},
        )
        try:
            entry["windows"][row["window"]] = decode_fingerprint(row["fp"])
        except (TypeError, ValueError):
            continue
        if entry["duration_ms"] is None:
            entry["duration_ms"] = row.get("duration_ms")
        if entry["edition_id"] is None:
            entry["edition_id"] = row.get("edition_id")
    return grouped


class AudioFingerprintService(BaseService):
    def fingerprint_command(self) -> str:
        return getattr(self.settings, "fpcalc_command", "") or "fpcalc"

    def fingerprint_available(self) -> bool:
        return fpcalc_available(self.fingerprint_command())

    def compute_and_store(
        self,
        asset_id: Any,
        path: str | Path,
        *,
        duration_ms: int | None = None,
        detect: bool = False,
    ) -> dict[str, Any]:
        """Fingerprint an asset and persist its windows.

        Returns ``{"available", "stored", "duration_ms", "duplicates"}``. A
        missing ``fpcalc`` disables the feature without failing the caller.
        """
        command = self.fingerprint_command()
        if not fpcalc_available(command):
            return {"available": False, "stored": 0, "duration_ms": duration_ms, "duplicates": []}
        computed = compute_window_fingerprints(
            path,
            duration_seconds=(duration_ms / 1000) if duration_ms else None,
            command=command,
            window_seconds=int(getattr(self.settings, "fingerprint_window_seconds", DEFAULT_WINDOW_SECONDS)),
        )
        windows = computed.get("windows") or {}
        stored_duration = duration_ms or (
            int(computed["duration_seconds"] * 1000) if computed.get("duration_seconds") else None
        )
        stored = 0
        if windows:
            stored = self.repo.replace_audio_fingerprints(
                asset_id,
                {name: encode_fingerprint(values) for name, values in windows.items()},
                duration_ms=stored_duration,
                value_counts={name: len(values) for name, values in windows.items()},
            )
        duplicates = self.detect_duplicates_for_asset(asset_id) if detect and stored else []
        return {
            "available": True,
            "stored": stored,
            "duration_ms": stored_duration,
            "duplicates": duplicates,
        }

    def detect_duplicates_for_asset(
        self,
        asset_id: Any,
        *,
        published_only: bool = False,
        threshold: float = MATCH_THRESHOLD,
        min_score: float = REPORT_THRESHOLD,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        own = _group(self.repo.list_audio_fingerprints(asset_id))
        entry = own.get(str(asset_id))
        if not entry or not entry["windows"] or not entry["duration_ms"]:
            return []
        if published_only:
            rows = self.repo.list_published_fingerprint_candidates(
                int(entry["duration_ms"]), exclude_edition_id=None
            )
        else:
            rows = self.repo.list_fingerprint_candidates(
                int(entry["duration_ms"]), exclude_asset_id=asset_id
            )
        matches: list[dict[str, Any]] = []
        for candidate_id, candidate in _group(rows).items():
            if candidate_id == str(asset_id) or not candidate["windows"]:
                continue
            if not duration_within_tolerance(entry["duration_ms"], candidate["duration_ms"]):
                continue
            compared = compare_fingerprints(entry["windows"], candidate["windows"], threshold=threshold)
            if compared["score"] < min_score:
                continue
            matches.append(
                {
                    "asset_id": candidate_id,
                    "edition_id": candidate.get("edition_id"),
                    "score": compared["score"],
                    "similarity": compared["similarity"],
                    "level": compared["level"],
                    "matched_windows": compared["matched_windows"],
                    "windows_compared": compared["windows_compared"],
                    "proof": describe_match(compared),
                }
            )
        matches.sort(key=lambda item: item["score"], reverse=True)
        return matches[: max(1, int(limit))]

    def find_content_duplicates(self, edition_id: Any, *, threshold: float = MATCH_THRESHOLD) -> list[dict[str, Any]]:
        """Published editions whose audio content matches this edition's assets."""
        own_assets = _group(self.repo.list_edition_fingerprints(edition_id))
        best: dict[str, dict[str, Any]] = {}
        for asset_id, entry in own_assets.items():
            if not entry["windows"] or not entry["duration_ms"]:
                continue
            rows = self.repo.list_published_fingerprint_candidates(
                int(entry["duration_ms"]), exclude_edition_id=edition_id
            )
            for candidate_id, candidate in _group(rows).items():
                if candidate.get("edition_id") is None or not candidate["windows"]:
                    continue
                if not duration_within_tolerance(entry["duration_ms"], candidate["duration_ms"]):
                    continue
                compared = compare_fingerprints(entry["windows"], candidate["windows"], threshold=threshold)
                if compared["score"] < REPORT_THRESHOLD:
                    continue
                edition_key = str(candidate["edition_id"])
                current = best.get(edition_key)
                if current is None or compared["score"] > current["score"]:
                    best[edition_key] = {
                        "edition_id": edition_key,
                        "asset_id": asset_id,
                        "candidate_asset_id": candidate_id,
                        "score": compared["score"],
                        "similarity": compared["similarity"],
                        "level": compared["level"],
                        "matched_windows": compared["matched_windows"],
                        "windows_compared": compared["windows_compared"],
                        "proof": describe_match(compared),
                    }
        return sorted(best.values(), key=lambda item: item["score"], reverse=True)

    def fingerprint_status(self) -> dict[str, Any]:
        available = self.fingerprint_available()
        assets: int | None = None
        try:
            assets = self.repo.count_fingerprinted_assets()
        except Exception:  # table absent before migration: keep the diagnostic usable
            assets = None
        return {"available": available, "command": self.fingerprint_command(), "assets": assets}


__all__ = ["AudioFingerprintService"]
