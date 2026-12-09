# Audit UI — Portail public `/profil#bibliotheque`

**Branche :** `feature/ui-audit`
**Date :** 09 décembre 2026
**Périmètre :** `https://public.aura-storage.eurinhash.com/profil` (fragment `#bibliotheque`)
**Statut :** phase 00 — aucune modification de code métier.

---

## 1. Méthode et prérequis

1. Exploration complète du dépôt : backend Python (`api/`, `audiobook/`), console React (`web/`), documentation, CI et historique Git.
2. Identification de la surface réellement concernée : **le portail public est rendu côté serveur par FastAPI** (`api/public_ui.py`, `api/routes_public_profile.py`), et **non** par l'application React `web/` (celle-ci sert `APP_DOMAIN`, `/admin` et `/transfers`).
3. Lecture des routes, des use-cases, des gabarits HTML, de la feuille de style, du JavaScript client et des tests qui verrouillent le contrat.
4. Rendu **local** du HTML réel via `public_ui.profile_page()` avec des données de test (aucune donnée de production), puis captures Chromium aux 4 résolutions cibles.
5. Aucun appel à l'API de production, aucune modification de base de données, aucun changement de branche principale.

### 1.1 Pourquoi `web/` n'est pas la cible

- `docker-compose.yml:488-506` : le routeur Traefik `aura-public` envoie `PUBLIC_DOMAIN` vers le service **api** (port 8000), avec routes `/profil`, `/bibliotheque`, `/livre/`, `/portal-assets/…`.
- `docker-compose.yml:549` : `web/dist` est monté uniquement pour `APP_DOMAIN` (console React).
- `scripts/deploy.sh` reconstruit l'image API : toute modification du portail nécessite `docker compose build/up`, pas un rebuild du bundle React.

### 1.2 Limite des captures « avant »

La page `/profil` exige une session Google (`routes_public_profile.py:152-154` redirige vers `/` si non authentifié). Les captures ont donc été produites à partir du **gabarit réel** `profile_page()` alimenté par un jeu de données local réaliste (128 fichiers, 3 livres en cours, objectif, série, calendrier, 5 onglets). Elles reproduisent fidèlement la structure, les styles et les scripts, mais pas les jaquettes ni les données du compte connecté. Les images sont versionnées dans `docs/ui-refactor/evidence/before/`.

---

## 2. Architecture existante

### 2.1 Rendu et routes

| Élément | Fichier | Détail |
|---|---|---|
| Route page | `api/routes_public_profile.py:144-165` | `GET /profil` → auth + garde-fou hôte + `public_ui.profile_page()` |
| Mise à jour | `api/routes_public_profile.py:168-195` | `POST /profil` → `display_name`, re-rendu avec message |
| Objectif | `api/routes_public_profile.py:128-141` | `POST /profil/objectif` → `/profil#progres` |
| Suppression | `api/routes_public_profile.py:198-208` | `POST /profil/supprimer` → anonymisation + redirect `/` |
| Données | `api/usecases/public_profile.py:70-127` | statistiques d'écoute réelles |
| Tableau de bord | `api/usecases/listen_dashboard.py:401-474` | source unique des 5 onglets, reprise, objectif, chiffres |
| Gabarit | `api/public_ui.py:1296-1421` | `profile_page()` : 15 blocs dans une seule colonne |
| Assets | `api/portal_assets/` | `portal.css`, `common.js`, `library-tabs.js`, `profile-nav.js`, `calendar.js` |
| Sécurité | `api/public_portal.py:57-100` | CSP stricte (`script-src 'self'`), `no-store`, same-site |

Le fragment `#bibliotheque` **n'est jamais lu par le serveur** : il est interprété côté navigateur par `profile-nav.js` et `library-tabs.js`. Toute ancre connue ou inconnue est servie par le même `GET /profil`.

### 2.2 Contraintes techniques non négociables

- **CSP stricte** (`public_portal.py:57-77`) : aucun script inline, aucun `onerror`/`onclick`/`onsubmit`, pas d'`eval`. Toute interaction doit passer par un fichier `/portal-assets/*.js` externe. Le test `tests/test_public_portal.py:751` vérifie l'absence de `onsubmit` sur `/profil` ; `tests/test_public_profile_sidebar.py:118-125` vérifie l'absence de `<script>` inline et de tout attribut `on*`.
- **Cache-busting automatique** : `asset_url()` (`public_ui.py:40-42`) ajoute `?v=<sha256[:10]>` aux assets. Toute modification de CSS/JS est automatiquement versionnée.
- **Amélioration progressive** : les onglets, liens d'ancrage, feuille « Plus », formulaires et suppression fonctionnent sans JavaScript ; le JS ne fait qu'ajouter des états et des raccourcis.
- **Postflight** : `scripts/portal-postflight.sh` compare le hash de `portal.css` servi au hash du checkout. Un CSS modifié sans redéploiement fait échouer le postflight.

