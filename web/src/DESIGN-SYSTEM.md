# Design system AURA Vault - v3 (charte « Nuit & Aurore »)

Système réutilisable de la console (`ObjectsPage`, `AdminPage`,
`LoginPage`…). **Source unique : `styles.css`, entrée agrégatrice qui importe les feuilles par domaine de `web/src/styles/` dans leur ordre d'origine (racine `:root` dans `01-fondations-coque.css`)**, avec un
thème clair « Papier » sous `:root[data-theme="light"]`. La charte complète
(palette, logo, maquettes) se trouve dans
[`docs/design/charte-nuit-aurore/`](../../docs/design/charte-nuit-aurore/README.md).

## Organisation du fichier

`styles.css` est l'entrée unique importée par `main.tsx` : elle importe, dans
leur ordre de cascade historique inchangé, les douze feuilles par domaine de
`web/src/styles/` (fondations et coque, contrôles et registre, import,
messages, dialogues et administration, mouvement, thèmes et aperçus, audit
visuel et états, détails et packs, grille Fichiers, console Transferts,
raffinements globaux). Historiquement, ces feuilles regroupent depuis le
2026-12-12 les quatre feuilles autrefois empilées (`styles.css`,
`aura-vault-refresh.css`, `transfers.css`, `vault-v3.css`), dans leur ordre
de chargement d'origine. La cascade est inchangée : une règle plus bas
l'emporte toujours sur la même règle plus haut. Pour modifier un composant,
retouchez sa déclaration la plus basse, dans la feuille qui le contient, ou
mieux, rapprochez-la de la première.

## Principe de consommation

Les composants ne consomment **que des jetons nommés**, jamais de valeur
brute. Changer de charte revient donc à changer les valeurs de `:root`, sans
toucher aux composants.

## Palette (contrastes vérifiés WCAG 2.1)

Les noms sémantiques historiques sont conservés pour que les composants n'aient
pas à changer. Seules leurs valeurs suivent la charte. Le thème sombre est le
thème par défaut.

