#!/usr/bin/env python3
"""Architecture import guard for the modular monolith (#331, ADR-0004, #350).

Rules:
1. No module other than ``api/main.py`` may import from ``api.main`` at ANY
   nesting depth: top-level and lazy (in-function) imports are both refused
   (M1). A small transitional allowlist (TRANSITIONAL_MAIN_IMPORT_ALLOWLIST
   below) covers shims scheduled for phase 2 or pending the M2 canonical-id
   migration; allowlisted files pass silently and are listed here:
   ``routes_public_pages.py`` (MainProxy, phase 2),
   ``routes_objects_transfers.py`` and ``routes_audio_classifications.py``
   (``_canonical_id``/``_object_scope`` pending M2), ``request_limits.py``
   (``_main_override`` test-patch shim, no import node).
2. No top-level circular imports among ``api`` modules.
3. Forbidden dependencies: low-level/infrastructure modules must not import
   HTTP route modules, the composition root, or the app factory at top level.

Usage::

    python3 scripts/check_architecture_imports.py [--root PATH]

The optional ``--root`` makes the guard testable with a temporary tree.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

# Transitional exemptions to rule 1 (M1 phase 2 / pending M2), by filename.
# Each entry must disappear with its phase; do not add new ones lightly.
TRANSITIONAL_MAIN_IMPORT_ALLOWLIST = {
    "routes_public_pages.py": "MainProxy delegating to api.main - phase 2",
    "routes_objects_transfers.py": "_canonical_id/_object_scope pending M2",
    "routes_audio_classifications.py": "_canonical_id/_object_scope pending M2",
    "request_limits.py": "_main_override test-patch shim (no import node)",
}


FORBIDDEN_SOURCES = {
    "db.py",
    "db_pg.py",
    "migrations.py",
    "dblock.py",
    "store.py",
    "s3.py",
    "config.py",
    "ids.py",
    "normalizers.py",
    "audit.py",
}


def _module_name(path: Path, api_dir: Path) -> str:
    rel = path.relative_to(api_dir)
    return ".".join(rel.with_suffix("").parts)


def _resolve_import(node: ast.ImportFrom, current: Path, api_dir: Path) -> str | None:
    if node.level == 0:
        return node.module
    # level==1 means from .foo import ... inside api/
    if node.level == 1 and node.module:
        return f"api.{node.module}"
    return None


def _iter_top_level_imports(tree: ast.Module):
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            yield node, _resolve_import(node, None, None)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield node, alias.name


def _is_main_import(node) -> bool:
    """True when an Import/ImportFrom node targets api.main (any alias form)."""
    if isinstance(node, ast.ImportFrom):
        if node.level == 1 and (
            node.module == "main" or (node.module or "").startswith("main.")
        ):
            return True
        if node.level == 1 and node.module is None and any(a.name == "main" for a in node.names):
            return True
        return bool(
            node.level == 0
            and node.module
            and (node.module == "api.main" or node.module.startswith("api.main."))
        )
    if isinstance(node, ast.Import):
        return any(
            a.name == "api.main" or a.name.startswith("api.main.")
            for a in node.names
        )
    return False


def check(root: Path) -> list[str]:
    bad: list[str] = []
    api_dir = root / "api"
    if not api_dir.is_dir():
        return [f"{api_dir}: missing api directory"]

    graph: dict[str, set[str]] = {}
    py_files = sorted(api_dir.rglob("*.py"))
    for path in py_files:
        mod = _module_name(path, api_dir)
        graph[mod] = set()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            bad.append(f"{path.relative_to(root)}:{exc.lineno}: syntax error")
            continue

        rel = path.relative_to(root)
        for node, resolved in _iter_top_level_imports(tree):
            if not resolved:
                continue
            # Rule 3: forbidden dependencies
            if path.name in FORBIDDEN_SOURCES and (
                resolved == "api.main" or resolved.startswith("api.routes") or resolved == "api.app_factory"
            ):
                bad.append(f"{rel}:{node.lineno}: forbidden dependency on {resolved}")

            # Build graph for rule 2
            if resolved.startswith("api."):
                dep = resolved.split(".", 2)[1]  # api.<mod>[...]
                dep_mod = dep
                if dep_mod in {p.stem for p in api_dir.glob("*.py")}:
                    graph.setdefault(mod, set()).add(dep_mod)

        # Rule 1: no import from api.main at any nesting depth (M1), except
        # api/main.py itself and the transitional allowlist by filename.
        if path.name != "main.py" and path.name not in TRANSITIONAL_MAIN_IMPORT_ALLOWLIST:
            top_level = {id(item) for item in tree.body}
            for node in ast.walk(tree):
                if not isinstance(node, (ast.Import, ast.ImportFrom)):
                    continue
                if not _is_main_import(node):
                    continue
                if id(node) in top_level:
                    bad.append(f"{rel}:{node.lineno}: top-level import from main")
                else:
                    bad.append(
                        f"{rel}:{node.lineno}: lazy import from main "
                        "(api.main) inside a function is forbidden"
                    )

    # Rule 2: cycles among top-level api modules
    visited: set[str] = set()
    stack: list[str] = []
    stack_set: set[str] = set()
    reported: set[tuple[str, ...]] = set()

    def dfs(n: str) -> None:
        visited.add(n)
        stack.append(n)
        stack_set.add(n)
        for d in sorted(graph.get(n, set())):
            if d not in visited:
                dfs(d)
            elif d in stack_set:
                i = stack.index(d)
                cycle = tuple(stack[i:] + [d])
                norm = tuple(sorted(cycle[:-1]))
                if norm not in reported:
                    reported.add(norm)
                    bad.append(f"api: top-level circular import: {' -> '.join(cycle)}")
        stack.pop()
        stack_set.remove(n)

    for m in sorted(graph):
        if m not in visited:
            dfs(m)

    return bad


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    bad = check(args.root.resolve())
    if bad:
        print("Architecture import violations:")
        for item in bad:
            print(f"  {item}")
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