---

## 3. État des lieux, section par section

### 3.1 En-tête global (`site_header()`, `public_ui.py:382-417`)

- Logo `AURA`, navigation `Accueil / Découvrir / Bibliothèque / En cours`, recherche, favoris, avatar, menu.
- `max-width:1280px`, `min-height:72px`, fond translucide (`:127`). Sur mobile : 60 px + barre d'onglets globale (`:975-990`) — **masquée sur `/profil`** au profit de `.profile-bottombar`.
- Problèmes :
  - Aucun `aria-current` sur l'entrée « Profil » (elle n'existe pas dans la nav desktop) — constat M8 de l'audit du 27/11.
  - La recherche globale mène à l'accueil (`href="/#recherche"`) et non à la bibliothèque du profil.
  - Sur `/profil`, deux systèmes de navigation coexistent dans le DOM (header global + sidebar + barre basse), ce qui produit une hiérarchie confuse.

### 3.2 Bloc de bienvenue (`profile_page()`, `:1378-1382`)

```
MON ÉCOUTE
Bonjour, Eurin.
Vous avez écouté 4 h 04 min cette semaine. Voir mes chiffres.
```

- Titre 48 px desktop / 34 px mobile, `max-width:760px` hérité de `.profile-shell`.
- Mélange sur une seule ligne : salutation, statistique et lien « Voir mes chiffres ». Aucune action principale (importer, bibliothèque) n'est présente.
- Lien « ← Retour à la bibliothèque » (`:1377`) pointe en réalité vers `/` (accueil) et non vers `/bibliotheque` — incohérence confirmée par comparaison avec la barre basse (`:1290`).
- Le message varie selon `measured` / `estimated` (`:1312-1313`) sans indiquer clairement quelle source est affichée, malgré l'intention documentée dans `main.py:472-488`.

### 3.3 Média mis en avant (`profile_page()`, `:1326-1368`)

- Carte `.profile-card.profile-resume` : jaquette 120 px, titre, auteur, chapitre, « Arrêté à… », barre de progression, pourcentage, actions « Reprendre » et « Voir mes N livres en cours ».
- Données réelles : `dashboard.resume` (`object_id`, `slug`, `title`, `author`, `cover_key`, `position_seconds`, `duration_seconds`, `percent`, `remaining_seconds`, `chapter`, `device`).
- Le bouton principal renvoie vers `/?lecture=<id>&t=<pos>` (`:1363`), hors de la page : la reprise ouvre le lecteur de l'accueil, pas un lecteur intégré au profil.
- Le champ `format`/`content_type` et la taille du fichier sont disponibles dans le catalogue (`public_catalog.py:84-106`) mais ne sont pas transmis au gabarit du profil.
- Sur mobile, la carte empile jaquette + contenu (`:656`) et occupe ~350 px de haut : trop dominant par rapport au reste de la page.

### 3.4 Statistiques (`profile_page()`, `:1396-1402`)

Une seule section `id="stats"` imbrique quatre blocs :

1. **Objectif hebdomadaire** — anneau SVG, série de 8 semaines, pastilles radio, formulaire `POST /profil/objectif` (`_goal_html()`, `:943-987`).
2. **Quatre tuiles** — semaine, mois, livres terminés, depuis le début (`_figures_html()`, `:849-894`).
3. **Tendances** — barres 12 semaines, thèmes, répartition 24 h (`_trends_html()`, `:897-940`), repliées dans un `<details>` sur mobile (`library-tabs.js:78-82`).
4. **Calendrier 53 semaines** + tableau mensuel (`_calendar_html()`, `:768-837`).

Problèmes :
- **Densité** : objectif + 4 tuiles + 3 graphiques + calendrier dans une même carte de 760 px ; capture 1440×900 : plus de 2 000 px de haut pour cette seule section.
- Les tuiles affichent des valeurs hétérogènes (durées, compteurs) avec des unités implicites et des notes de variation minuscules (`:859-863`).
- Le calendrier est un tableau de 371 cellules rendu côté serveur, avec `title` + `aria-hidden` : détail accessible uniquement au pointeur (`calendar.js`).
- Les couleurs des notes de variation sont codées en dur (`#6ee7a8` hors charte, `portal.css:526,545`).
- Aucune sélection de période, aucune infobulle, aucun état vide explicite (juste « Vos tendances apparaîtront… », `:883`).

