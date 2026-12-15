# AURA — Validation visuelle

**Page contrôlée :** `/profil` (profil public, `#bibliotheque`), rendue depuis le code de `integration/ui-redesign` (`5391826`), avec données de démonstration réalistes (reprise, 5 onglets renseignés, objectif, chiffres, calendrier).
Navigateur : Chromium (Playwright 1255), polices locales. Captures archivées dans `docs/code-review/screenshots/`.

## 1. Résolutions contrôlées

| Résolution | Débordement horizontal | Navigation | Contenu principal |
|---|---|---|---|
| 360 × 800 | 0 px | barre basse | une colonne, 328 px |
| 375 × 812 | 0 px | barre basse | une colonne, 343 px |
| 390 × 844 | 0 px | barre basse | une colonne, 358 px |
| 430 × 932 | 0 px | barre basse | une colonne, 398 px |
| 768 × 1024 | 0 px | sidebar | 250 px + 438 px |
| 1024 × 768 | 0 px | sidebar | 250 px + 688 px |
| 1280 × 800 | 0 px | sidebar | 250 px + 934 px |
| 1440 × 900 | 0 px | sidebar | 250 px + 1094 px |
| 1920 × 1080 | 0 px | sidebar | contenu plafonné à 1440 px |

Mesure : `document.documentElement.scrollWidth - window.innerWidth`.

## 2. Points vérifiés sur les captures

- Pas de scroll horizontal non prévu, aucune carte écrasée, aucun menu coupé.
- Bascule cohérente : barre basse jusqu'à 640 px inclus, sidebar au-dessus.
- Sidebar 250 px : le contenu conserve une largeur utile > 900 px à 1280 et 1440.
- Contenu centré et plafonné à 1440 px sur 1920 (pas d'étirement).
- Carte « Reprendre l'écoute » : deux colonnes sur desktop/tablette, empilée en mobile.
- Feuille « Plus » ouverte à 390 px : lisible, fermable (Échap, fond assombri), pas de débordement.

## 3. États interactifs inspectés

Normal, hover desktop, focus clavier, active, disabled (bouton de confirmation de suppression tant que « SUPPRIMER » n'est pas saisi), loading (chargement progressif de la bibliothèque), success/error (messages `notice`), empty (états vides de la bibliothèque). Les captures ne montrent que l'état normal ; les autres états sont couverts par les tests Playwright.

## 4. Accessibilité

`@axe-core/playwright`, tags `wcag2a`, `wcag2aa` :
- `/profil` desktop : aucune violation critique ou sérieuse.
- `/profil` mobile, feuille « Plus » ouverte : aucune violation critique ou sérieuse.

## 5. Conformité visuelle au cahier

- Palette vérifiée dans `portal.css` `:root` : `#0B0B0D`, `#17171B`, `#25252B`, `#F97316`, texte `#FFFFFF` / `#A1A1AA` — identique au cahier.
- Typographie : Inter locale (`@font-face`), hiérarchie par tailles et graisses.
- Espacements : tokens `--space-1..8` (4/8/12/16/24/32 px), rayons 12/16/20/999.
- Accent orange limité aux usages fonctionnels (focus, action primaire, états actifs, progression) ; pas d'orange décoratif systématique.
- Desktop : contenu plafonné à 1440 px, sidebar 250 px. Mobile : une colonne, navigation basse, filtres en feuille, détails en dialogue natif.

## 6. Défauts visuels relevés

- AURA-REV-001 : contrôles de 40 px (au lieu de 44) hors mobile.
- Le hero « Reprendre » de l'accueil déborde à 390 px (préexistant, également présent sur `main`) : AURA-REV-006.

## 7. Captures avant/après

La branche fournit ses propres captures par série (`docs/ui-refactor/evidence/after-sXX/`) et « avant » (`evidence/before/`). Celles de cette revue sont « après » uniquement, produites indépendamment.
