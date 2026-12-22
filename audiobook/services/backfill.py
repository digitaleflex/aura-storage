"""Service: backfill existing assets through the audio quality pipeline."""
from __future__ import annotations

from typing import Any

from ..backfill import backfill, process_existing_assets, run_backfill
from .base import BaseService


class BackfillService(BaseService):
    def backfill(self, **kwargs: Any):
        return run_backfill(self.repo, storage=getattr(self, "storage", None), settings=self.settings, **kwargs)

    def process_existing_assets(self, **kwargs: Any):
        return self.backfill(**kwargs)

    def run_backfill(self, **kwargs: Any):
        return self.backfill(**kwargs)

    def run(self, **kwargs: Any):
        return self.backfill(**kwargs)

    def backfill_assets(self, **kwargs: Any):
        return self.backfill(**kwargs)

    def process_catalog(self, **kwargs: Any):
        return self.backfill(**kwargs)
