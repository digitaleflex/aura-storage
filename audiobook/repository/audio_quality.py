"""Repository: audio quality metrics and alerts."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from .base import BaseRepository
from ..ids import new_id


def _alert(row: dict | None) -> dict | None:
    return dict(row) if row is not None else None


class AudioQualityRepository(BaseRepository):
    def create_audio_quality_alert(
        self,
        *,
        asset_id: Any = None,
        metric: str,
        value: float | None = None,
        threshold: float | None = None,
        severity: str = "warning",
        message: str = "",
    ) -> dict:
        alert_id = new_id()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audio_quality_alerts (id, asset_id, metric, value, threshold, severity, message)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, asset_id, metric, value, threshold, severity, message, created_at
                """,
                (alert_id, asset_id, metric, value, threshold, severity, message),
            )
            row = cur.fetchone()
        return dict(row) if row is not None else {"id": str(alert_id)}

    def list_audio_quality_alerts(
        self, *, asset_id: Any = None, limit: int = 100
    ) -> list[dict]:
        where = ""
        values: list[Any] = []
        if asset_id is not None:
            where = "WHERE asset_id = %s"
            values.append(asset_id)
        values.append(max(1, min(limit, 500)))
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT id, asset_id, metric, value, threshold, severity, message, created_at "
                f"FROM audio_quality_alerts {where} ORDER BY created_at DESC LIMIT %s",
                tuple(values),
            )
            rows = cur.fetchall()
        return [dict(r) for r in rows]

    # Aliases
    add_audio_quality_alert = create_audio_quality_alert
    store_audio_quality_alert = create_audio_quality_alert
    record_audio_quality_alert = create_audio_quality_alert
    list_audio_quality_metrics = list_audio_quality_alerts
    list_audio_alerts = list_audio_quality_alerts


__all__ = ["AudioQualityRepository"]