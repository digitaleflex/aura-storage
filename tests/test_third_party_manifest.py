"""#513: every declared dependency must be documented in THIRD-PARTY.md.

This is the CI guard of ADR-0010: adding a package to requirements.txt or
package.json without its license/obligation row fails here.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8").casefold()


def _normalize(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def _requirement_names(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if match:
            names.append(_normalize(match.group(1)))
    return names


def _package_names(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        name.lower()
        for group in ("dependencies", "devDependencies")
        for name in data.get(group, {})
    ]


def test_every_declared_dependency_is_in_the_third_party_manifest():
    declared = []
    for requirement_file in sorted((ROOT / "api").glob("requirements*.txt")):
        declared += [(name, requirement_file.name) for name in _requirement_names(requirement_file)]
    declared += [(name, "web/package.json") for name in _package_names(ROOT / "web" / "package.json")]

    missing = [
        f"{name} ({source})"
        for name, source in declared
        if name not in MANIFEST and name.replace("-", "_") not in MANIFEST
    ]
    assert not missing, (
        "Dependencies missing from THIRD-PARTY.md: " + ", ".join(sorted(set(missing)))
    )


def test_no_forbidden_copyleft_library_is_integrated_in_tree():
    """ADR-0010: GPL/AGPL may only run as a separate program."""
    integrated = _requirement_names(ROOT / "api" / "requirements.txt")
    integrated += _package_names(ROOT / "web" / "package.json")
    forbidden = {"minio", "garage", "sftpgo", "nextcloud", "seafile", "pydio"}
    assert not forbidden & set(integrated)


def test_manifest_keeps_the_out_of_scope_section():
    text = (ROOT / "THIRD-PARTY.md").read_text(encoding="utf-8")
    assert "AGPL-3.0" in text and "out of scope" in text.lower()
