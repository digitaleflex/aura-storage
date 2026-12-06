#!/usr/bin/env python3
"""Propose a reclassification of the published catalogue, without writing.

Compares the stored public facets (``categorie-…`` / ``theme-…``) with the
current rules (#476) and writes a report: book, old labels, new proposal,
confidence and reasons. Nothing is modified in the database.

Usage (inside the API container):
    docker compose exec -T api python - < scripts/propose_reclassification.py
    docker compose exec -T api python - --csv rapport.csv < scripts/propose_reclassification.py
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("AURA_REPO_ROOT", str(Path(__file__).resolve().parents[1])))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_env_file = ROOT / ".env"
for _line in (_env_file.read_text(encoding="utf-8").splitlines() if _env_file.exists() else []):
    _line = _line.strip()
    if not _line or _line.startswith("#") or "=" not in _line:
        continue
    _key, _value = _line.split("=", 1)
    os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

if os.environ.get("S3_API_ACCESS_KEY"):
    os.environ.setdefault("AURA_S3_ACCESS_KEY", os.environ["S3_API_ACCESS_KEY"])
    os.environ.setdefault("AURA_S3_SECRET_KEY", os.environ["S3_API_SECRET_KEY"])
if os.environ.get("S3_DOMAIN"):
    os.environ.setdefault("AURA_S3_ENDPOINT", f"https://{os.environ['S3_DOMAIN']}")
if not os.environ.get("AURA_API_BACKEND") and os.environ.get("POSTGRES_USER"):
    from urllib.parse import quote_plus
    os.environ["AURA_API_BACKEND"] = "postgres"
    os.environ["AURA_API_DSN"] = (
        "postgresql://{u}:{p}@localhost:5432/{db}".format(
            u=quote_plus(os.environ["POSTGRES_USER"]),
            p=quote_plus(os.environ.get("POSTGRES_PASSWORD", "")),
            db=os.environ.get("POSTGRES_DB", "aura"),
        )
    )

from api.config import settings  # noqa: E402
from api.public_classification import (  # noqa: E402
    CATEGORY_LABELS, THEME_LABELS, classify_public_item,
)
from api.store import repo  # noqa: E402

AUDIO_TYPES = ("audio/mpeg", "audio/ogg", "audio/mp4", "audio/x-m4a", "audio/wav", "audio/flac", "audio/aac")


def _labels(tags: list[str]) -> tuple[str, list[str]]:
    category = next((tag[len("categorie-"):] for tag in tags if tag.startswith("categorie-")), "")
    themes = [tag[len("theme-"):] for tag in tags if tag.startswith("theme-")]
    return category, themes


def _fetch_rows(space_id: str) -> list:
    ph = "?" if settings.db_backend == "sqlite" else "%s"
    placeholders = ",".join(ph for _ in AUDIO_TYPES)
    rows = repo.conn.execute(
        f"SELECT o.id, o.display_name, COALESCE(f.name, '') AS folder_name "
        f"FROM objects o LEFT JOIN folders f ON f.id = o.folder_id "
        f"WHERE o.space_id = {ph} AND o.content_type IN ({placeholders}) "
        f"AND o.status = 'available' AND o.published_at IS NOT NULL "
        f"ORDER BY o.display_name",
        (space_id, *AUDIO_TYPES),
    ).fetchall()
    return [dict(row) for row in rows]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--space", default="Espace_init")
    parser.add_argument("--csv", default="", help="écrit aussi le rapport dans ce fichier CSV")
    args = parser.parse_args()

    space = next((s for s in repo.list_spaces() if s["name"] == args.space), None)
    if space is None:
        print(f"espace introuvable: {args.space}", file=sys.stderr)
        return 2
    rows = _fetch_rows(space["id"])
    if not rows:
        print("aucun livre audio publié")
        return 0

    tags_by_object = repo.list_tags_for_objects([row["id"] for row in rows])
    report = []
    changed = 0
    for row in rows:
        existing = tags_by_object.get(row["id"], [])
        old_category, old_themes = _labels(existing)
        proposal = classify_public_item(row["display_name"], row["folder_name"])
        new_category = proposal["category"] or ""
        new_themes = list(proposal["themes"])
        if old_category != new_category or sorted(old_themes) != sorted(new_themes):
            changed += 1
            report.append({
                "livre": row["display_name"],
                "ancienne_categorie": CATEGORY_LABELS.get(old_category, old_category),
                "nouvelle_categorie": CATEGORY_LABELS.get(new_category, "À valider" if new_category else ""),
                "anciens_themes": ", ".join(THEME_LABELS.get(x, x) for x in old_themes),
                "nouveaux_themes": ", ".join(THEME_LABELS.get(x, x) for x in new_themes),
                "confiance": proposal["confidence"],
                "a_valider": "oui" if proposal.get("needs_review") else "non",
                "raisons": ", ".join(proposal.get("reasons") or []),
            })

    print(f"espace={args.space} livres={len(rows)} propositions={changed} (aucune écriture)")
    for entry in report:
        print(
            f"  - {entry['livre']} | {entry['ancienne_categorie'] or '-'} → "
            f"{entry['nouvelle_categorie'] or '-'} | thèmes "
            f"{entry['anciens_themes'] or '-'} → {entry['nouveaux_themes'] or '-'} "
            f"| confiance={entry['confiance']}"
            + (" | À VALIDER" if entry["a_valider"] == "oui" else "")
        )
    if args.csv:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(report[0]) if report else ["livre"])
        writer.writeheader()
        writer.writerows(report)
        Path(args.csv).write_text(buffer.getvalue(), encoding="utf-8")
        print(f"rapport CSV écrit : {args.csv}")
    return 0


if __name__ == "__main__":
    try:
        _exit_code = main()
    finally:
        repo.close_pool()
    raise SystemExit(_exit_code)
