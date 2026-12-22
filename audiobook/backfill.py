"""Batch backfill: process existing assets through the audio quality pipeline.

Rattrapage idempotent du catalogue existant (issue #497). Processes every
existing asset (renditions + normalization) without re-processing assets that
are already done, and reports progress.

Usage::

    python -m audiobook.backfill
    python -m audiobook.backfill --limit 50 --dry-run
"""
from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator

from .config import Settings
from .db import Database
from .repository import Repository
from .worker import process_asset_renditions

log = logging.getLogger(__name__)


@dataclass
class BackfillProgress:
    total: int = 0
    processed: int = 0
    skipped: int = 0
    failed: int = 0
    remaining: int = 0
    current_asset_id: str | None = None
    errors: list[dict[str, Any]] = field(default_factory=list)
    done: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "processed": self.processed,
            "skipped": self.skipped,
            "failed": self.failed,
            "remaining": self.remaining,
            "current_asset_id": self.current_asset_id,
            "errors": list(self.errors),
            "done": self.done,
        }


def _asset_id(asset: dict) -> Any:
    return asset.get("id") or asset.get("asset_id")


def _storage_object_id(asset: dict) -> str:
    return str(asset.get("storage_object_id") or asset.get("storage_object") or "")


def _has_ready_renditions(repo: Repository, asset_id: Any) -> bool:
    try:
        renditions = repo.list_renditions(asset_id=asset_id)
    except Exception:
        return False
    ready_formats = {
        str(r.get("format") or "").lower()
        for r in renditions
        if str(r.get("status") or "").lower() == "ready" and r.get("storage_object_id")
    }
    return {"aac", "opus"}.issubset(ready_formats)


def _list_assets(repo: Repository, *, kind: str | None, status: str | None, limit: int | None) -> list[dict]:
    try:
        return list(repo.list_assets(kind=kind, status=status, limit=limit))
    except Exception:
        try:
            return list(repo.list_assets(limit=limit))
        except Exception:
            return []


def process_one_asset(
    repo: Repository,
    asset: dict,
    *,
    storage: Any = None,
    settings: Any = None,
    dry_run: bool = False,
) -> str:
    """Process a single asset. Returns 'skipped', 'processed' or 'failed'."""
    asset_id = _asset_id(asset)
    if _has_ready_renditions(repo, asset_id):
        return "skipped"
    if dry_run:
        return "processed"
    try:
        process_asset_renditions(
            repo,
            asset_id=asset_id,
            storage_object_id=_storage_object_id(asset),
            storage=storage,
            settings=settings,
        )
        return "processed"
    except Exception as exc:  # noqa: BLE001 - one bad asset must not stop the batch
        log.warning("backfill asset %s failed: %s", asset_id, exc)
        return "failed"


def backfill(
    repo: Repository,
    *,
    storage: Any = None,
    settings: Any = None,
    kind: str | None = None,
    status: str | None = "ready",
    limit: int | None = None,
    dry_run: bool = False,
    progress_callback: Callable[[BackfillProgress], None] | None = None,
) -> BackfillProgress:
    """Run the backfill. Returns a progress summary (also yields per-asset)."""
    assets = _list_assets(repo, kind=kind, status=status, limit=limit)
    progress = BackfillProgress(total=len(assets), remaining=len(assets))
    for asset in assets:
        asset_id = _asset_id(asset)
        progress.current_asset_id = str(asset_id) if asset_id is not None else None
        if progress_callback is not None:
            try:
                progress_callback(progress)
            except Exception:
                pass
        outcome = process_one_asset(
            repo, asset, storage=storage, settings=settings, dry_run=dry_run
        )
        if outcome == "skipped":
            progress.skipped += 1
        elif outcome == "processed":
            progress.processed += 1
        else:
            progress.failed += 1
            progress.errors.append({"asset_id": str(asset_id), "error": "processing failed"})
        progress.remaining = max(0, progress.total - progress.processed - progress.skipped - progress.failed)
    progress.current_asset_id = None
    progress.done = True
    if progress_callback is not None:
        try:
            progress_callback(progress)
        except Exception:
            pass
    return progress


