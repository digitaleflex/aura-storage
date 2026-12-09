# Inventaire des composants — `/profil#bibliotheque`

Légende — **Conserver** : intact ou avec corrections mineures. **Refactoriser** : même rôle, nouvelle présentation/structure. **Créer** : nouveau composant nécessaire à la directive. **Supprimer** : uniquement si redondance avérée et fonctionnalité préservée ailleurs.

---

## 1. Gabarits Python (`api/public_ui.py`)

| Composant | Emplacement | Décision | Rôle / dépendances |
|---|---|---|---|
| `profile_page()` | `:1296-1421` | **Refactoriser** | Ordonnance les 15 blocs. Doit conserver tous les IDs d'ancrage ; ne pas éclater en plusieurs routes. |
| `site_header()` | `:382-417` | **Refactoriser** | Logo, nav, recherche, favoris, avatar. Ajouter `aria-current`, recherche ciblée bibliothèque. |
| `site_footer()` | `:508-532` | **Refactoriser** | Liens légaux, déconnexion, copyright. Corriger les liens `/profil` erronés. |
| `_head()` | `:561-571` | **Conserver** | CSP-safe, assets versionnés via `asset_url()`. |
| `_profile_sidebar()` | `:1210-1250` | **Refactoriser** | Ancres + sous-liens d'onglets + compteurs. Regrouper par catégories fonctionnelles ; garder `data-section`/`data-panel`. |
| `_profile_bottombar()` | `:1253-1293` | **Refactoriser** | Navigation tactile + feuille « Plus » native. Corriger chevauchement et breakpoint. |
| `_greeting_name/_greeting_word()` | `:635-650` | **Refactoriser** | Salutation ; déplacer la statistique hors du bloc de bienvenue. |
| Bloc de reprise | `:1326-1368` | **Refactoriser** | Carte `.profile-card.profile-resume` → carte de reprise immersive ; conserver `data-resume-*` et `?lecture=&t=`. |
| Section `#compte` | `:1385-1395` | **Refactoriser** | Formulaire `display_name`, email readonly, CSRF. Préserver `POST /profil`. |
| `_goal_html()` | `:943-987` | **Refactoriser** | Anneau SVG + série + pastilles + formulaire sans JS. Garder `#progres` et `POST /profil/objectif`. |
| `_figures_html()` | `:849-894` | **Refactoriser** | 4 tuiles hétérogènes → indicateurs uniformes. |
| `_trends_html()` | `:897-940` | **Refactoriser** | 12 semaines / thèmes / 24 h → 1–2 graphiques légendés. |
| `_calendar_html()` | `:768-837` | **Conserver / replier** | Calendrier 53 semaines réel. Déplacer en bloc secondaire, garder l'accessibilité. |
| `_library_tabs()` | `:1182-1207` | **Refactoriser** | Conteneur 5 onglets WAI-ARIA. Ajouter recherche/filtres/tri/vues au-dessus des panneaux. |
| `_in_progress_html()` | `:653-689` | **Refactoriser** | Lignes denses → lignes compactes + menu contextuel. Conserver les 3 actions POST. |
| `_finished_html()` | `:1000-1024` | **Refactoriser** | Réécouter / remettre en cours. |
| `_favorites_html()` | `:1027-1046` | **Refactoriser** | Retrait favori + future bascule `favorites.js`. |
| `_bookmarks_html()` | `:1049-1086` | **Refactoriser** | Note, chapitre, édition, suppression. |
| `_playlists_html()` | `:1089-1162` | **Refactoriser** | Listes, items, déplacement, renommage, suppression, création. |
| `_tab_link()` | `:990-997` | **Conserver** | Contrat ARIA des onglets (`role`, `aria-controls`, `aria-selected`, `tabindex`). |
| Section `#supprimer` | `:1407-1414` | **Déplacer** | Intégrer dans `#compte` → « Zone sensible ». **Conserver `id="supprimer"`**, `POST /profil/supprimer` et CSRF. |
| `_nav_icon()` | réf. `:1220,1263` | **Conserver** | Jeu d'icônes SVG unique. Ne pas mélanger Unicode et SVG. |
| `search_section()` | `:439-499` | **Réutiliser** | Déjà utilisé par accueil/catalogue ; adapter à la bibliothèque du profil sans dupliquer le HTML. |
| `catalog_filter_fields()` / `facet_select()` | `:1700-1768`, `:1673-1697` | **Réutiliser avec parcimonie** | Fournit filtres réels ; ne pas inventer de facettes absentes des données du profil. |
| `SORTS` / `sort_items()` | `:1540-1562` | **Réutiliser** | Tris existants du catalogue ; à adapter aux champs réellement présents dans le dashboard. |
| `_player_markup()` | `:1771-1872` | **Conserver** | Lecteur accueil/catalogue. Ne pas charger sur `/profil` sans nécessité. |