| Rôle | Jeton | Sombre (défaut) | Clair « Papier » |
|---|---|---|---|
| Barre latérale (toujours sombre) | `--side` / `--side-2` / `--side-3` | `#0A090D` / `#17161D` / `#24222C` | idem |
| Texte barre latérale | `--side-ink` / `--side-muted` | `#F4F1EA` / `#A9A6B4` | idem |
| Fond de l'espace de travail | `--steel-0` | `#0E0D12` Nuit | `#F7F5F0` Papier |
| Surfaces | `--steel-1` / `--steel-2` / `--steel-3` | `#17161D` / `#1C1B22` / `#24222C` | `#FFFFFF` / `#EFECE5` / `#E4E0D7` |
| Texte principal | `--ink` | `#F4F1EA` (17,2:1) | `#16151B` (16,7:1) |
| Texte secondaire | `--ink-2` / `--muted` / `--faint` | `#DAD7E0` / `#A9A6B4` / `#9C99A7` | `#3A3842` / `#5E5B66` / `#66636E` |
| Traits | `--line` / `--line-2` / `--field-line` | `#24222C` / `#2E2C37` / `#4A4754` | `#E4E0D7` / `#D6D1C6` / `#8A8693` |
| **Action (seule couleur d'action)** | `--signal` | `#FF7A45` Aurore | `#B4400F` Aurore foncée |
| Action : survol | `--signal-2` | `#FF8A5C` | `#8F320B` |
| Action : fond doux / bord | `--signal-soft` / `--signal-line` | `#2A1A12` / `#5A2E1C` | `#FCE9DF` / `#F2B896` |
| Texte sur action | `--on-signal` | `#0E0D12` (7,5:1) | `#FFFFFF` (5,7:1) |
| Succès | `--ok` / `--ok-bg` | `#9EE6D6` / `#16302C` | `#1E6B5C` / `#DDF3EE` |
| En cours | `--run` / `--run-bg` | `#B9A6FF` / `#22213A` | `#5B45C9` / `#ECE8FF` |
| Avertissement | `--warn` / `--warn-bg` | `#F2C14E` / `#2E2612` | `#8A5A00` / `#FBEFD0` |
| Danger | `--danger` / `--danger-bg` / `--danger-strong` | `#FF8A80` / `#3A1D1D` / `#FFB0A9` | `#B42318` / `#FDE8E6` / `#8F1D14` |

### Correction sémantique
- La bannière `.alert-warn` consomme `--warn/--warn-bg` et non l'accent
  d'action.

## Échelles ajoutées (toutes consommées par les sections partagées)

- **Espacements** `--space-1..8` (4→40 px). Les gabarits de page restent
  écrits librement ; les composants consomment l'échelle.
- **Contrôles** `--control-fs(-sm)`, `--control-pad-y/x(-sm)`,
  `--field-fs`, `--field-pad-y/x`, `--tap-target` (44px WCAG 2.5.8),
  `--tap-hit` (38 en-table). Boutons ET champs partagent ces primitives.
- **Bordures** `--bw` (1) / `--bw-strong` (2 : dashed drop, focus, ind.
  visuel fort).
- **Ombres** 4 élévations uniquement : `--shadow-1/2/3`, `--shadow-tray`,
  `--shadow-toast`. Aucune autre ombre autorisée.
- **Z-index** `--z-sticky(40)` > `--z-menu(50)` > `--z-drawer(55)` >
  `--z-toast(60)`.
- **Transitions** `--dur-fast(70)/--dur-std(110)/--dur-slow(160)` +
  `--ease-std/--ease-press`. Press < settle.
- **Typographie** `--fs-2xs..xl` (11→26 px), `--lh-tight/std`,
  `--track-tight`. Familles : `--font-ui` (Inter),
  `--font-display` (Bricolage Grotesque, pour `h1`, `h2`, `.page-title`,
  `.card-title` et le wordmark), `--font-mono` (`ui-monospace`).

## Typographie (règle d'usage)

| Rôle | Token | Poids |
|---|---|---|
| Titre de page | `--fs-xl`, Bricolage (`--font-display`) | 700-800 |
| Titre section h2 | 16px (`--fs-lg`) | 600 |
| Titre fiche/drawer h2 | 17px (chiffre dur, local) | 600 |
| Corps | `--fs-md` | 400 |
| Méta | `--fs-sm`, `--muted` | 400 |
| En-têtes tableaux | `--fs-xs` | 500 |
| Mono | `.mono` 12.5px | 400 |

## Grammaire des composants partagés

- **Boutons** : `.btn` (base, surface + bord hairline) ; variantes
  `--primary` (accent plein), `--ghost` (tertiaire, transparent → hover),
  `--small` (tokens `*-sm`), `--danger` (plein, survol `--danger-strong`),
  `--danger-outline`, `--danger-text`, `--block`. États : hover (bord
  `--ink-2` + `--steel-2`), press (translateY 1px), disabled (45 %
  opacité/primary : steel + muted), focus-visible (outline 2px `--signal`,
  offset 2px - global), loading = `.spinner` courantColor.

- **Champs** : `.field` (label 13px medium, `--field-*`),
  `input/select` bord `--field-line`, focus global, invalid =
  `aria-invalid` → bord 2px danger (login). Placeholders `#8a94a1`.

- **Menus contextuels** : `.menu-panel` (`--shadow-2`, `--z-menu`),
  items 13px hover `--steel-2`, disabled `--faint`, danger séparé par un
  liseré (`--line`) - hairline avant première entrée destructive.

- **Modales** : `<dialog class="dialog">` natif, `::backdrop` sombre 45 %,
  `--shadow-3`, en-tête `--steel-2`. Drawer : `--z-drawer`, scrim dédié.

- **Notifications** : `.toasts` (`--z-toast`, top-bar sous ruban) ; le toast
  `.toast` bord gauche codé : `ok | info (accent) | error` + texte, jamais la
  couleur seule. Motion-safe (`prefers-reduced-motion`).

- **Badges/états** : `.chip-*` (fond doux + texte), `.status` (pastille +
  MOT - le mot obligatoire pour la barrière « not colour alone »).

- **Tables** : `.table` (admin), `.ledger` (grille fichiers), en-têtes
  `--fs-xs` accent `--muted` ; tri `.sort-head` + `.sort-head-active`.

## Icônes (convention)

SVG inline `stroke="currentColor"`, `fill="none"`, `stroke-width="1.8"`.
Tailles canoniques : **14** (méta, footer), **16** (petit footer), **18**
(nav/actions), **24** (viewBox par défaut). Toujours `aria-hidden="true"`.

## Ce qui est expressément écrit hors token (et pourquoi)

Gabarits de page (`--content-width`, `.content` padding), tailles de
composants très contextuels (17px drawer title, `--band-h`, `--side-w`)
restent des valeurs locales documentées : les tokeniser à ce stade
n'apporterait aucune réutilisation réelle.

## Historique
- **v3 (2026-12-06)** : refonte « Nuit & Aurore ». Le thème sombre devient le thème par défaut,
  avec un thème clair Papier. L'accent Aurore remplace le doré. Inter et Bricolage Grotesque
  remplacent IBM Plex. Les anciens blocs `prefers-color-scheme` sont supprimés. Le wordmark
  « aura vault » et le nouveau monogramme sont en place.
- **v2.1 (2026-10-21, prompt 02)** : palette cible (#10151d / #f5f7fa /
  #172033), accent doré AA `#9d660d`, alias `--graphite` alignés, échelles
  espacement/contrôles/ombres/z/durées/typo ajoutées et consommées par
  `.btn/.field/.menu/.toast/.dialog/.drawer/.tray/.drop-overlay/.topbar`,
  `.alert-warn` ramené au sémantique `--warn`, suppression de la couche
  concurrente `vault-tokens.css` (0 consommateur, import retiré de
  `main.tsx`).
- Composants non modifiés : grid ledger/page-ref (`vault-workspace`,
  `register`), drawer hash, upload tray, cascade, preview, master mode.
