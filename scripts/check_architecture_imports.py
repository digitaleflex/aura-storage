#!/usr/bin/env python3
"""Architecture import guard for the modular monolith (#331, ADR-0004).

Rule: no module other than ``api/main.py`` may have a *top-level* import from
``api.main`` (or the relative ``.main``). Lazy imports inside a function are
allowed: extracted route modules resolve helpers through ``_main()`` exactly
so they can be imported before the composition root is complete.

Usage::

    python3 scripts/check_architecture_imports.py [--root PATH]

The optional ``--root`` makes the guard testable with a temporary tree.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path


def check(root: Path) -> list[str]:
    bad: list[str] = []
    api_dir = root / "api"
    if not api_dir.is_dir():
        return [f"{api_dir}: missing api directory"]
    for path in sorted(api_dir.rglob("*.py")):
        if path.name == "main.py":
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            bad.append(f"{path.relative_to(root)}:{exc.lineno}: syntax error")
            continue
        for node in tree.body:
            if not isinstance(node, ast.ImportFrom):
                continue
            is_root_import = node.level == 0 and node.module == "api.main"
            is_relative_import = node.level == 1 and node.module == "main"
            if is_root_import or is_relative_import:
                bad.append(
                    f"{path.relative_to(root)}:{node.lineno}: "
                    "top-level import from main"
                )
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