---

## 2. Feuille de style (`api/portal_assets/portal.css`)

### Jetons et fondations

| Élément | Ligne | Décision |
|---|---|---|
| `:root` (palette, polices, rayons) | `:10-40` | **Refactoriser** : palette du brief, ajout de `--line` et des jetons d'espacement/durée |
| `@font-face` Bricolage / Inter | `:7-8` | **Conserver Inter** ; trancher Bricolage en S01 (contrainte CSP + absence de Geist) |
| `:focus-visible` global | `:49` | **Refactoriser** : 2 px / offset 2 px |
| `prefers-reduced-motion` | `:337-340`, `:995-998` | **Conserver** et étendre aux nouvelles transitions |

### Composants de la page profil

| Classe | Ligne | Décision |
|---|---|---|
| `.profile-shell` | `:512` | **Refactoriser** : 760 px → ~1 440 px |
| `.listen-head`, `.listen-subtitle`, `.inline-link` | `:513-519` | **Refactoriser** : hiérarchie de la salutation |
| `.library-header.profile-head` | `:151-152` | **Refactoriser** : titre plus grand, moins de texte secondaire |
| `.profile-layout` / `.profile-sidebar` / `.profile-content` | `:658-671` | **Refactoriser** : grille 240–260 px / 1fr |
| `.profile-sidebar-link*`, `-sub`, `-count` | `:662-670` | **Conserver la sémantique**, restyler |
| `.profile-bottombar*`, `.profile-more*` | `:672-692` | **Refactoriser** : safe-area, non-chevauchement, piège de focus |
| `.profile-card` | `:694-697` | **Refactoriser** : rayons uniformes, moins de bordures |
| `.profile-resume`, `.resume-*` | `:648-656` | **Refactoriser** : carte immersive desktop, compacte mobile. **Garder le scoping** (test `:170-180`) |
| `.goal-*`, `.streak-*` | `:520-539`, `:586-594` | **Refactoriser** : objectif séparé des indicateurs |
| `.figures-grid`, `.figure-*` | `:540-544` | **Refactoriser** : cartes uniformes |
| `.weeks-bars`, `.themes-list`, `.hours-bars` | `:549-557` | **Refactoriser** : graphiques lisibles, légendes |
| `.calendar-*` | `:564-585` | **Conserver** en bloc secondaire |
| `.library-tabs .tablist`, `.tab`, `.tab-panel` | `:595-600` | **Conserver l'ARIA**, ajouter états actifs lisibles |
| `.listen-item`, `.listen-cover` | `:635-646` | **Refactoriser** : ligne compacte + menu contextuel |
| `.favorites-grid`, `.favorite-card` | `:626-633` | **Refactoriser** : grille cohérente avec la bibliothèque |
| `.bookmark-item`, `.bookmarks-groups` | `:618-625` | **Refactoriser** : métadonnées hiérarchisées |
| `.playlist-card(s)` | `:601-617` | **Refactoriser** : cartes de listes dans la vue grille |
| `.danger-card`, `.danger-button` | `:706`, `:95-97` | **Refactoriser** : zone sensible, destructive button |
| `.notice`, `.notice-ok`, `.notice-err` | `:707-709` | **Refactoriser** : toast discret, live region |
| `.empty`, `.empty-state` | `:359-361`, `:587` | **Refactoriser** : empty state avec action suivante |
| `dialog`, `.dialog-actions` | `:718-725` | **Conserver** (natif, CSP-safe) |
| **Skeleton** | absent | **Créer** : `.skeleton`, `.skeleton-line` cohérents |
| **Tooltip** | absent | **Créer** seulement si justifié (`title`/`aria-describedby` suffisent souvent) |
| `.site-foot` | `:743` | **Refactoriser** : colonnes desktop / empilé mobile |

