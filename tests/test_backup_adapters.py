"""Tests for AURA Backup adapters."""
from __future__ import annotations

import os
import tempfile

from backup.adapters import file_backup, verify_archive, pg_dump_command


def test_file_backup_single_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create a test file
        test_file = os.path.join(tmpdir, "test.txt")
        with open(test_file, "w") as f:
            f.write("hello world")
        data, manifest = file_backup(["test.txt"], base_dir=tmpdir)
        assert len(data) > 0
        assert manifest["type"] == "file_backup"
        assert manifest["entry_count"] == 1
        assert manifest["total_size"] == 11
        assert "checksum" in manifest


def test_file_backup_directory():
    with tempfile.TemporaryDirectory() as tmpdir:
        os.makedirs(os.path.join(tmpdir, "subdir"))
        with open(os.path.join(tmpdir, "subdir", "file1.txt"), "w") as f:
            f.write("content1")
        with open(os.path.join(tmpdir, "subdir", "file2.txt"), "w") as f:
            f.write("content2")
        data, manifest = file_backup(["subdir"], base_dir=tmpdir)
        assert manifest["entry_count"] == 2
        assert manifest["total_size"] == 16


def test_file_backup_exclude():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "keep.txt"), "w") as f:
            f.write("keep")
        with open(os.path.join(tmpdir, "skip.log"), "w") as f:
            f.write("skip")
        data, manifest = file_backup(["."], base_dir=tmpdir, exclude=[".log"])
        assert manifest["entry_count"] == 1
        assert manifest["entries"][0]["path"] == "keep.txt"


def test_verify_archive_ok():
    with tempfile.TemporaryDirectory() as tmpdir:
        with open(os.path.join(tmpdir, "test.txt"), "w") as f:
            f.write("hello")
        data, manifest = file_backup(["test.txt"], base_dir=tmpdir)
        ok, msg = verify_archive(data)
        assert ok is True
        assert "OK" in msg


def test_verify_archive_corrupt():
    ok, msg = verify_archive(b"not a tar.gz")
    assert ok is False
    assert "corrupt" in msg


def test_pg_dump_command():
    cmd = pg_dump_command(host="localhost", port=5432, user="postgres", database="mydb", output_path="out.dump")
    assert "pg_dump" in cmd
    assert "-h" in cmd
    assert "localhost" in cmd
    assert "mydb" in cmd
    assert "-F" in cmd
    assert "c" in cmd