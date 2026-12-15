"""The architecture import guard must fail on a real violation (#331, M1)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_architecture_imports.py"


def test_guard_passes_on_the_real_tree():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_guard_rejects_a_top_level_import_from_main(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "main.py").write_text("app = object()\n", encoding="utf-8")
    (api / "routes_bad.py").write_text(
        "from .main import app\n", encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "top-level import from main" in result.stdout
    assert "routes_bad.py" in result.stdout


def test_guard_rejects_a_lazy_import_inside_a_function(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "main.py").write_text("app = object()\n", encoding="utf-8")
    (api / "routes_bad.py").write_text(
        "def _main():\n    from .main import app\n    return app\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "lazy" in result.stdout
    assert "main" in result.stdout
    assert "routes_bad.py" in result.stdout


def test_guard_rejects_a_lazy_import_api_main_as_module(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "main.py").write_text("app = object()\n", encoding="utf-8")
    (api / "routes_bad.py").write_text(
        "def _main():\n    import api.main as m\n    return m\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "lazy" in result.stdout
    assert "routes_bad.py" in result.stdout


def test_guard_allows_an_allowlisted_filename(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "main.py").write_text("app = object()\n", encoding="utf-8")
    (api / "routes_public_pages.py").write_text(
        "def _main():\n    from .main import app\n    return app\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_guard_rejects_top_level_circular_import(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "a.py").write_text("from .b import x\n", encoding="utf-8")
    (api / "b.py").write_text("from .a import y\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "circular import" in result.stdout


def test_guard_rejects_forbidden_dependency_from_infra_to_routes(tmp_path):
    api = tmp_path / "api"
    api.mkdir()
    (api / "routes_users.py").write_text("router = None\n", encoding="utf-8")
    (api / "db.py").write_text(
        "from .routes_users import router\n", encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert "forbidden dependency" in result.stdout