### 3.5 Bibliothèque (`profile_page()`, `:1403-1406`)

Cinq onglets WAI-ARIA (`_library_tabs()`, `:1182-1207`) rendus côté serveur :

| Onglet | Contenu | Source |
|---|---|---|
| En cours | 2 actions par livre (Terminer, Recommencer, Retirer) | `_in_progress_html()`, `:653-689` |
| Terminés | Réécouter / Remettre en cours | `:1000-1024` |
| Favoris | Retrait des favoris | `:1027-1046` |
| Marque-pages | Note, édition, suppression, chapitre | `:1049-1086` |
| Listes | Déplacement, renommage, suppression, création | `:1089-1162` |

- **Aucune recherche, aucun filtre, aucun tri, aucune pagination, aucune sélection multiple, aucun panneau de détails** dans cette section.
- Toutes les données sont rendues en une seule réponse HTML ; limites effectives : 100 progressions, 100 favoris, 500 marque-pages, listes non bornées (`listen_dashboard.py:362,386-397,319-353,285-316`).
- Les compteurs d'onglets sont calculés sur ces listes tronquées : au-delà des seuils, l'utilisateur voit des compteurs faux sans indication.
- `playlists` est transmis à `profile_page()` par les deux routes (`:160,190`) mais **ignoré** par `_library_tabs()` (`:1182`) : requête redondante.
- Sur mobile (390×844), les onglets passent sur 3 lignes et la barre basse fixe recouvre les derniers éléments de la liste tant que le scroll n'est pas en fin de page (capture `evidence/before/390x844.png`).
- Le catalogue complet `/bibliotheque` (`routes_public_pages.py:132`, `public_ui.py:2067-2440`) possède déjà recherche, filtres, tri et **vraie pagination serveur** (`page_size=60`, `:2078,2404-2411`). C'est une source d'inspiration, pas une API à dupliquer aveuglément : la bibliothèque du profil repose sur des collections personnelles différentes (progression, favoris, marque-pages, listes).

### 3.6 Suppression du compte (`profile_page()`, `:1407-1414`)

- Carte `.danger-card`ordinaire, placée **après** la bibliothèque, avec `data-confirm` géré par `common.js:12-15` (`window.confirm`).
- Confirmation unique, texte d'avertissement correct mais présentation banalisée.
- Route `POST /profil/supprimer` + CSRF + anonymisation (`usecases/public_profile.py:58-61`, `db.py:179-200`) : **à préserver strictement**.
- Le test `tests/test_public_profile_sidebar.py:30` exige la présence de l'ancre `#supprimer` dans la sidebar et dans la page ; tout déplacement doit conserver cet ID.

### 3.7 Pied de page (`site_footer()`, `public_ui.py:508-532`)

