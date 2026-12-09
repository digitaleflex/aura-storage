# Rapport de série — S02 Layout et navigation

**Branche :** `feature/ui-layout` (dérivée de `feature/ui-design-system`)
**Série :** S02 — dépend de S01 (voir `design-decisions.md`)
**Date :** 09 décembre 2026

## Tâches terminées

1. Contenu élargi : `.profile-shell` 760 px → 1440 px, padding 28–36 px, sidebar 220 → 250 px, gap 24 px.
2. `.profile-content` en grille 12 colonnes : reprise (8) et compte (4) côte à côte sur grand écran, pleine largeur ≤ 1100 px et sur mobile.
3. Sidebar regroupée : « Vue d’ensemble », « Mon espace », « Compte » ; ancres et ordre de lecture inchangés ; état actif accenté à l’orange.
4. Correction du saut initial : `library-tabs.js` ne réécrit plus l’URL lors de l’activation initiale ; `profile-nav.js` confirme le hash au premier événement de scroll (course animation/ancre).
5. Breakpoint de la feuille « Plus » aligné sur le CSS (641 px au lieu de 900 px).
6. Barre mobile : `scroll-padding-bottom`, safe-area, padding bas du shell porté à 104 px.
7. Lien « Retour à la bibliothèque » corrigé vers `/bibliotheque`.
8. Deux tests E2E ajoutés : absence de saut/hash au chargement, largeur desktop effective.

## Fonctionnalités préservées

Toutes les ancres (`#reprendre`, `#compte`, `#stats`, `#progres`, `#bibliotheque`, `#panel-*`, `#supprimer`), les cinq onglets ARIA, les formulaires POST, la navigation latérale et la barre basse (5 destinations + feuille « Plus »).

## Résultats

| Résolution | `scrollWidth` | Fond calculé | `scrollY` initial | Hash initial |
|---|---|---|---|---|
| 1440×900 | 1440 | `rgb(11,11,13)` | 0 | vide |
| 1280×800 | 1280 | `rgb(11,11,13)` | 0 | vide |
| 768×1024 | 768 | `rgb(11,11,13)` | 0 | vide |
| 390×844 | 390 | `rgb(11,11,13)` | 0 | vide |

La barre mobile est bien `position:fixed` (top 777 / bottom 844 dans un viewport de 844 px) : son apparence au milieu des captures « fullPage » est un artefact de Chromium, pas un défaut de layout.

## Tests

- `pytest tests/test_public_profile_sidebar.py tests/test_public_portal.py tests/test_public_portal_a11y.py` : **114 passed**.
- `playwright test e2e/profile-sidebar.spec.ts` : **15 passed** (deux exécutions consécutives), dont 2 tests Axe WCAG A/AA.
- Captures : `docs/ui-refactor/evidence/after-s02/`.

## Points restants

- S03 : bloc de bienvenue et carte de reprise immersive.
- S04 : recherche, filtres, tri, vues et détails de la bibliothèque.
- La recherche du header pointe encore vers `/bibliotheque#recherche` : elle sera branchée sur la recherche de la bibliothèque du profil en S04.
