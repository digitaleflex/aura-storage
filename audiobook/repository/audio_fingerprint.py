"""Repository: Chromaprint audio fingerprints (issue #508)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .base import BaseRepository


def _row(row: dict) -> dict:
    data = dict(row)
    fp = data.get("fp")
    if isinstance(fp, (bytearray, memoryview)):
        data["fp"] = bytes(fp)
    return data


class AudioFingerprintRepository(BaseRepository):
    def replace_audio_fingerprints(
        self,
        asset_id: Any,
        windows: dict[str, bytes],
        *,
        duration_ms: int | None = None,
        value_counts: dict[str, int] | None = None,
    ) -> int:
        counts = value_counts or {}
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM audio_fingerprints WHERE asset_id = %s", (asset_id,))
            for window, blob in windows.items():
                cur.execute(
                    """
                    INSERT INTO audio_fingerprints
                      (asset_id, "window", fp, value_count, duration_ms)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (asset_id, "window") DO UPDATE
                      SET fp = EXCLUDED.fp,
                          value_count = EXCLUDED.value_count,
                          duration_ms = EXCLUDED.duration_ms
                    """,
                    (asset_id, window, blob, int(counts.get(window, 0)), duration_ms),
                )
        return len(windows)

    def list_audio_fingerprints(self, asset_id: Any) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT asset_id, "window", fp, value_count, duration_ms, created_at
                FROM audio_fingerprints WHERE asset_id = %s ORDER BY "window"
                """,
                (asset_id,),
            )
            return [_row(r) for r in cur.fetchall()]

    def list_fingerprint_candidates(
        self,
        duration_ms: int,
        *,
        exclude_asset_id: Any = None,
        tolerance: float = 0.05,
        limit: int = 4000,
    ) -> list[dict]:
        """Assets whose duration is within +/-``tolerance`` (never all-vs-all)."""
        if not duration_ms or duration_ms <= 0:
            return []
        delta = max(1, int(round(int(duration_ms) * tolerance)))
        params: list[Any] = [duration_ms - delta, duration_ms + delta]
        clause = ""
        if exclude_asset_id is not None:
            clause = "AND af.asset_id <> %s"
            params.append(exclude_asset_id)
        params += [duration_ms, max(1, min(int(limit), 20000))]
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT af.asset_id, af."window", af.fp, af.value_count, af.duration_ms
                FROM audio_fingerprints af
                WHERE af.duration_ms BETWEEN %s AND %s {clause}
                ORDER BY abs(af.duration_ms - %s), af.asset_id
                LIMIT %s
                """,
                tuple(params),
            )
            return [_row(r) for r in cur.fetchall()]

    def list_edition_fingerprints(self, edition_id: UUID | str) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT af.asset_id, af."window", af.fp, af.value_count, af.duration_ms
                FROM audio_fingerprints af
                JOIN tracks t ON t.asset_id = af.asset_id
                WHERE t.edition_id = %s
                """,
                (edition_id,),
            )
            return [_row(r) for r in cur.fetchall()]

    def list_published_fingerprint_candidates(
        self,
        duration_ms: int,
        *,
        exclude_edition_id: UUID | str | None = None,
        tolerance: float = 0.05,
        limit: int = 4000,
    ) -> list[dict]:
        if not duration_ms or duration_ms <= 0:
            return []
        delta = max(1, int(round(int(duration_ms) * tolerance)))
        params: list[Any] = [duration_ms - delta, duration_ms + delta]
        clause = ""
        if exclude_edition_id is not None:
            clause = "AND e.id <> %s"
            params.append(exclude_edition_id)
        params += [duration_ms, max(1, min(int(limit), 20000))]
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT e.id AS edition_id, af.asset_id, af."window", af.fp,
                       af.value_count, af.duration_ms
                FROM audio_fingerprints af
                JOIN tracks t ON t.asset_id = af.asset_id
                JOIN editions e ON e.id = t.edition_id
                WHERE e.status = 'published'
                  AND af.duration_ms BETWEEN %s AND %s {clause}
                ORDER BY abs(af.duration_ms - %s), e.id
                LIMIT %s
                """,
                tuple(params),
            )
            return [_row(r) for r in cur.fetchall()]

    def delete_audio_fingerprints(self, asset_id: Any) -> int:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM audio_fingerprints WHERE asset_id = %s", (asset_id,))
            return int(cur.rowcount or 0)

    def count_fingerprinted_assets(self) -> int:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT count(DISTINCT asset_id) AS n FROM audio_fingerprints")
            row = cur.fetchone()
        return int(row["n"]) if row else 0


__all__ = ["AudioFingerprintRepository"]
