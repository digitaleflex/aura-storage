# Garde-fous qualité (#350)

## État au 2026-12-02

- Baseline dette: `docs/engineering/quality-debt-baseline.json`.
- Documentation: `docs/engineering/QUALITE.md`.
- Baseline tests/refactor: `docs/engineering/refactor-baseline-2026-11-26.md`.

## Garde-fous en place

- **Ruff bloquant**: règles `pyproject.toml` (`[tool.ruff.lint].select`), 0 violation.
- **Ruff advisory ratchet**: `scripts/check_quality_ratchet.py` compare les comptes advisory à la baseline; toute régression échoue. La baseline inclut désormais `C901` (complexité cyclomatique) comme garde-fou advisory. `PLW1510` a été ramené à 0 sur les fichiers trackés non-chauds (2026-12-02).
- **Promotion Ruff**: 9 règles UP promues au bloquant le 2026-11-28 (`UP004,UP008,UP010,UP011,UP018,UP019,UP024,UP025,UP034`), car à 0.
- **Mypy progressif**: `pyproject.toml` garde `check_untyped_defs=false` globalement; 44 modules propres ont un override `check_untyped_defs=true`. Ratchet mypy via `scripts/check_quality_ratchet.py`.
- **Architecture**: `scripts/check_architecture_imports.py` bloque imports top-level depuis `api.main`, cycles top-level `api`, et dépendances interdites infra→routes/app_factory. Tests: `tests/test_architecture_guard.py`.
- **Couverture**: `[tool.coverage.report].fail_under=60` dans `pyproject.toml`, baseline mesurée 66.00% (SQLite in-memory, 2026-11-28, mesure indicative).
- **PostgreSQL CI**: job `postgres-tests` dans `.github/workflows/quality.yml` exécute `test_pg_parity.py`, `test_pg_pool.py`, `test_repository_parity.py`, `tests/audiobook_service` avec service PostgreSQL.

## Plan de réduction quantifié

| Axe | Baseline 2026-11-29 | Mesure 2026-12-02 | Cible prochaine itération | Comment |
|---|---:|---:|---:|---|
| Ruff advisory total | 679 | 152 | <= 140 | PRs par règle/paquet, `check_quality_ratchet.py` |
| B008 | 92 | 91 | <= 80 | appels implicites FastAPI `Depends`/`Query` majoritairement dans hot files; corrections sûres hors hot files uniquement |
| B017 | 3 | 0 | 0 (maintenir) | exceptions précises dans les tests |
| C901 complexité | 53 | 48 | <= 45 | refactors ciblés sur fonctions métier sensibles; baseline ratchetée (+1 observé dans le worktree dirty, à résorber) |
| F401 | 0 | 0 | 0 (maintenir) | règle promue/maintenue à zéro |
| F841 | 1 | 0 | 0 (maintenir) | variable locale inutilisée éliminée dans tests |
| PLW1510 | 11 | 0 | 0 (maintenir) | `subprocess.run(..., check=False)` explicite dans fichiers non-chauds trackés |
| PLW2901 | 3 | 0 | 0 (maintenir) | variables de boucle renommées dans le worktree tracké |
| PLW0603 | 14 | 13 | <= 10 | `global` évité par état mutable encapsulé; seulement quand clair |
| SIM102 | 2 | 0 | 0 (maintenir) | `if` imbriqués combinés |
| SIM105 | 57 | 0 | 0 (maintenir) | `contextlib.suppress` appliqué; plus aucune violation trackée |
| SIM115 | 1 | 0 | 0 (maintenir) | context manager pour ouverture fichier test |
| SIM117 | 112 | 0 | 0 (maintenir) | `with` imbriqués combinés dans fichiers non-chauds |
| SIM118 | 1 | 0 | 0 (maintenir) | `key in dict` direct |
| UP031 | 2 | 0 | 0 (maintenir) | f-strings à la place de `%` formatting |
| UP035 | 5 | 0 | 0 (maintenir) | imports `collections.abc` dans modules non-chauds |
| UP045 | 263 | 0 | 0 (maintenir) | `Optional[X]` -> `X | None` appliqué mécaniquement sur `api/db.py`, `api/db_pg.py`, `api/object_query.py`, `api/folder_shares.py` (ruff --fix) |
| Mypy erreurs | 73 (23 fichiers) | 64 (20 fichiers) | <= 55 | corriger domaines extraits/routes, pas de refactor main massif |
| Modules mypy stricts | 44 | 44 | +8 | ajouter override quand module propre |
| Couverture | 66.00% / fail_under 60 | 66.00% / 60 | 67% | remonter seuil après mesure stable |

## Commandes

```bash
.venv/bin/python -m ruff check api audiobook scripts tests
.venv/bin/python scripts/check_architecture_imports.py
.venv/bin/python scripts/check_quality_ratchet.py
.venv/bin/python -m mypy
AURA_API_ADMIN_PASSWORD=ci-dummy-password \
AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 \
AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 \
AURA_S3_ENDPOINT=https://127.0.0.1:9 \
AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 \
.venv/bin/python -m pytest tests/ -q --timeout=45 --cov=api --cov=audiobook
```

## Reste à faire pour clore complètement #350

- Exécuter le job PostgreSQL en CI sur une PR/réelle exécution (workflow ajouté, non exécuté localement faute de DSN jetable).
- Réduire effectivement la dette (les ratchets empêchent la régression; la baisse demande des PRs dédiées).
- Cibler les 48 violations `C901` trackées sur fonctions métier sensibles (priorité lifecycle/transfers/auth) et réduire par extraction testée.
- Étendre les tests de concurrence lifecycle/transfers sur scénarios critiques supplémentaires (certains existent déjà; compléter selon risques).
- Promouvoir `check_quality_ratchet.py` en job CI bloquant dédié après validation (le script existe; il faut le brancher comme gate CI dédié une fois la dette stabilisée).
