# Rapport de série — S11 Tests de régression

**Branche :** `feature/ui-regression-tests` (dérivée de `feature/ui-performance`)
**Série :** S11 — validation de l'ensemble des séries S01–S10
**Date :** 09 décembre 2026

## Commandes exécutées et résultats

| Commande | Résultat |
|---|---|
| `.venv/bin/python -m pytest tests/ -q --timeout=45` | **1083 passed, 47 skipped** |
| `.venv/bin/python -m ruff check api audiobook scripts tests` | **All checks passed** |
| `python3 scripts/check_architecture_imports.py` | `ok` |
| `python3 scripts/check_quality_ratchet.py` | **0 avertissement** (baseline 220) |
| `cd web && npm run lint` | **0 erreur, 0 avertissement** |
| `cd web && npm run test:unit` | **15 fichiers, 111 tests passés** |
| `cd web && npm run build` | **build OK** (avertissement de taille de chunk préexistant) |
| `cd web && npx playwright test e2e/profile-sidebar.spec.ts e2e/library-manager.spec.ts e2e/account-delete.spec.ts` | **23 passed**, dont 2 tests Axe WCAG A/AA |

## Couverture ajoutée par la refonte

- `tests/test_public_profile_sidebar.py` : ancres, ordre de lecture, compteurs, bloc de bienvenue, carte de reprise, toolbar de bibliothèque, statistiques, zone sensible, feuille mobile.
- `tests/test_player_enhancements.py` : persistance de progression et raccourcis.
- `tests/test_portal_profile_performance.py` : absence de requête redondante, taille des assets.
- `web/e2e/library-manager.spec.ts` : recherche, tri, vues, filtres, détails, overflow mobile.
- `web/e2e/account-delete.spec.ts` : double confirmation, annulation, overflow mobile.
- `web/e2e/profile-sidebar.spec.ts` : 2 tests ajoutés (absence de saut initial, largeur desktop) + 1 test de piège de focus.

## Limites de l'environnement

Les autres specs `web/e2e/*` (admin, transferts, fichiers) exigent une API uvicorn sur `:8081` et Vite sur `:5173` avec données d'authentification ; elles ne sont pas exécutées dans ce harnais et restent couvertes par leur CI dédiée (`web.yml`). Aucun test existant n'a été désactivé pour faire passer la suite.

## Résultat

Aucune régression fonctionnelle détectée sur les flux vérifiables : navigation, onglets, recherche/filtres/tri, détails, suppression de compte, statistiques, lecteur, responsive desktop/mobile et accessibilité clavier.

## Points restants

- S12 : intégration des branches validées dans `integration/ui-redesign` puis PR finale vers `main`.
