"""scripts/audit_backend.py (issue #335): it runs, it agrees with an independent count,
and it keeps the load-time import graph of api/ free of cycles."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_backend.py"


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                          timeout=120, cwd=ROOT, check=False)


def test_the_audit_figures_match_an_independent_count():
    out = _run("--json")
    assert out.returncode == 0, out.stderr
    figures = json.loads(out.stdout)
    src = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
    independent = 0
    for path in sorted((ROOT / "api").glob("*.py")) + sorted((ROOT / "audiobook").rglob("*.py")):
        independent += len(re.findall(
            r"^\s*@(?:app|router)\.(?:get|post|put|patch|delete|head|options)\(",
            path.read_text(encoding="utf-8"), re.M))
    models = re.findall(r"^class \w+\((?:[\w.]*)BaseModel\)", src, re.M)
    assert figures["routes"] == independent
    assert figures["routes_api"] + figures["routes_audiobook"] == figures["routes"]
    assert sum(figures["routes_by_file"].values()) == figures["routes"]
    assert figures["models"] == len(models)
    assert figures["lines"] == len(src.splitlines())
    assert sum(d["routes"] for d in figures["domains"].values()) == figures["routes"]
    assert figures["duplicates"] == []


def test_the_generated_docs_agree_with_the_audit_figures():
    figures = json.loads(_run("--json").stdout)
    code_metrics = (ROOT / "docs" / "CODE-METRICS.md").read_text(encoding="utf-8")
    assert f"| Routes HTTP (api + audiobook) | {figures['routes']} |" in code_metrics
    audit_doc = (ROOT / "docs" / "API-ROUTES-AUDIT.md").read_text(encoding="utf-8")
    bullets = [line for line in audit_doc.splitlines()
               if re.match(r"^- `(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) ", line)]
    assert len(bullets) == figures["routes_api"]


def test_api_modules_have_no_import_cycle_at_load_time():
    figures = json.loads(_run("--json").stdout)
    assert figures["cycles"] == [], "import cycle between api modules: " + str(figures["cycles"])


def test_the_markdown_report_is_complete_and_names_the_commit():
    out = _run()
    assert out.returncode == 0, out.stderr
    for heading in ("## 1. Chiffres", "## 2. Routes par domaine", "## 3. États globaux", "## 4. Graphe d'imports",
                    "## 6. Couplage des tests", "## 7. Fonctions les plus longues", "## 8. Inventaire des routes",
                    "## 9. Modèles Pydantic"):
        assert heading in out.stdout, heading
    assert "Commit analysé" in out.stdout
    assert _run().stdout == out.stdout  # deterministic
