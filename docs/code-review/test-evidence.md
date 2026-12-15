# AURA — Preuves de test

Commandes réellement exécutées pendant la revue, avec leurs résultats. Aucune valeur n'est inventée.

## Environnement

- Python : 3.14 (`/home/aura-admin/aura-storage/.venv`), exécution dans un worktree de `integration/ui-redesign`.
- Node : toolchain du dépôt, lockfile `web/package-lock.json` (inchangé par la branche : `git diff main...HEAD -- web/package.json` vide).
- Navigateur : Chromium Playwright 1255 (headless), polices et bibliothèques système fournies.
- Base : SQLite `:memory:` pour pytest ; identifiants S3 factices.

## 1. Contrôles statiques

```text
$ .venv/bin/ruff check api audiobook scripts tests
All checks passed!

$ .venv/bin/python scripts/check_architecture_imports.py
ok

$ .venv/bin/python scripts/check_quality_ratchet.py
Ruff advisory: 220 (baseline 220)
mypy: 61 errors in 20 files (baseline 64)
Quality ratchet OK
```

## 2. Tests Python

```text
$ .venv/bin/python -m pytest tests/ -q --timeout=45        # commit fe33602
1084 passed, 46 skipped, 1 warning in 249.45s

$ .venv/bin/python -m pytest tests/test_public_profile_sidebar.py \
    tests/test_public_portal.py tests/test_player_enhancements.py \
    tests/test_portal_profile_performance.py -q --timeout=45   # commit 5391826
117 passed, 1 warning in 36.32s
```

Le rapport de série annonce 1083 passed / 47 skipped ; l'écart est une différence d'environnement (skips conditionnels), pas une régression (voir AURA-REV-003).

## 3. Frontend web

```text
$ npm run lint
> eslint . --max-warnings=0          # 0 erreur, 0 avertissement

$ npx tsc --noEmit
(sortie vide, code 0)

$ npm run test:unit
Test Files  15 passed (15)
Tests       111 passed (111)

$ npm run build
✓ built in 5.57s
(!) Some chunks are larger than 600 kB after minification.   # avertissement préexistant
```

## 4. Tests E2E Playwright

```text
$ npx playwright test e2e/profile-sidebar.spec.ts e2e/library-manager.spec.ts e2e/account-delete.spec.ts
23 passed (16.0s)
```

Inclut les contrôles axe WCAG 2.1 A/AA (aucune violation critique ou sérieuse).

## 5. Console / réseau

Non applicables aux specs autonomes (`setContent`) ; aucune erreur de page relevée pendant les captures réelles de `/profil` (routes locales uniquement, pas d'appel réseau externe).

## 6. Non exécuté

- CI GitHub Actions (`web.yml`, workflow backend) : non consultable dans cet environnement.
- Tests E2E admin/transferts : exigent API + Vite locaux et des identifiants.
- Lecteur d'écran réel.
