# Charte « Nuit & Aurore »

> **Évolution du 2026-12-09 :** le **portail public** (`api/portal_assets/portal.css`,
> gabarits `api/public_ui.py` / `api/public_book.py`, `api/cover_jacket.py` et marque)
> suit désormais la direction **Dark Editorial SaaS** documentée dans
> [`docs/ui-refactor/design-decisions.md`](../../ui-refactor/design-decisions.md).
> La console AURA Vault (`web/`), la page S3 et la marque restent sur la charte
> décrite ci-dessous. Les valeurs historiques sont conservées ici à titre de
> référence pour ces surfaces.

Statut : **charte unique et en vigueur** depuis le 2026-12-06. Elle remplace
toutes les identités précédentes (bleu électrique/lime « Halo Vault », papier
crème/bronze du portail, accent doré de la console, polices IBM Plex,
Plus Jakarta Sans, Instrument Serif et Georgia). Ces anciennes directions ont
été supprimées du dépôt. Elles restent consultables dans l'historique git.

Elle s'applique à toutes les surfaces :

| Surface | Fichiers |
| --- | --- |
| Portail public (audiolivres) | `api/portal_assets/portal.css`, `api/public_ui.py`, `api/public_book.py` |
| Jaquettes générées | `api/cover_jacket.py` (+ `api/fonts/bricolage-grotesque.ttf`) |
| Console AURA Vault | `web/src/styles.css` (feuille unique), `web/tokens.json` |
| Page d'entrée S3 | `landing/index.template.html` |
| Marque | `web/public/brand/`, `web/public/favicon.svg`, `api/portal_assets/icon*.{svg,png}` |

## Maquettes de référence

Les maquettes HTML statiques sont dans [`maquettes/`](maquettes/). Ouvrez-les
directement dans un navigateur. Elles chargent les polices depuis Google Fonts,
alors que le produit les embarque.

| Maquette | Contenu |
| --- | --- |
| [`charte.html`](maquettes/charte.html) | Planche de charte : logo, palette, typographie, composants, index des écrans |
| [`Portail-Accueil.html`](maquettes/Portail-Accueil.html) | Portail, accueil desktop |
| [`Portail-Livre.html`](maquettes/Portail-Livre.html) | Portail, fiche livre desktop |
| [`Mobile-Accueil.html`](maquettes/Mobile-Accueil.html) | Portail, accueil mobile |
| [`Mobile-Lecteur.html`](maquettes/Mobile-Lecteur.html) | Lecteur plein écran mobile |
| [`Mobile-Premium.html`](maquettes/Mobile-Premium.html) | Offre Premium mobile |
| [`Mobile-Admin.html`](maquettes/Mobile-Admin.html) | Console, vue mobile |
| [`Admin-Tableau.html`](maquettes/Admin-Tableau.html) | Console, tableau de bord |
| [`Admin-Fichiers.html`](maquettes/Admin-Fichiers.html) | Console, bibliothèque de fichiers |
| [`AdminNav.html`](maquettes/AdminNav.html) | Composant : navigation latérale de la console |
| [`Espace-Ecoute.html`](maquettes/Espace-Ecoute.html) | Portail, « Mon écoute » (lot 1) : reprise, objectif, chiffres, calendrier, bibliothèque, compte — blocs repérés [L1.x] = issues |

### Console : référence unique

La console n'a qu'une direction visuelle : celle des maquettes `Admin-*.html`
et `Mobile-Admin.html` ci-dessus, en thème sombre par défaut avec un thème clair
« Papier ». L'ancienne capture claire vert/bleu `AURA Vault File Dashboard.png`
(racine du dépôt) a été retirée le 2026-12-12 : elle ne correspondait plus à la
console livrée et montrait à tort la pastille « Supprimé » en vert succès. Les
captures de la console livrée sont dans [`captures/`](captures/) :

| Capture | Écran |
| --- | --- |
| [`console-fichiers-sombre-desktop.jpg`](captures/console-fichiers-sombre-desktop.jpg) | Fichiers, thème sombre |
| [`console-fichiers-clair-desktop.jpg`](captures/console-fichiers-clair-desktop.jpg) | Fichiers, thème clair « Papier » |
| [`console-fichiers-sombre-mobile.jpg`](captures/console-fichiers-sombre-mobile.jpg) | Fichiers, mobile 390 px |
| [`console-transferts-sombre-desktop.jpg`](captures/console-transferts-sombre-desktop.jpg) | Transferts |
| [`console-admin-sombre-desktop.jpg`](captures/console-admin-sombre-desktop.jpg) / [`console-admin-clair-desktop.jpg`](captures/console-admin-clair-desktop.jpg) | Administration |

