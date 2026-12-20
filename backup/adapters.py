"""Backup adapters: file, database, and volume backup producers."""
from __future__ import annotations

import hashlib
import os
import tarfile
import io
from datetime import datetime, timezone
from typing import Any, Callable


def file_backup(
    paths: list[str],
    *,
    exclude: list[str] | None = None,
    base_dir: str = "/",
) -> tuple[bytes, dict]:
    """Create a tar.gz archive of the given paths.

    Returns (archive_bytes, manifest_dict).
    """
    exclude = exclude or []
    buf = io.BytesIO()
    manifest_entries = []

    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path in paths:
            full_path = os.path.join(base_dir, path.lstrip("/"))
            if not os.path.exists(full_path):
                continue
            if any(ex in full_path for ex in exclude):
                continue
            if os.path.isdir(full_path):
                for root, dirs, files in os.walk(full_path):
                    for f in files:
                        fpath = os.path.join(root, f)
                        if any(ex in fpath for ex in exclude):
                            continue
                        arcname = os.path.relpath(fpath, base_dir)
                        tar.add(fpath, arcname=arcname)
                        stat = os.stat(fpath)
                        manifest_entries.append({
                            "path": arcname,
                            "size": stat.st_size,
                            "mtime": stat.st_mtime,
                        })
            else:
                arcname = os.path.relpath(full_path, base_dir)
                tar.add(full_path, arcname=arcname)
                stat = os.stat(full_path)
                manifest_entries.append({
                    "path": arcname,
                    "size": stat.st_size,
                    "mtime": stat.st_mtime,
                })

    data = buf.getvalue()
    checksum = hashlib.sha256(data).hexdigest()
    manifest = {
        "type": "file_backup",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "paths": paths,
        "exclude": exclude,
        "entries": manifest_entries,
        "entry_count": len(manifest_entries),
        "total_size": sum(e["size"] for e in manifest_entries),
        "archive_size": len(data),
        "checksum": checksum,
    }
    return data, manifest


def pg_dump_command(
    *,
    host: str = "localhost",
    port: int = 5432,
    user: str = "postgres",
    database: str = "postgres",
    output_path: str = "backup.sql",
) -> list[str]:
    """Return the pg_dump command as a list of arguments.

    The caller is responsible for executing this command and capturing output.
    """
    return [
        "pg_dump",
        "-h", host,
        "-p", str(port),
        "-U", user,
        "-d", database,
        "-F", "c",  # custom format (compressed)
        "-f", output_path,
        "--no-password",
    ]


def verify_archive(data: bytes) -> tuple[bool, str]:
    """Verify that a tar.gz archive is readable."""
    try:
        buf = io.BytesIO(data)
        with tarfile.open(fileobj=buf, mode="r:gz") as tar:
            members = tar.getmembers()
            if not members:
                return False, "archive is empty"
            return True, f"archive OK: {len(members)} entries"
    except Exception as e:
        return False, f"archive corrupt: {e}"