"""Service: audio quality measurement and alerts."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..audio_quality import measure_audio_quality
from .base import BaseService


class AudioQualityService(BaseService):
    def measure(self, path: str | Path, **kwargs: Any) -> dict[str, Any]:
        metrics = measure_audio_quality(path, **kwargs)
        # Store alerts if asset_id provided
        asset_id = kwargs.pop("asset_id", None)
        if asset_id is not None:
            for alert in metrics.get("alerts", []):
                self.repo.create_audio_quality_alert(
                    asset_id=asset_id,
                    metric=alert,
                    value=metrics.get("lufs") if alert == "volume" else (
                        metrics.get("bitrate") if alert == "bitrate" else (
                            metrics.get("sample_rate") if alert in ("sample_rate", "mono") else metrics.get("peak_db")
                        )
                    ),
                    message=f"audio quality alert: {alert}",
                )
        return metrics

    def measure_asset(self, asset_id: Any, path: str | Path, **kwargs: Any) -> dict[str, Any]:
        return self.measure(path, asset_id=asset_id, **kwargs)

    def measure_audio_quality(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self.measure(*args, **kwargs)


# Alias class names
AudioQuality = AudioQualityService