Pastilles d'état des objets : « Disponible » en Menthe, « En cours » en Lilas,
« Échec » en Alerte, et **« Supprimé » toujours en gris neutre** (`--faint`),
jamais dans la couleur de succès. Le test `web/e2e/status-colors.spec.ts` le
vérifie dans les deux thèmes.

## Palette

Le thème **sombre** est le thème par défaut de toutes les surfaces. La console
propose aussi un thème clair « Papier » (`data-theme="light"`). Sa barre
latérale reste en Nuit.

| Nom | Hex | Rôle |
| --- | --- | --- |
| Nuit | `#0E0D12` | Fond de page, texte sur Aurore et Craie |
| Encre | `#17161D` | Surfaces, cartes |
| Encre 2 | `#1C1B22` | Surfaces surélevées |
| Graphite | `#24222C` | Puces, séparateurs, champs |
| Graphite 2 / 3 | `#2E2C37` / `#3A3845` | Bordures, états survolés |
| Brume | `#A9A6B4` | Texte secondaire |
| Craie | `#F4F1EA` | Texte principal, boutons secondaires pleins |
| **Aurore** | `#FF7A45` | **Seule couleur d'action** : bouton principal, lecture, sélection |
| Aurore vif / pâle | `#FF8A5C` / `#FFB08F` | Survol, texte d'accent sur fond sombre |
| Lilas | `#B9A6FF` | Information, « en cours » |
| Menthe | `#9EE6D6` (fond `#16302C`) | Succès, disponible |
| Or | `#F2C14E` | Avertissement, Premium |
| Alerte | `#FF8A80` (fond `#3A1D1D`) | Erreur, danger |
| Papier | `#F7F5F0` | Fond du thème clair |
| Aurore foncée | `#B4400F` | Accent d'action du thème clair (AA sur Papier et sur blanc) |

### Contrastes vérifiés (WCAG 2.1)

