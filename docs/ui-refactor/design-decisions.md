# Décisions de design — Série S01 (Design System)

**Branche :** `feature/ui-design-system`
**Date :** 09 décembre 2026
**Portée :** portail public (`api/portal_assets/`, gabarits `api/public_ui.py`, `api/public_book.py`, `api/cover_jacket.py`). La console React `web/` n'est pas modifiée dans cette série.

---

## 1. Direction retenue

La direction **Dark Editorial SaaS — Premium Experience** du brief remplace, pour le portail public, la charte « Nuit & Aurore » livrée en `424e387` (#434). Il ne s'agit pas d'un correctif de la charte précédente mais d'une **nouvelle direction produit**, explicitement demandée.

| Rôle | Jeton | Ancien | Nouveau |
|---|---|---|---|
| Fond principal | `--nuit` | `#0E0D12` | `#0B0B0D` |
| Barres / menu | `--nuit-2` | `#0A090D` | `#0B0B0D` |
| Surface principale | `--encre` | `#17161D` | `#17171B` |
| Surface secondaire | `--encre-2` | `#1C1B22` | `#25252B` |
| Puces / champs | `--graphite` | `#24222C` | `#25252B` |
| Filets / rails | `--graphite-2` | `#2E2C37` | `#303036` |
| Bordures marquées | `--graphite-3` | `#3A3845` | `#3D3D45` |
| Séparateur | `--line` | **absent** (17 usages invalides) | `#303036` |
| Texte principal | `--craie` | `#F4F1EA` | `#FFFFFF` |
| Texte secondaire | `--brume` | `#A9A6B4` | `#A1A1AA` |
| Accent | `--aurore` | `#FF7A45` | `#F97316` |
| Survol accent | `--aurore-vif` | `#FF8A5C` | `#FB923C` |
| Accent textuel | `--aurore-pale` | `#FFB08F` | `#FDBA74` |

Les noms de jetons sont conservés : le diff reste limité à `:root` et aux valeurs littérales, sans renommage massif dans les gabarits.

### Couleurs fonctionnelles conservées

`--lilas` (Premium), `--menthe` (succès / gratuit), `--or` (signal neutre), `--alerte` / `--alerte-fond`, `--ok-fond` restent inchangées : elles ne sont pas concernées par la direction et leurs contrastes sont déjà validés.

---

## 2. Typographie

- Geist Sans n'est **pas présent** dans le dépôt. Le charger depuis un CDN violerait la CSP (`font-src 'self'`) et introduirait une dépendance réseau.
- **Inter** est déjà embarquée (`api/portal_assets/inter-var.woff2`, licence OFL) et couvre tous les usages. `--display` et `--sans` utilisent donc Inter en premier, avec `system-ui` en repli.
- La déclaration `@font-face` de Bricolage Grotesque est retirée de `portal.css` (plus aucun usage dans le portail). Le fichier TTF sous `api/fonts/` reste utilisé par `api/cover_jacket.py` pour les jaquettes générées : **aucune régression visuelle** sur ces images.
- `api/cover_jacket.py::CRAIE` passe de `(0xF4,0xF1,0xEA)` à `(0xFF,0xFF,0xFF)` pour rester aligné sur le texte principal.

---

## 3. Contrastes WCAG 2.1 (calculés)

| Couple | Ratio | Verdict |
|---|---|---|
| `#FFFFFF` sur `#0B0B0D` | 19,66:1 | AAA |
| `#A1A1AA` sur `#0B0B0D` | 7,67:1 | AAA |
| `#FFFFFF` sur `#17171B` | 17,88:1 | AAA |
| `#A1A1AA` sur `#17171B` | 6,97:1 | AA |
| `#F97316` sur `#0B0B0D` | 7,02:1 | AAA |
| `#0B0B0D` sur `#F97316` (texte sur bouton) | 7,02:1 | AAA |
| `#FDBA74` sur `#0B0B0D` | 11,66:1 | AAA |
| `#9EE6D6` sur `#16302C` | 9,87:1 | AAA |
| `#FF8A80` sur `#3A1D1D` | 6,70:1 | AA |
| `#B9A6FF` sur `#0B0B0D` | 9,33:1 | AAA |

Règle conservée : **le texte sur bouton orange reste `--nuit`, jamais blanc.**

---

## 4. Focus et mouvements

- `:focus-visible` global : 2 px, offset 2 px (au lieu de 3 px / 3 px), conformément à la charte documentée.
- Variantes historiques alignées : `.skip-link`, `.book-card a`, `.player-bar`.
- `--line` est maintenant défini : les 17 bordures du bloc « Mon écoute » (`.goal-block`, `.figures-grid li`, `.library-tabs .tab`, `.bookmark-item`, `.listen-item`, `.profile-more-sheet`, …) deviennent visibles.
- Nouveaux jetons d'espacement (`--space-1` à `--space-8`) et de durée (`--t-fast`, `--t-base`) disponibles pour les séries suivantes.
- `prefers-reduced-motion: reduce` conservé et non modifié.

---

## 5. Valeurs littérales migrées

| Emplacement | Ancien | Nouveau |
|---|---|---|
| `portal.css` `.google-button:hover`, `.search-form button:hover`, `.icon-button.main:hover` | `#FFFFFF` | `var(--craie)` |
| `.topbar`, `.fav-button` | `rgba(14,13,18,.88 / .72)` | `rgba(11,11,13,.88 / .72)` |
| `.goal-ring-fg.is-reached`, `.figure-note.up` | `#6ee7a8` | `var(--menthe)` |
| `.cal-day` niveaux 1–3 | `rgba(255,122,69,…)` | `rgba(249,115,22,…)` |
| `.cal-day.level-4` | `#ff7a45` | `var(--aurore)` |
| `.favorite-heart[aria-pressed]`, `.profile-sidebar-link-danger` | `#ff8a60` | `var(--aurore-vif)` |
| `.profile-bottombar` | `rgba(10,9,13,.97)` | `rgba(11,11,13,.97)` |
| `dialog::backdrop` | `rgba(5,4,8,.7)` | `rgba(0,0,0,.7)` |
| Jaquettes de repli | `rgba(255,140,90,.45)` | conservé (dégradé neutre chaud, indépendant du texte) |

Les superpositions `rgba(255,255,255,.0x)` du bloc « Mon écoute » sont conservées : elles sont neutres et fonctionnent sur toute base sombre. Leur migration vers des jetons sera faite dans la série S05 (statistiques), où elles sont réellement restructuring.

---

## 6. Marque et métadonnées

- Logo SVG inline (`public_ui.py:51-54`), `portal_assets/icon.svg`, `manifest.webmanifest` et `<meta name="theme-color">` alignés sur `#0B0B0D` / `#F97316`.
- Le test `tests/test_public_portal.py::test_stylesheet_follows_the_dark_editorial_charter` remplace l'ancien test de charte. Il vérifie les jetons, l'absence de `prefers-color-scheme`, la présence d'Inter et l'absence de polices héritées. **Ce test a été modifié intentionnellement** : c'est un changement de direction validé, pas une régression masquée.

---

## 7. Périmètre et points restants

### Fait dans S01a
- tokens et palette, typographie, focus, `--line`, valeurs littérales, marque, test de charte.

### À faire dans S01b (composants de base)
- primitives de boutons/inputs/badges/cartes uniformisées, skeleton, toast, empty state, dialog.
- aucun style global destructif ; vérification des captures desktop/mobile.

### Divergence assumée
La console React (`web/src/styles.css`, `web/tokens.json`) conserve la palette « Nuit & Aurore ». Le portail public et la console auront donc des accents différents jusqu'à une décision produit séparée. Aucun fichier `web/` n'est modifié ici pour éviter une régression sur l'admin et les transferts.
