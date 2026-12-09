# Rapport de série — S08 Responsive global

**Branche :** `feature/ui-responsive` (dérivée de `feature/ui-media-player`)
**Série :** S08 — revue de toutes les pages concernées
**Date :** 09 décembre 2026

## Méthode

Rendu réel de `profile_page()` avec données de test locales, capturé en Chromium headless aux 9 résolutions imposées. Mesure de `scrollWidth`/`clientWidth`, du fond calculé, du scroll initial, du hash, de la visibilité sidebar/barre basse et des hauteurs de cibles tactiles.

## Résultats

| Résolution | `scrollWidth` = `clientWidth` | Sidebar | Barre basse | `h1` |
|---|---|---|---|---|
| 360×800 | ✅ 360 | masquée | visible | 40 px |
| 375×812 | ✅ 375 | masquée | visible | 40 px |
| 390×844 | ✅ 390 | masquée | visible | 40 px |
| 430×932 | ✅ 430 | masquée | visible | 40 px |
| 768×1024 | ✅ 768 | visible | masquée | 40 px |
| 1024×768 | ✅ 1024 (corrigé) | visible | masquée | 51,2 px |
| 1280×800 | ✅ 1280 | visible | masquée | 64 px |
| 1440×900 | ✅ 1440 | visible | masquée | 64 px |
| 1920×1080 | ✅ 1920 | visible | masquée | 64 px |

## Corrections apportées

1. **Débordement de 5 px à 1024×768** : la colonne de graphiques restait à 320 px de sidebar, comprimant les 4 indicateurs sous leur largeur minimale. `.stats-layout` passe à une colonne dès 1100 px (au lieu de 900 px).
2. **Lien du menu « Autres actions »** (absolu, 220 px) débordait même `<details>` fermé : `.resume-menu:not([open]) a{display:none}`.
3. **Cibles tactiles** : filtres de bibliothèque, bascule liste/grille, onglets, boutons « Détails », actions de texte, `summary` du menu et lien de déconnexion du footer portés à **44 px minimum** sur mobile. Mesure finale à 390 px : aucune cible principale sous 44 px.

## Non-régression

Aucune media query correctrice ajoutée en fin de feuille sans réorganisation : les changements portent sur la composition (grille, menu, cibles). Sidebar et barre basse restent mutuellement exclusives ; le contenu occupe toute la largeur disponible.

## Tests

- `pytest tests/test_public_profile_sidebar.py` : **14 passed**.
- Playwright (navigation, bibliothèque, suppression) : **22 passed**, dont 2 tests Axe WCAG A/AA.
- Captures 9 résolutions : `docs/ui-refactor/evidence/after-s08/`.

## Points restants

- S09 : accessibilité transversale (piège de focus de la feuille « Plus », annonces live) et recherche du header.