- Logo, description, liens `Mon profil / Déconnexion / La collection / Aide / Confidentialité / Conditions`, copyright.
- `max-width:1280px`, trois colonnes sur desktop, empilé sur mobile.
- Problèmes : liens « Confidentialité / Conditions » pointent vers `/profil` (constat m6 de l'audit 27/11), la déconnexion est un formulaire POST sans feedback visuel, et le pied de page est très éloigné du contenu sur mobile en raison de la hauteur de la page.

---

## 4. Responsive — mesures relevées

Harnais : rendu réel + Chromium headless, styles calculés.

| Résolution | `.profile-shell` | `h1` | Sidebar | Barre basse | Débordement horizontal |
|---|---|---|---|---|---|
| 1440×900 | 760 px | 48 px | `block` (220 px) | `none` | aucun |
| 1280×800 | 760 px | 48 px | `block` | `none` | aucun |
| 768×1024 | 760 px | 34 px | `block` | `none` | aucun |
| 390×844 | 760 px (constrainte par le viewport) | 34 px | `none` | `flex` | aucun |

Constat central : **la page occupe 53 % de la largeur à 1440 px et 100 % à 390 px sans réorganisation de la composition**. Le passage de 4 à 1 colonne de statistiques (`portal.css:558-563`) et l'empilement de la carte de reprise (`:656`) sont les seules adaptations réelles. La barre latérale de 220 px est trop étroite pour des libellés longs et disparaît brutalement à 640 px (`:673-692`).

**Défaut transversal** : `library-tabs.js:76` réécrit l'URL en `#panel-en-cours` dès le chargement, même sans hash initial. `profile-nav.js:52` normalise tout `#panel-*` en `#bibliotheque`, puis `sync(true)` (`:128`) surligne « Ma bibliothèque » et **fait défiler la page jusqu'à l'onglet** : à l'ouverture, l'utilisateur atterrit au milieu de la page (visible sur la capture 1440×900, où le header sticky apparaît à mi-hauteur). Ce défaut doit être corrigé dans la série layout/navigation.

**Désaccord de point de rupture** : `profile-nav.js:89` ferme la feuille « Plus » à `> 900 px`, alors que la barre basse est masquée dès 641 px (`portal.css:692`). Entre 641 et 900 px, un redimensionnement feuille ouverte laisse `body.profile-more-open` actif → scroll bloqué sans contrôle visible.

---

## 5. Fonctionnalités à préserver (contrat de non-régression)

| fonctionnalité | Point d'entrée | Preuve / test |
|---|---|---|
| Auth Google + garde-fou hôte | `routes_public_profile.py:149-154` | `tests/test_public_portal.py` |
| Mise à jour du nom d'affichage | `POST /profil` | `test_public_profile_page_and_update` (`:561`) |
| CSRF sur toutes les mutations | `principal.csrf` | `test_public_profile_requires_csrf_and_auth` (`:587`) |
| Objectif hebdomadaire sans JS | `POST /profil/objectif` | `tests/test_public_profile_sidebar.py` |
| Reprise de lecture avec position | `/?lecture=<id>&t=<pos>` | `player.js:627-644`, `test_public_portal.py` |
| 5 onglets + deep-links `#panel-*` | `library-tabs.js` | `tests/test_public_profile_sidebar.py:71-107`, `web/e2e/profile-sidebar.spec.ts` |
| Terminer / recommencer / retirer | `routes_public_library.py:287-307` | `test_public_portal.py` |
| Favoris, marque-pages, listes | `routes_bookmarks_playlists.py`, `routes_public_library.py` | `test_public_portal_phase3.py`, `test_public_library_usecase.py` |
| Calendrier 12 mois | `_calendar_html()` | `tests/test_public_portal.py:393-396` |
| Navigation latérale + barre basse | `profile-nav.js` | `tests/test_public_profile_sidebar.py`, `web/e2e/profile-sidebar.spec.ts` |
| Suppression de compte | `POST /profil/supprimer` | `test_public_portal.py:600-623`, `test_public_profile_usecase.py` |
| CSP stricte, pas de handler inline | `public_portal.py:57-77` | `test_public_portal.py:751-755`, `:1065-1074` |
| Service worker / hors-ligne | `sw.js`, `offline.js` | `test_public_portal_security.py` |

**Aucune de ces routes, requêtes SQL, mutations CSRF ou ancres ne sera supprimée.** Les changements porteront sur le gabarit HTML (`public_ui.py`), la feuille de style (`portal.css`), le JavaScript d'amélioration et les tests associés.

---

## 6. Conflit de direction artistique — décision à acter

Le brief impose : fond `#0B0B0D`, surfaces `#17171B` / `#25252B`, accent `#F97316`, typographie Geist Sans ou Inter.

L'état actuel est la charte **« Nuit & Aurore »** documentée (`docs/design/charte-nuit-aurore/README.md:45-61`) et verrouillée par le test `tests/test_public_portal.py:1065-1074` :

| Jeton | Actuel | Cible du brief |
|---|---|---|
| `--nuit` | `#0E0D12` | `#0B0B0D` |
| `--encre` | `#17161D` | `#17171B` |
| `--graphite` | `#24222C` | `#25252B` |
| `--aurore` | `#FF7A45` | `#F97316` |
| `--display` | Bricolage Grotesque | Geist Sans ou Inter |

**Décision proposée (à confirmer implicitement par la validation de la série 01) :** appliquer la direction du brief sur le **portail public uniquement**, en une série dédiée, en mettant à jour :
- `:root` et les valeurs codées en dur de `portal.css` (`:573-576, 526, 545, 632, 670, 676…`) ;
- le test de charte (`test_public_portal.py:1065-1074`) ;
- `docs/design/charte-nuit-aurore/README.md` et `web/tokens.json` **uniquement si** la console doit rester alignée (sinon documenter la divergence) ;
- les contrastes WCAG (le couple `#F97316` sur `#0B0B0D` doit être recalculé ; le texte sur bouton orange reste `#0B0B0D`, jamais blanc).

La police Geist n'est pas présente dans le dépôt ; Inter l'est (`portal_assets/inter-var.woff2`, `@font-face` `:8`). Pour éviter une dépendance réseau interdite par la CSP (`font-src 'self'`), la décision par défaut sera **Inter + system-ui**, avec Bricolage Grotesque conservée uniquement si le test de charte est assoupli. À trancher formellement au démarrage de la série 01.

**Risque :** l'historique Git montre que « Nuit & Aurore » a déjà été livré (`424e387` #434) puis audité et corrigé (lots 1-3). Une palette différente doit être assumée comme une **nouvelle direction produit**, pas comme un correctif.

---

## 7. Problèmes classés

### P0 — bloquants / visibles immédiatement

1. Colonne de contenu à 760 px sur 1440 px : 53 % de la largeur utilisée (`portal.css:512`).
2. Page de 3 000+ px avec sections empilées : hiérarchie visuelle faible.
3. Saut initial non sollicité vers `#panel-en-cours` (`library-tabs.js:76` + `profile-nav.js:52,128`).
4. Bibliothèque sans recherche, filtre, tri, vue grille/liste ni détails, alors que la directive en fait la priorité P1.
5. Feuille « Plus » : scroll bloqué entre 641 et 900 px (`profile-nav.js:89`).

### P1 — majeurs

6. Bloc de bienvenue noie la statistique dans la phrase et n'offre aucune action principale.
7. Carte de reprise trop petite sur desktop, trop haute sur mobile ; pas de format de fichier, pas de menu secondaire.
8. Statistiques : 4 blocs hétérogènes dans une seule carte ; graphiques non légendés sur petit écran ; variable `--line` non définie → bordures manquantes (17 usages, `portal.css:515-655`).
9. Suppression du compte présentée comme une carte ordinaire, confirmation simple.
10. Lien « Retour à la bibliothèque » → `/` au lieu de `/bibliotheque`.
11. Navigation : aucun `aria-current` sur le profil dans le header global.

### P2 — mineurs / dette

12. `playlists` transmis mais ignoré (requête redondante).
13. Compteurs d'onglets tronqués à 100/100/500 sans mention.
14. Valeurs de couleur codées en dur hors palette (`#6ee7a8`, `#ff8a60`, `rgba(255,122,69,…)`).
15. Media queries fragmentées en 8 blocs `max-width:640px` + 3 blocs `min-width:641px`.
16. Classes CSS sans règle (`author-chip`, `goal-form`, `profile-sidebar-text`, `profile-bottom-text`…).
17. Contraste du focus à 3 px/offset 3 px au lieu des 2 px/2 px prescrits par la charte.
18. Erreurs JS silencieuses (`player.js:93`, `favorites.js:40`, `bookmarks.js`…).

---

## 8. Critères de validation de la refonte

### Fonctionnels
- Aucune route, API, mutation CSRF, session ou donnée utilisateur supprimée.
- Toutes les actions des 5 onglets continuent de fonctionner avec et sans JavaScript.
- Ancres `#reprendre`, `#compte`, `#stats`, `#progres`, `#bibliotheque`, `#panel-*`, `#supprimer` conservées (contrat `test_public_profile_sidebar.py`).
- Suppression de compte toujours confirmée explicitement (double confirmation), avec gestion d'erreur.

### Visuels
- Largeur de contenu portée à ~1 280–1 440 px sur desktop, avec grilles multi-colonnes réelles.
- Une seule action principale par écran ; orange réservé aux états actifs et actions importantes.
- Bibliothèque : recherche instantanée sur **données réelles déjà chargées**, filtres par type, tri, vues liste/grille, panneau de détails, suppression confirmée.
- Aucune valeur illustrative injectée dans le HTML de production.

### Responsive
- Aucun débordement horizontal à 360, 375, 390, 430, 768, 1024, 1280, 1440, 1920 px.
- Cibles tactiles ≥ 44 px ; barre mobile ne masquant jamais le contenu ; modales dans le viewport.
- Captures avant/après produites pour 1440×900, 1280×800, 768×1024 et 390×844.

### Qualité
- `ruff`, `mypy` (ratchet), `pytest` complets au vert ; tests mis à jour **uniquement** quand le contrat change intentionnellement (palette, layout), jamais pour masquer une régression.
- CSP stricte maintenue : aucun script inline, aucun handler `on*`.
- Postflight portail OK après déploiement (`scripts/portal-postflight.sh`).

---

## 9. Livrables de la phase 00

- `docs/ui-refactor/audit.md` (ce fichier).
- `docs/ui-refactor/roadmap.md` — plan d'exécution détaillé par série.
- `docs/ui-refactor/component-inventory.md` — inventaire des composants conservés / refactorisés / créés.
- `docs/ui-refactor/evidence/before/{1440x900,1280x800,768x1024,390x844}.png` — captures « avant ».

**Aucun fichier Python, CSS ou JS applicatif n'a été modifié dans cette phase.**