| Couple | Ratio |
| --- | --- |
| Craie sur Nuit | 17,2:1 |
| Brume sur Nuit / sur Encre | 8,1:1 / 7,5:1 |
| Nuit sur Aurore (bouton principal) | 7,5:1 |
| Aurore sur Nuit (texte d'accent) | 7,5:1 |
| Lilas sur Nuit | 9,2:1 |
| Or sur Nuit | 11,5:1 |
| Menthe sur son fond `#16302C` | 9,9:1 |
| Alerte sur son fond `#3A1D1D` | 6,7:1 |
| Encre `#16151B` sur Papier (thème clair) | 16,7:1 |
| Aurore foncée sur Papier / blanc sur Aurore foncée | 5,2:1 / 5,7:1 |

Règle : le texte d'un bouton Aurore est toujours **Nuit**, jamais blanc
(le blanc sur `#FF7A45` ne passe pas 4,5:1).

## Typographie

| Famille | Usage | Fichier |
| --- | --- | --- |
| **Bricolage Grotesque** (variable 200–800, largeur 75–100 %) | Titres, wordmark, titres de jaquettes, chiffres clés | `bricolage-grotesque-var.woff2` |
| **Inter** (variable 100–900) | Texte, interface, boutons, formulaires | `inter-var.woff2` |
| `ui-monospace` | Code, empreintes, clés d'objet | Police système |

- Les titres sont en Bricolage **800**, avec un interlettrage de `-0.02em` à `-0.03em`.
- Le texte courant est en Inter 400, et les libellés et boutons en Inter 600–700.
- Les surtitres (auteur sur une jaquette, rubriques) sont en Inter 700, en capitales espacées à `0.12–0.14em`.
- Les polices sont **embarquées** (`font-src 'self'`) et aucune requête externe n'est faite en production. Elles sont sous licence OFL (voir `fonts-OFL.txt` / `OFL.txt`). Elles proviennent des paquets Fontsource `@fontsource-variable/inter` et `@fontsource-variable/bricolage-grotesque` (5.3.0).

## Logo

Le logo est un **disque Aurore**, avec un **arc Nuit** et un **point Nuit**
(une onde qui se lève, et un auditeur). Le wordmark est en minuscules :
`aura`, ou `aura vault` pour la console, avec « vault » en Brume.

```svg
<svg viewBox="0 0 32 32"><circle cx="16" cy="16" r="15.5" fill="#FF7A45"/><path d="M8 20.6a8 8 0 0 1 16 0" fill="none" stroke="#0E0D12" stroke-width="2.9" stroke-linecap="round"/><circle cx="16" cy="20.6" r="2.6" fill="#0E0D12"/></svg>
```

| Fichier | Rôle |
| --- | --- |
| `web/public/brand/aura-mark.svg` | Monogramme couleur |
| `web/public/brand/aura-mark-mono.svg` | Monochrome (`currentColor`, arc évidé) |
| `web/public/brand/aura-lockup.svg` | Monogramme + wordmark (lettres vectorisées en Bricolage 800, aucune dépendance de police) |
| `web/public/brand/aura-app-icon-512.png` | Icône d'application (fond Nuit) |
| `web/src/components/VaultMark.tsx` | Composant React du monogramme |
| `api/portal_assets/icon.svg`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png` | PWA du portail |

Règles du logo :
- Taille minimale de 16 px.
- Zone de respiration d'au moins un quart du diamètre.
- Ne pas recolorer le disque, ne pas ajouter d'ombre et ne pas déformer l'ensemble.
- Sur fond clair, le disque reste Aurore et l'arc reste Nuit.

## Formes et composants

- **Rayons** : 6 px pour les badges, 12 px pour les couvertures et les champs, 16 px pour les cartes, 20 px pour les panneaux, et 999 px (pilule) pour les boutons et les puces.
- **Boutons** :
  - Le bouton principal est une pilule Aurore avec du texte Nuit.
  - Le bouton secondaire est une pilule Craie avec du texte Nuit, ou un contour Graphite.
  - Le bouton tertiaire est un texte seul.
- **Puces de filtre** : Graphite au repos, Craie avec texte Nuit quand elles sont actives.
- **Jaquettes** : elles sont carrées. Le fond est un aplat `hsl(h 42% 22%)`, où la teinte `h` est tirée du titre parmi `215, 350, 175, 85, 265, 25`. L'auteur est en capitales `hsl(h 75% 80%)` en haut, le titre en Bricolage 800 Craie en bas à gauche, avec une pastille Aurore dans le coin. Le CSS du portail, le générateur Pillow et la console partagent cette règle.
- **Hero de livre** : il reprend la teinte de la jaquette sur tout le bandeau (`--cover-h`).
- **Lecteur** : la barre est en Nuit profonde `#0A090D`, le bouton lecture en Craie, et les états actifs en Aurore.
- **Focus** : un contour de 2 px Aurore, décalé de 2 px, toujours visible.
- **Mouvement** : seulement des micro-transitions (70–160 ms), désactivées sous `prefers-reduced-motion`.

## Jetons dans le code

- **Portail** : les variables `--nuit`, `--encre`, `--graphite`, `--brume`, `--craie`, `--aurore`, `--lilas`, `--menthe`, `--or`, `--alerte`, `--display`, `--sans`, `--r-*` sont définies en tête de `portal.css`.
- **Console** : elle garde ses noms sémantiques historiques (`--steel-*`, `--ink*`, `--signal*`, `--ok/--run/--warn/--danger`, `--side*`), qui sont maintenant alimentés par cette palette. Voir [`web/src/DESIGN-SYSTEM.md`](../../../web/src/DESIGN-SYSTEM.md).
- **Export machine** : `web/tokens.json`.

## Vérification

- Les tests `tests/test_public_portal.py::test_stylesheet_follows_the_nuit_aurore_charter` garantissent les jetons et l'absence des anciennes polices et couleurs.
- Le portail, la console (thème sombre et thème Papier) et la page S3 ont été contrôlés par captures Chromium, sur desktop (1440 px) et mobile (390 px), sans débordement horizontal.
- **À faire sur l'hôte de référence** : régénérer les captures de tests visuels. Les anciennes ont été supprimées de `web/e2e/*-snapshots/`, car elles montraient l'ancienne charte. Voir la commande `npx playwright test --update-snapshots`.