### Dette CSS identifiée

- `--line` utilisé 17× (`:515-683`) mais **jamais défini** dans `:root` → bordures absentes sur le bloc « Mon écoute ».
- `--or` (`:26`) mort.
- 8 blocs `max-width:640px` + 3 blocs `min-width:641px` à consolider.
- Classes sans règle : `author-chip`, `author-badge`, `author-name`, `author-count`, `goal-form`, `profile-sidebar-text`, `profile-bottom-text`, `search-heading` hors contexte.
- Valeurs littérales hors charte : `#6ee7a8` (`:526,545`), `#ff7a45` (`:576`), `rgba(255,122,69,…)` (`:573-575`), `#ff8a60` (`:632,670`), `rgba(14,13,18,…)` (`:128,326`).

---

## 3. JavaScript client (`api/portal_assets/`)

| Script | Lignes | Décision | Points contractuels |
|---|---|---|---|
| `common.js` | 389 | **Conserver + étendre** | Confirmation `data-confirm`, suggestions serveur, feuille de filtres, SW. Aucun handler inline. |
| `library-tabs.js` | 83 | **Refactoriser** | Onglets ARIA + roving tabindex + deep-links. **Corriger le `replaceState` initial** (`:76`) et divergences de hash. |
| `profile-nav.js` | 129 | **Refactoriser** | `aria-current="location"`, `#panel-*` → `#bibliotheque`, feuille « Plus ». Corriger `:89` (900 px vs 641 px CSS) et le piège de focus. |
| `calendar.js` | 24 | **Conserver** | Détail du jour au survol/tactile ; rendre le détail accessible au clavier si possible. |
| `player.js` | 706 | **Conserver** | Lecteur complet, progression serveur, reprise, chapitres, MediaSession. Corriger erreurs silencieuses seulement. |
| `favorites.js` | 42 | **Conserver / réutiliser** | Bascule optimiste `PUT/DELETE /api/public/favorites/{oid}`. Nécessite `meta[name=csrf-token]` ou `#player-bar[data-csrf]` absent sur `/profil` → à prévoir. |
| `bookmarks.js` | 133 | **Conserver** | Dépend de `.track-button.playing` (donc du lecteur). Hors périmètre `/profil` sauf panneau détails. |
| `playlists.js` | 175 | **Conserver** | `<dialog>` natif, `GET/PUT/POST /api/public/playlists`. Même contrainte CSRF que `favorites.js`. |
| `shelf.js` | 62 | **Réutiliser le motif** | Chargement progressif `BATCH = 12` + IntersectionObserver : motif à reprendre pour la bibliothèque, sans faux réseau. |
| `carousel.js`, `preview.js`, `offline.js`, `sw.js` | — | **Conserver** | Pas de changement prévu sur `/profil`; régression à vérifier sur accueil/catalogue/fiche livre. |

**Scripts chargés sur `/profil` (`public_ui.py:1416-1418`) :** `common.js` → `library-tabs.js` → `profile-nav.js` → `calendar.js`, tous `defer`. Tout nouveau script doit être ajouté ici via `asset_url()` et respecter la CSP.

---

## 4. Données réellement disponibles (aucune invention)

### 4.1 `dashboard.resume` (`usecases/listen_dashboard.py:93-113`)

`object_id`, `slug`, `title`, `author`, `cover_key`, `position_seconds`, `duration_seconds`, `updated_at`, `device`, `finished_at`, `percent`, `remaining_seconds`, `chapter{index,count,title}`.

