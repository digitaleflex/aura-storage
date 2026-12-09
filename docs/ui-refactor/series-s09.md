# Rapport de série — S09 Accessibilité et micro-interactions

**Branche :** `feature/ui-polish` (dérivée de `feature/ui-responsive`)
**Série :** S09 — dépend de S01–S08
**Date :** 09 décembre 2026

## Tâches terminées

1. Feuille « Plus » mobile : `role="dialog" aria-modal="true"` et libellé accessible, **piège de focus** (Tab / Shift+Tab) dans la feuille, focus rendu au `<summary>` à la fermeture (Échap, backdrop, lien, clic extérieur). Le verrouillage de scroll reste synchronisé via l'événement `toggle`.
2. Recherche du header : nouveau paramètre `search_href` de `site_header()`, valeur par défaut inchangée pour les autres pages ; `/profil` pointe désormais vers `/profil#bibliotheque`, où se trouve la recherche réelle (S04).
3. Focus visible 2 px / offset 2 px et `prefers-reduced-motion` déjà uniformisés en S01, conservés.
4. Nouveaux tests : contrat ARIA de la feuille, cible de recherche du header, piège de focus dans Playwright.

## Non retenu (documenté)

- Le double modèle de focus des suggestions (`common.js:342-359`, `links[idx].focus()` **et** `aria-activedescendant`) concerne toutes les pages du portail ; le modifier ici risquerait une régression hors périmètre `/profil`. À traiter dans une série dédiée au catalogue.
- Les 371 cellules du calendrier restent `aria-hidden` avec un `role="img"` portant un résumé verbal complet (`calendar.js` donne le détail au pointeur/tactile). Rendre chaque jour focusable créerait 371 arrêts clavier ; le résumé reste accessible aux lecteurs d'écran.

## Contrôles

- `ruff` OK ; `pytest` ciblé : **112 passed** ; Playwright : **23 passed** (dont 2 tests Axe WCAG A/AA).
- Le test Axe mobile ouvre désormais la feuille « Plus » : le dialogue est audité avec son contenu réel.

## Points restants

- S10 : performance (requête redondante de listes, CSS/JS élagués).
- S11 : tests de régression complets.
