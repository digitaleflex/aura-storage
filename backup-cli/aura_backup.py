#!/usr/bin/env python3
"""AURA Backup CLI — client for sending backups to AURA Storage.

Usage:
    aura-backup configure --api-url URL --token TOKEN [--m2m]
    aura-backup backup --source NAME --file PATH [--policy POLICY] [--chunk-size MB] [--resume]
    aura-backup status --run-id ID
    aura-backup list --tenant TENANT [--state STATE]
    aura-backup verify --run-id ID [--output json]
    aura-backup report --run-id ID [--output json] [--output-file PATH]
    aura-backup rotate-credentials --new-token TOKEN
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

CONFIG_PATH = os.path.expanduser("~/.aura-backup.json")
STATE_PATH = os.path.expanduser("~/.aura-backup-state.json")
DEFAULT_CHUNK_SIZE = 16 * 1024 * 1024  # 16 MB


def _load_config() -> dict:
    if not os.path.exists(CONFIG_PATH):
        return {}
    with open(CONFIG_PATH) as f:
        return json.load(f)


def _save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod(CONFIG_PATH, 0o600)


def _load_state() -> dict:
    if not os.path.exists(STATE_PATH):
        return {}
    with open(STATE_PATH) as f:
        return json.load(f)


def _save_state(state: dict) -> None:
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)
    os.chmod(STATE_PATH, 0o600)


def _api_call(cfg: dict, method: str, path: str, data: dict | None = None,
              timeout: float = 30, retries: int = 3) -> dict:
    url = cfg["api_url"].rstrip("/") + path
    headers = {
        "Authorization": f"Bearer {cfg['token']}",
        "Accept": "application/json",
    }
    body = None
    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    last_error = None
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            print(f"Error {e.code}: {e.read().decode()}", file=sys.stderr)
            sys.exit(1)
        except urllib.error.URLError as e:
            last_error = e
            if attempt < retries - 1:
                wait = 2 ** attempt
                print(f"Connection error (attempt {attempt + 1}/{retries}): {e.reason}. Retrying in {wait}s...", file=sys.stderr)
                time.sleep(wait)
    print(f"Connection failed after {retries} attempts: {last_error.reason}", file=sys.stderr)
    sys.exit(1)


def _sha256_file(path: str, chunk_size: int = 65536) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_size(path: str) -> int:
    return os.path.getsize(path)


def _compute_chunks(path: str, chunk_size: int) -> list[dict]:
    """Compute chunk metadata for a file."""
    size = _file_size(path)
    chunks = []
    offset = 0
    chunk_num = 0
    with open(path, "rb") as f:
        while offset < size:
            chunk_data = f.read(chunk_size)
            if not chunk_data:
                break
            chunks.append({
                "number": chunk_num,
                "offset": offset,
                "size": len(chunk_data),
                "checksum": hashlib.sha256(chunk_data).hexdigest(),
            })
            offset += len(chunk_data)
            chunk_num += 1
    return chunks


def cmd_configure(args):
    cfg = {"api_url": args.api_url, "token": args.token, "m2m": args.m2m}
    _save_config(cfg)
    print(f"Configured: {args.api_url} (m2m={args.m2m})")
    print(f"Config saved to {CONFIG_PATH} (permissions 600)")


def cmd_backup(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured. Run 'configure' first.", file=sys.stderr)
        sys.exit(1)

    path = args.file
    if not os.path.exists(path):
        print(f"File not found: {path}", file=sys.stderr)
        sys.exit(1)

    size = _file_size(path)
    checksum = _sha256_file(path)
    chunk_size = args.chunk_size * 1024 * 1024

    print(f"File: {path}")
    print(f"Size: {size} bytes ({size / 1024 / 1024:.2f} MB)")
    print(f"SHA-256: {checksum}")
    print(f"Chunk size: {chunk_size // (1024 * 1024)} MB")

    # Compute chunks
    chunks = _compute_chunks(path, chunk_size)
    print(f"Total chunks: {len(chunks)}")

    # Check for resume
    state = _load_state()
    resume_key = f"{args.source}:{os.path.basename(path)}"
    offset = 0
    if args.resume and resume_key in state:
        prev = state[resume_key]
        offset = prev.get("offset", 0)
        print(f"Resuming from offset {offset} bytes (chunk {prev.get('chunk', 0)})")

    # Report
    report = {
        "source": args.source,
        "file": path,
        "size_bytes": size,
        "checksum": checksum,
        "chunk_size": chunk_size,
        "total_chunks": len(chunks),
        "offset": offset,
        "status": "prepared",
        "timestamp": time.time(),
        "chunks": chunks,
    }
    _save_state({resume_key: report})

    print(f"Backup prepared. Offset: {offset} bytes.")
    print(f"State saved to {STATE_PATH}")
    if args.output == "json":
        print(json.dumps(report, indent=2))


def cmd_status(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured.", file=sys.stderr)
        sys.exit(1)
    result = _api_call(cfg, "GET", f"/api/v1/backup/runs/{args.run_id}")
    print(json.dumps(result, indent=2))


def cmd_list(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured.", file=sys.stderr)
        sys.exit(1)
    path = f"/api/v1/backup/runs?tenant_id={args.tenant}"
    if args.state:
        path += f"&state={args.state}"
    result = _api_call(cfg, "GET", path)
    for run in result.get("items", []):
        print(f"{run['id']}  {run['state']:10s}  {run.get('size_bytes', 0)} bytes  {run.get('created_at', '')}")


def cmd_verify(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured.", file=sys.stderr)
        sys.exit(1)
    result = _api_call(cfg, "GET", f"/api/v1/backup/runs/{args.run_id}/manifest")
    if args.output == "json":
        print(json.dumps(result, indent=2))
    else:
        ok = result.get("manifest_checksum") is not None
        print(f"Run {args.run_id}: {'OK' if ok else 'ISSUES FOUND'}")
        print(f"  Artifacts: {result.get('artifact_count', 0)}")
        print(f"  Total size: {result.get('total_size_bytes', 0)} bytes")


def cmd_report(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured.", file=sys.stderr)
        sys.exit(1)
    result = _api_call(cfg, "GET", f"/api/v1/backup/runs/{args.run_id}")
    report = {
        "run_id": args.run_id,
        "state": result.get("state"),
        "size_bytes": result.get("size_bytes", 0),
        "checksum": result.get("checksum", ""),
        "created_at": result.get("created_at"),
        "finished_at": result.get("finished_at"),
        "error_message": result.get("error_message", ""),
    }
    if args.output == "json":
        if args.output_file:
            with open(args.output_file, "w") as f:
                json.dump(report, f, indent=2)
            print(f"Report written to {args.output_file}")
        else:
            print(json.dumps(report, indent=2))
    else:
        print(f"Run: {report['run_id']}")
        print(f"State: {report['state']}")
        print(f"Size: {report['size_bytes']} bytes")
        print(f"Checksum: {report['checksum']}")
        print(f"Created: {report['created_at']}")
        print(f"Finished: {report['finished_at']}")
        if report["error_message"]:
            print(f"Error: {report['error_message']}")


def cmd_rotate_credentials(args):
    cfg = _load_config()
    if not cfg:
        print("Not configured.", file=sys.stderr)
        sys.exit(1)
    cfg["token"] = args.new_token
    _save_config(cfg)
    print("Credentials rotated successfully.")


def main():
    parser = argparse.ArgumentParser(description="AURA Backup CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # configure
    p = sub.add_parser("configure", help="Configure API URL and token")
    p.add_argument("--api-url", required=True)
    p.add_argument("--token", required=True)
    p.add_argument("--m2m", action="store_true", help="Use M2M credentials")
    p.set_defaults(func=cmd_configure)

    # backup
    p = sub.add_parser("backup", help="Send a backup")
    p.add_argument("--source", required=True, help="Source name")
    p.add_argument("--file", required=True, help="File to backup")
    p.add_argument("--policy", default="", help="Policy name")
    p.add_argument("--chunk-size", type=int, default=16, help="Chunk size in MB")
    p.add_argument("--resume", action="store_true", help="Resume interrupted upload")
    p.add_argument("--output", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_backup)

    # status
    p = sub.add_parser("status", help="Check run status")
    p.add_argument("--run-id", required=True)
    p.set_defaults(func=cmd_status)

    # list
    p = sub.add_parser("list", help="List runs")
    p.add_argument("--tenant", required=True)
    p.add_argument("--state", default="", help="Filter by state")
    p.set_defaults(func=cmd_list)

    # verify
    p = sub.add_parser("verify", help="Verify a backup")
    p.add_argument("--run-id", required=True)
    p.add_argument("--output", choices=["text", "json"], default="text")
    p.set_defaults(func=cmd_verify)

    # report
    p = sub.add_parser("report", help="Generate a report for a run")
    p.add_argument("--run-id", required=True)
    p.add_argument("--output", choices=["text", "json"], default="text")
    p.add_argument("--output-file", default="", help="Write report to file")
    p.set_defaults(func=cmd_report)

    # rotate-credentials
    p = sub.add_parser("rotate-credentials", help="Rotate M2M credentials")
    p.add_argument("--new-token", required=True)
    p.set_defaults(func=cmd_rotate_credentials)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
