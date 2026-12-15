"""M8: multipart upload is enabled by default (decision 2026-10-25/26 gate).

Settings evaluates its class attributes at import time, so the default can
only be observed in a fresh interpreter: a subprocess with a controlled
environment (no reload of api.config in this process, so no other test is
polluted). The three _req() variables are given dummy values because
api.config refuses to import without them; only the printed flag is read.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNIPPET = "from api.config import Settings; print(Settings.multipart_enabled)"


def _default_for(value):
    env = dict(os.environ)
    env.pop("AURA_MULTIPART_ENABLED", None)
    if value is not None:
        env["AURA_MULTIPART_ENABLED"] = value
    env.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
    env.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
    env.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
    out = subprocess.run(
        [sys.executable, "-c", SNIPPET],
        capture_output=True, text=True, timeout=60, cwd=ROOT, env=env, check=False,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_multipart_enabled_by_default_when_env_absent():
    assert _default_for(None) == "True"


def test_multipart_explicit_env_still_overrides_the_default():
    assert _default_for("0") == "False"
    assert _default_for("1") == "True"
