# Qualité du code — outils, règles et chiffres de départ

Mise en place le 2026-11-23 (phase 0 de `ROADMAP-2026-11.md`). **Aucun changement du
comportement de l'application** : on ajoute des contrôles, on ne réécrit rien.

Mise à jour 2026-11-28 (#350) : ratchets mesurés, garde-fous d'architecture étendus,
job CI PostgreSQL, seuil de couverture initial justifié par baseline.

## Principe : bloquer ce qui est propre, compter le reste

- **Bloquant** : une règle qui passe déjà sur tout le dépôt. Elle ne peut plus régresser.
- **Avertissement** : une règle qui trouve encore des cas. Elle est **comptée** dans le
  résumé du run CI et réduite petit à petit, jamais d'un coup.
- **Plafond (« cliquet »)** pour le web : le nombre d'avertissements ESLint ne peut pas
  augmenter (`--max-warnings` dans `web/package.json`). Quand on en corrige, on **baisse**
  le plafond dans la même PR.

## Les contrôles

| Contrôle | Où | Statut |
|---|---|---|
| `lint-python` : ruff, règles de `pyproject.toml` (syntaxe, noms non définis, défauts modifiables, comparaisons fautives, modernisations sûres promues à 0) | `.github/workflows/quality.yml` | **bloquant** |
| `lint-web` : ESLint (dont `react-hooks/rules-of-hooks`) | idem | **bloquant** sur les erreurs et sur toute hausse des avertissements |
| Architecture imports : pas d'import top-level depuis `api.main`, pas de cycle top-level `api`, dépendances interdites infra→routes | `scripts/check_architecture_imports.py`, `tests/test_architecture_guard.py` | **bloquant** |
| Ratchet dette : régression Ruff advisory / mypy interdite vs baseline | `scripts/check_quality_ratchet.py`, `docs/engineering/quality-debt-baseline.json` | **local/CI script** (exécuter avant PR) |
| ruff, règles avancées (imports inutilisés, modernisation, simplifications) | `.github/workflows/quality.yml` | avertissement (compte par règle) |
| mypy sur `api/` | `pyproject.toml` + CI | avertissement, ratchet par domaine (`check_untyped_defs` sur modules propres) |
| Tests PostgreSQL opt-in | `.github/workflows/quality.yml` job `postgres-tests` | **bloquant** dans ce job |
| `audit` : `pip-audit` et `npm audit` | `.github/workflows/quality.yml` | **bloquant** |
| `coverage` : couverture des tests API | `pyproject.toml` `[tool.coverage.report].fail_under` + job CI | seuil ratchet local, rapport CI informatif |
| Dependabot : mises à jour groupées, une PR par semaine et par domaine | `.github/dependabot.yml` | PR ordinaires, rien n'est fusionné automatiquement |
| `.editorconfig` | racine | réglages de base des éditeurs |

`react-hooks/rules-of-hooks` aurait attrapé le plantage de la page Partages (un hook
appelé après un `return` anticipé) : sur l'ancienne version du fichier, il signale
l'erreur à la ligne 69.

## Les lancer en local

```bash
# Python (depuis la racine, venv recommandé)
.venv/bin/python -m pip install -r api/requirements-dev.txt -r audiobook/requirements.txt
.venv/bin/python -m ruff check api audiobook scripts tests        # bloquant
.venv/bin/python scripts/check_architecture_imports.py            # bloquant
.venv/bin/python scripts/check_quality_ratchet.py                 # ratchet dette
.venv/bin/python -m mypy                                          # avertissement, ratchet
```

```bash
# Couverture (baseline SQLite in-memory, même env que CI)
AURA_API_ADMIN_PASSWORD=ci-dummy-password \
AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 \
AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 \
AURA_S3_ENDPOINT=https://127.0.0.1:9 \
AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 \
.venv/bin/python -m pytest tests/ -q --timeout=45 --cov=api --cov=audiobook
```

```bash
# Tests PostgreSQL opt-in (base jetable)
AURA_TEST_PG_DSN=postgresql://.../aura_ci \
AUDIOBOOK_TEST_DSN=postgresql://.../aura_ci \
.venv/bin/python -m pytest tests/test_pg_parity.py tests/test_pg_pool.py \
  tests/test_repository_parity.py tests/audiobook_service -q --timeout=60
```

```bash
# Web
cd web && npm ci && npm run lint
```

## Chiffres de départ (2026-11-23, `main` au commit 52193e4)

| Mesure | Valeur |
|---|---:|
| ruff bloquant (api, audiobook, scripts, tests) | 0 problème |
| ESLint, erreurs | 0 |
| ESLint, avertissements | 18 (plafond fixé à 18) |
| ruff avancé, avertissements | 1 084, dont 485 imports inutilisés (presque tous dans `audiobook/`) |
| mypy sur `api/` | 33 points, 5 fichiers |
| Fonctions Python annotées (`->`) | 565 sur 1 001 |

## Baseline #350 (2026-11-28, fichiers Python trackés `api/ audiobook/ scripts/ tests/`)

Source : `docs/engineering/quality-debt-baseline.json`.

| Mesure | Valeur | Note |
|---|---:|---|
| Ruff bloquant | 0 | 9 règles UP promues depuis l'advisory (à 0) |
| Ruff advisory (total) | 1212 | Ratchet: pas de régression au-dessus de la baseline |
| Ruff F401 (imports inutilisés) | 550 | Cible prioritaire, correctif majoritairement mécanique |
| Ruff UP045 (Optional -> X \| None) | 263 | Cible modernisation, par paquet |
| Ruff SIM117 (with imbriqués) | 112 | Cible simplification, par paquet |
| Ruff B008 (call in default) | 95 | À traiter au cas par cas (FastAPI Depends déjà autorisé) |
| mypy erreurs (`api/`) | 106 | 21 fichiers avec erreurs, 65 fichiers vérifiés |
| mypy modules propres `check_untyped_defs` | 44 | Ratchet domaine dans `pyproject.toml` |
| Couverture `api+audiobook` (SQLite in-memory) | 66.00% | Mesure indicative; seuil ratchet `fail_under=60` |
| Tests PostgreSQL en CI | job `postgres-tests` | `test_pg_parity`, `test_pg_pool`, `test_repository_parity`, `tests/audiobook_service` |

## Plan de réduction de dette quantifié (#350)

| Axe | Baseline 2026-11-28 | Cible prochaine itération | Mécanisme |
|---|---:|---:|---|
| Ruff advisory total | 1212 | <= 1100 | Corriger par famille, PR dédiée par règle/paquet |
| Ruff F401 | 550 | <= 350 | `ruff --select F401 --fix` par paquet, revue tests |
| Ruff UP045/UP006/UP035... | 301 (UP) | <= 220 | Modernisation py312 par paquet |
| mypy erreurs | 106 | <= 80 | Corriger modules extraits/routes; pas de refactor main massif |
| mypy check_untyped_defs | 44 modules | +8 modules propres | Ajouter overrides quand un module devient propre |
| Couverture | 66.00% (fail_under 60) | 67% après stabilisation | Remonter `fail_under` uniquement sur mesure CI stable |

Règles de promotion Ruff: quand une règle advisory atteint 0 sur la baseline trackée,
l'ajouter à `[tool.ruff.lint].select`, retirer de la liste advisory CI, et mettre à
jour `docs/engineering/quality-debt-baseline.json`.

## Comment réduire la dette

1. Choisir **une règle** ou **un domaine** et la corriger partout.
2. Lancer `python3 scripts/check_quality_ratchet.py` avant PR.
3. Quand un compte tombe à zéro, **promouvoir** la règle au bloquant dans `pyproject.toml`.
4. Mettre à jour `docs/engineering/quality-debt-baseline.json` dans la même PR de réduction.
5. Côté web, baisser `--max-warnings` au nouveau compte.

## Ce qui n'est pas encore fait (à décider / itérations suivantes)

- Formateur automatique (ruff format, Prettier) : réécriture massive, PR dédiée.
- Mypy plus strict (`disallow_untyped_defs`) sur domaines déjà propres, après réduction des 106 points.
- Complexité cyclomatique : ajouter un rapport (radon/ruff C901 advisory) puis seuil sur fonctions métier sensibles.
- Couverture par domaine : séparer `api`/`audiobook` et ajouter seuils distincts quand la baseline CI est stable.
- Promouvoir le ratchet `scripts/check_quality_ratchet.py` en job CI bloquant dédié après stabilisation.
