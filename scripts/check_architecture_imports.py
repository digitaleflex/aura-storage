#!/usr/bin/env python3
"""Architecture import guard for the modular monolith (#331, ADR-0004, #350).

Rules (top-level imports only; lazy imports inside functions are allowed):
1. No module other than ``api/main.py`` may import from ``api.main``.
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
            # Rule 1: no top-level import from api.main outside main.py
            if path.name != "main.py" and (resolved == "api.main" or resolved == "main"):
                bad.append(f"{rel}:{node.lineno}: top-level import from main")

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
