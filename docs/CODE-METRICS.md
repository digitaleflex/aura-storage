# Chiffres réconciliés du dépôt

> Généré le 2026-12-15T21:35:53Z par `scripts/regenerate-doc-metrics.py`. Source de vérité fonctionnelle : [`ETAT-DES-FONCTIONNALITES.md`](ETAT-DES-FONCTIONNALITES.md). Ce snapshot remplace les chiffres des documents historiques (`output/STRUCTURED_MAP.md`, `docs/API-ROUTES-AUDIT.md`, `docs/ISSUES-AUDIT-2026-11.md`).

| Indicateur | Valeur régénérée | Méthode |
|---|---:|---|
| Routes HTTP (api + audiobook) | 283 | AST via scripts/audit_backend.py --json (routeurs api/routes_*.py, api/main.py, audiobook/**) |
| Fonctions de test Python | 1119 | AST de `tests/test_*.py` (la suite collecte les paramétrisations, donc davantage de cas) |
| Fichiers de test frontend | 17 | `web/src/**/*.test.ts(x)` |
| Cas de test frontend | 159 | occurrences de `it(`/`test(` dans ces fichiers |

## États relevés dans la source de vérité

| État | Lignes |
|---|---:|
| Implémenté | 53 |
| Non exécuté | 1 |
| Non vérifié | 1 |
| Ouvert | 3 |
| Partiel | 4 |

Les statuts ci-dessus décrivent des **lignes de tableau** et non des issues GitHub : le suivi d'exécution reste le tracker. Aucun de ces chiffres n'est saisi à la main dans les documents historiques.