### 4.2 Collections des onglets (`listen_dashboard.py:285-397`)

- Progression : `object_id`, `slug`, `title`, `author`, `cover_key`, `position_seconds`, `percent`, `chapter`, `remaining_seconds`, `updated_at` ; SQL expose aussi `duration_seconds`, `device`, `dismissed_at`.
- Favoris : `object_id`, `slug`, `title`, `cover_key`, `created_at` ; `author`/`duration_seconds` existent en SQL (`db.py:267-275`) mais sont **perdus** dans le use-case (`:388-396`) — à rétablir si affichés.
- Marque-pages : groupes `object_id`, `slug`, `title`, `cover_key` ; items `id`, `position_seconds`, `note`, `chapter`.
- Listes : `id`, `name`, `updated_at`, `item_count`, `total_seconds`, `covers` ; items `object_id`, `title`, `slug`, `duration_seconds`, `cover_key`.

### 4.3 Statistiques (`usecases/public_profile.py:114-127`)

`items_in_library`, `estimated_listened_seconds`, `measured_listened_seconds`, `listen_events`, `completed`, `favorites`, `bookmarks`, `top_authors[{name,count}]`, `series_in_progress[{title,started,total}]`.

### 4.4 Catalogue (`public_catalog.py:84-126`)

`title`, `author`, `series`, `created_at`, `content_type`, `size_bytes`, `duration_seconds`, `chapters`, `published_slug`, `cover_url`, `format`, `languages`, `categories`, `themes`.
→ **Le format et la taille sont disponibles côté catalogue mais pas transmis au profil** : les afficher nécessite de les ajouter explicitement au use-case, pas de les simuler.

### 4.5 Champs à ne jamais afficher comme vrais

`128 fichiers`, `24,6 Go`, `36 h`, `42 lectures` et les titres d'exemple du brief sont **illustratifs**. Les nombres réels viennent de `stats` et `dashboard` ; les jaquettes viennent de `/covers/<id>.jpg` avec fallback typographique (`_cover_fallback`).

---

## 5. Composants à créer

| Composant | Besoin | Contrainte |
|---|---|---|
| Barre de recherche de la bibliothèque | Recherche instantanée | Sur les collections déjà rendues ; pas de mock, pas de nouvelle API |
| Filtres par type (Audio / Vidéo / Documents / Images / Livres) | Directive P1 | Uniquement les types réellement présents dans les données ; sinon ne pas afficher la facette |
| Tri multi-critères | Directive P1 | Champs réels du dashboard ; conserver l'état après mutation (redirect `/profil#bibliotheque`) |
| Bascule vue liste / grille | Directive P1 | État local `sessionStorage` possible ; pas de dépendance ajoutée |
| Panneau de détails fichier | Directive P1 | Desktop : panneau latéral ; mobile : feuille modale ; données du dashboard uniquement |
| Menu contextuel par fichier | Directive P1 | Regrouper uniquement les actions backend existantes ; suppression confirmée |
| Zone sensible | Directive P2 | `id="supprimer"` conservé ; double confirmation ; message d'erreur |
| Skeleton / Empty state / Toast | Uniformisation | CSS pur + `<dialog>`/`role="status"`, CSP-safe |
| Confirmation forte | Suppression de compte | Dialog natif + champ de confirmation + CSRF existant |

---

## 6. À ne pas faire

- Ne pas remplacer le rendu serveur par un SPA React (aucune justification technique, casse progressive enhancement et CSP).
- Ne supprimer aucune des 5 mutations d'onglets ni aucune route listée dans `audit.md §5`.
- Ne pas ajouter de pagination « visuelle » qui n'appelle pas le backend.
- Ne pas charger `player.js` sur `/profil` uniquement pour décorer la carte de reprise.
- Ne pas introduire de bibliothèque JS/CSS externe : CSP `script-src 'self'` et `font-src 'self'`.
- Ne pas modifier `web/dist` pour le portail public (servi par l'API Python).
- Ne pas repartir des branches historiques `claude/*` ou `feat/profile-sidebar` : leur contenu est déjà intégré dans `main`.