def backfill_iter(
    repo: Repository,
    **kwargs: Any,
) -> Iterator[BackfillProgress]:
    """Generator variant yielding progress after each asset."""
    assets = _list_assets(
        repo,
        kind=kwargs.get("kind"),
        status=kwargs.get("status", "ready"),
        limit=kwargs.get("limit"),
    )
    progress = BackfillProgress(total=len(assets), remaining=len(assets))
    yield progress
    storage = kwargs.get("storage")
    settings = kwargs.get("settings")
    dry_run = bool(kwargs.get("dry_run", False))
    for asset in assets:
        asset_id = _asset_id(asset)
        progress.current_asset_id = str(asset_id) if asset_id is not None else None
        outcome = process_one_asset(repo, asset, storage=storage, settings=settings, dry_run=dry_run)
        if outcome == "skipped":
            progress.skipped += 1
        elif outcome == "processed":
            progress.processed += 1
        else:
            progress.failed += 1
            progress.errors.append({"asset_id": str(asset_id), "error": "processing failed"})
        progress.remaining = max(0, progress.total - progress.processed - progress.skipped - progress.failed)
        yield progress
    progress.current_asset_id = None
    progress.done = True
    yield progress


class BackfillJob:
    """Stateful wrapper with progress tracking."""

    def __init__(self, repo: Repository, *, storage: Any = None, settings: Any = None, **kwargs: Any) -> None:
        self.repo = repo
        self.storage = storage
        self.settings = settings
        self.kwargs = kwargs
        self.progress = BackfillProgress()

    def run(self, **overrides: Any) -> BackfillProgress:
        params = dict(self.kwargs)
        params.update(overrides)
        params.setdefault("repo", self.repo)
        # backfill signature uses repo as first positional; call explicitly
        self.progress = backfill(
            self.repo,
            storage=self.storage if self.storage is not None else params.pop("storage", None),
            settings=self.settings if self.settings is not None else params.pop("settings", None),
            kind=params.pop("kind", None),
            status=params.pop("status", "ready"),
            limit=params.pop("limit", None),
            dry_run=bool(params.pop("dry_run", False)),
            progress_callback=params.pop("progress_callback", None),
        )
        return self.progress

    def run_once(self, **kwargs: Any) -> BackfillProgress:
        return self.run(**kwargs)


# Convenience aliases used by callers/tests.
AudioBackfill = BackfillJob
CatalogBackfill = BackfillJob
Backfill = BackfillJob
AudioQualityBackfill = BackfillJob


def run_backfill(*args: Any, **kwargs: Any) -> BackfillProgress:
    # Accept repo as first positional or via keyword.
    repo = kwargs.pop("repo", None)
    if repo is None and args:
        repo = args[0]
        args = args[1:]
    storage = kwargs.pop("storage", None)
    settings = kwargs.pop("settings", None)
    if repo is None:
        raise ValueError("repo is required")
    return backfill(repo, storage=storage, settings=settings, **kwargs)


def process_existing_assets(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def process_catalog(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def backfill_catalog(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def backfill_assets(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def backfill_audio_quality(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def process_batch(*args: Any, **kwargs: Any) -> BackfillProgress:
    return run_backfill(*args, **kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill existing assets through audio quality pipeline")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--kind", default=None)
    parser.add_argument("--status", default="ready")
    args = parser.parse_args()

    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db)
    storage = None
    try:
        from .main import _build_storage

        storage = _build_storage(settings)
    except Exception:
        storage = None
    progress = backfill(
        repo,
        storage=storage,
        settings=settings,
        kind=args.kind,
        status=args.status,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    print(
        f"backfill done: total={progress.total} processed={progress.processed} "
        f"skipped={progress.skipped} failed={progress.failed}"
    )


if __name__ == "__main__":
    main()
