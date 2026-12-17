# ADR (m4) - Double surface front : portail SSR Python et console React

> Statut : proposition, à ratifier par l'admin. Document seul : ce fichier
> ne change ni code ni assets. Base mesurée : `origin/main` au commit
> `7fd1ee5b`. Tous les chiffres ci-dessous ont été re-mesurés sur cette base
> (`wc -l` / `wc -c` sur `api/portal_assets/`, `md5sum` sur les polices,
> grep des routes et des chargements).

## Contexte (audit m4)

Le dépôt sert deux surfaces front distinctes :

- un **portail public** en SSR Python (FastAPI), pages HTML rendues côté
  serveur, assets plats dans `api/portal_assets/` ;
- une **console React** (`web/`), application authentifiée de gestion des
  fichiers et des objets, servie par le build Vite.

Le mineur m4 demande si cette double surface est un choix assumé ou une
dette. Cet ADR inventorie les deux surfaces, nomme leurs recouvrements
réels, propose une frontière explicite à ratifier, et liste les alternatives
écartées pour l'instant ainsi que les déclencheurs de révision.

Écart signalé dès la re-mesure : l'audit initial annonçait 25 fichiers dans
`api/portal_assets/`. Le comptage réel (`git ls-files api/portal_assets`)
est de **27 fichiers**, `fonts-OFL.txt` inclus. Le total JS/CSS mesuré
(4052 lignes) confirme l'audit ; seul le nombre de fichiers était sous-compté.

## Inventaire mesuré

### Assets du portail

27 fichiers versionnés, dont 18 JS/CSS pour **4052 lignes** et
**215140 octets** au total :

| Fichier | Lignes | Octets |
|---|---:|---:|
| `portal.css` | 1549 | 111712 |
| `player.js` | 724 | 31643 |
| `common.js` | 347 | 13879 |
| `library-manager.js` | 208 | 8361 |
| `profile-nav.js` | 181 | 7026 |
| `playlists.js` | 175 | 6238 |
| `bookmarks.js` | 133 | 5494 |
| `sw.js` | 128 | 5112 |
| `subscription.js` | 125 | 4383 |
| `library-tabs.js` | 87 | 3309 |
| `offline.js` | 76 | 3344 |
| `preview.js` | 75 | 3891 |
| `shelf.js` | 62 | 2621 |
| `carousel.js` | 57 | 2387 |
| `favorites.js` | 42 | 1925 |
| `account-settings.js` | 34 | 1276 |
| `subscription.css` | 25 | 1616 |
| `calendar.js` | 24 | 923 |

Autres fichiers du dossier (hors JS/CSS) :

| Fichier | Octets |
|---|---:|
| `bricolage-grotesque-var.woff2` | 131548 |
| `inter-var.woff2` | 48256 |
| `og-card.png` | 77292 |
| `icon-512.png` | 33200 |
| `icon-maskable-512.png` | 20308 |
| `icon-192.png` | 12290 |
| `fonts-OFL.txt` | 4345 |
| `manifest.webmanifest` | 732 |
| `icon.svg` | 334 |

### Mécanisme de service, versioning et cache

- `api/public_text.py:13-39` : `_ASSET_DIR` pointe sur `portal_assets/` ;
  `_load_assets()` (appelé une fois à l'import, ligne 34) lit chaque fichier
  dont l'extension est dans `_ASSET_TYPES` (`.css`, `.js`, `.webmanifest`,
  `.png`, `.svg`, `.woff2`, `.ttf`, `.txt`) et stocke
  `(contenu, type, sha256(contenu)[:10])`.
- `asset_url(name)` (`api/public_text.py:37-39`) produit
  `/portal-assets/{name}?v={hash10}` : le cache-busting est le hash du
  contenu, pas un numéro de version manuel.
- Route `GET /portal-assets/{name}` (`api/routes_public_pages.py:60-75`) :
  404 hors hôte public (`_public_host_ok`), 404 si nom inconnu, sinon
  `Cache-Control: public, max-age=31536000, immutable`, `ETag` égal au hash,
  réponse 304 si `If-None-Match` correspond, `X-Content-Type-Options: nosniff`.
- Exception : `GET /sw.js` (`api/routes_public_pages.py:31-43`) sert le
  service worker à la racine (`Service-Worker-Allowed: /`,
  `Cache-Control: no-cache`), sans versionning par hash dans l'URL.

### Budget de taille existant

`tests/test_portal_profile_performance.py:19-27`
(`test_profile_assets_stay_small`) impose `portal.css < 105000` octets et la
somme de six JS du profil (`common.js`, `library-tabs.js`,
`library-manager.js`, `profile-nav.js`, `calendar.js`,
`account-settings.js`) `< 60000` octets. Mesure sur la base : JS du profil =
34774 octets (conforme), `portal.css` = 111712 octets, soit **6712 octets
au-dessus du seuil**. Le dépassement CSS est donc une dette déjà chiffrée,
pas une projection.

## Carte des deux surfaces

### Portail SSR Python (`api/portal_assets/` + `api/public_*.py`)

Audience : public anonyme et auditeur connecté (écoute, bibliothèque
personnelle, favoris, progression). Rendu HTML serveur sur l'hôte public.

Routes vérifiées dans `api/routes_public_pages.py` et
`api/routes_public_profile.py` :

- `GET /` (accueil), `GET /bibliotheque` (catalogue), `GET /livre/{oid}`
  (page livre), `GET /extrait/{oid}` (extrait audio gratuit) ;
- `GET /profil`, `POST /profil`, `POST /profil/objectif`,
  `POST /profil/supprimer` ;
- `GET /hors-ligne`, `GET /sw.js`, `GET /portal-assets/{name}`,
  `GET /covers/{oid}.jpg` ;
- `GET /sitemap.xml`, `GET /robots.txt` (SEO).

Pages chargeant chaque asset (grep `asset_url(`) :

| Assets | Pages | Source vérifiée |
|---|---|---|
| `portal.css`, `common.js` (defer) | toutes les pages du portail | `api/public_shell.py:376-377,394-395` (`_head` / `page_head`) |
| `manifest.webmanifest`, `icon.svg`, `icon-192.png` | toutes les pages (PWA) | `api/public_shell.py:48-53` (`_PWA_TAGS`) |
| `og-card.png` | métas de partage | `api/public_shell.py:360` |
| `carousel.js` (defer), `player.js`, `favorites.js`, `playlists.js`, `offline.js`, `bookmarks.js` | accueil (`player.js`/`offline.js`/`bookmarks.js` si pistes) | `api/public_home.py:506-513` |
| `carousel.js` (defer), `player.js`, `shelf.js`, `favorites.js`, `playlists.js`, `offline.js`, `bookmarks.js` | catalogue | `api/public_home.py:868-874` |
| `player.js`, `bookmarks.js`, `offline.js` (si pistes en cours) | profil (mini-player persistant) | `api/public_ui.py:267-269` |
| `library-tabs.js`, `library-manager.js`, `profile-nav.js`, `account-settings.js`, `calendar.js` (tous defer) | profil | `api/public_ui.py:400-404` |
| `carousel.js` (defer) | page d'accueil anonyme (landing) | `api/public_book.py:250` |
| `favorites.js` (si connecté), `preview.js` (si extrait) | page livre | `api/public_book.py:415-417` |
| `subscription.js` (defer, si configuré), `subscription.css` | page abonnement | `api/public_subscription_ui.py:103,109` |
| `sw.js` | racine `/sw.js`, toutes pages contrôlées | `api/routes_public_pages.py:31-43` |

Correction par rapport à l'audit initial : `player.js` n'est **pas** chargé
sur la page livre. La page livre (`book_page`, `api/public_book.py:257`)
utilise un lecteur d'extrait (`preview.js`, conditionnel) et une balise
audio avec repli `<noscript>` vers `/extrait/{oid}`
(`api/public_book.py:361-362`).

Raisons SSR maintenues par le code actuel :

- **SEO** : `page_head` émet titre, description et métas OpenGraph/Twitter
  côté serveur (`api/public_shell.py:381-396`) ; `/sitemap.xml` et
  `/robots.txt` sont des routes serveur ; l'accueil anonyme est indexable
  (`indexable=principal is None`, `api/routes_public_pages.py` `_render_home`).
- **Sans JavaScript** : repli `<noscript>` audio sur la page livre,
  formulaire de suppression du compte en `<noscript>` sur le profil
  (`api/public_ui.py:381-385`), formulaires `POST` classiques sur `/profil`.
- **PWA / hors-ligne** : manifest, icônes, thème, service worker à la racine
  et page `/hors-ligne` (`api/routes_public_pages.py:31-57`).

### Console React (`web/src/pages/`)

Audience : utilisateur authentifié de gestion (fichiers, objets, transferts,
administration). Le routeur (`web/src/router.tsx`) protège les pages de
gestion par `RequireAuth` ; seule `/login` est publique.

Pages présentes (`ls web/src/pages/`, routes du routeur) :

| Page | Route |
|---|---|
| `ObjectsPage.tsx` | `/` |
| `LoginPage.tsx` | `/login` |
| `AdminPage.tsx` | `/admin` |
| `admin/AdminCoversPage.tsx` | `/admin/covers` |
| `TransfersPage.tsx` | `/transfers` |
| `AudioClassificationPage.tsx` | `/audio-classifications` |
| `DashboardPage.tsx` | `/dashboard` |
| `SharesPage.tsx` | `/shares` |
| `TrashPage.tsx` | `/trash` |
| `SettingsPage.tsx` | `/settings` |
| `OnboardingPage.tsx` | `/onboarding` |
| `HelpPage.tsx` | `/help` |
| `DiagPage.tsx` | `/diagnostic` |

Aucune page auditeur de ce côté : grep `bookmark|playlist|player` dans
`web/src/pages/` = aucun résultat ; dans tout `web/src/`, seul un commentaire
de `web/src/components/RouteError.tsx:63` mentionne « bookmark » (au sens
signet de navigateur). Les fonctions d'écoute vivent côté portail.

## Recouvrements réels

- **Auth / compte des deux côtés, sessions distinctes.** Portail :
  `GET /api/public/auth/google`, `GET /api/public/auth/callback`,
  `POST /api/public/auth/email`, `POST /api/public/auth/email/confirm`
  (`api/routes_auth.py:212,238,301,352`), `GET/PATCH/DELETE /api/public/me`,
  `POST /api/public/logout` (`api/routes_public_profile.py:55,70,80,89`),
  formulaires `/profil` et `account-settings.js`. Console : `LoginPage`
  (`/login`) et `SettingsPage` (`/settings`, sections Compte, Préférences,
  Session dans `web/src/pages/SettingsPage.tsx`). Même notion de compte,
  mais deux surfaces, deux sessions, deux jeux de routes.
- **Recherche des deux côtés, endpoints distincts.** Portail :
  `GET /api/public/search/suggest` (`api/routes_public_library.py:64`),
  câblée par `data-suggest-url` dans `api/public_shell.py:281`. Console :
  `SearchBar` (`web/src/components/SearchBar.tsx`) interroge
  `api.listObjects` et `api.listAllFolders` (debounce 300 ms), côté
  `/api/v1/*`.
- **Polices dupliquées, chiffré.** `inter-var.woff2` et
  `bricolage-grotesque-var.woff2` existent en deux exemplaires octet pour
  octet : `web/public/fonts/` (copie publique Vite, servie telle quelle) et
  `api/portal_assets/` (chargée en mémoire par `_load_assets`). MD5 identiques
  des deux côtés : `inter-var.woff2` =
  `260c81a4759baf163c025001c4f27872`, `bricolage-grotesque-var.woff2` =
  `477b564b86e00327aa75a9fd7a546c53`. Même md5 pour la licence
  (`fonts-OFL.txt` = `OFL.txt`, `0a8e5141be76ad8639d20e10a789b03f`, 4345
  octets). Total dupliqué : 48256 + 131548 = **179804 octets par artefact**,
  servis par deux chemins différents.
- **Concepts proches, API distinctes.** Les concepts d'auditeur sont
  portail uniquement : progression (`/api/public/progress*`), favoris
  (`/api/public/favorites*`) dans `api/routes_public_library.py`, signets et
  playlists d'écoute (`/api/public/bookmarks*`, `/api/public/playlists*`)
  dans `api/routes_bookmarks_playlists.py`, tableau de bord d'écoute
  (`/api/public/me/dashboard`, `/api/public/stats`). La console parle à
  `/api/v1/*` (objets, collections, admin) : voir les appels
  `web/src/lib/api/collections.ts` et `web/src/lib/api/admin.ts`. L'API est
  la couture ; aucune duplication de fonction auditeur n'a été trouvée dans
  la console.

## Décision proposée (à ratifier par l'admin)

Conserver les deux surfaces avec des frontières explicites :

1. **Portail = public, auditeur, SEO, PWA, en SSR Python.** Le portail reste
   rendu serveur, ses assets restent dans `api/portal_assets/`, servis par
   `asset_url()` et la route `/portal-assets/{name}`. Écoute, progression,
   favoris, signets et playlists vivent ici, et ici seulement.
2. **Console = gestion authentifiée.** La console React gère fichiers et
   objets ; elle ne duplique pas les fonctions auditeur (pas de player, pas
   de playlists d'écoute, pas de progression). Tout besoin auditeur nouveau
   va au portail ; tout besoin de gestion va à la console.
3. **L'API est la couture unique** : `/api/public/*` pour le portail,
   `/api/v1/*` pour la console. Une fonctionnalité qui traverserait les deux
   surfaces passe par l'API, jamais par un mélange de rendu.
4. **Règles pour tout nouvel asset portail** :
   - fichier déposé dans `api/portal_assets/` avec une extension couverte
     par `_ASSET_TYPES` (sinon `_load_assets()` l'ignore silencieusement) ;
   - référence uniquement via `asset_url(name)`, jamais de chemin en dur
     vers `/portal-assets/...` ;
   - budget à respecter : les seuils de
     `tests/test_portal_profile_performance.py` (`portal.css < 105000`
     octets, somme des six JS du profil `< 60000` octets) ;
   - mise à jour de l'inventaire dans cet ADR (fichier, lignes/octets, pages
     qui le chargent).
5. **Dette explicite - `portal.css`.** Le fichier mesure 111712 octets pour
   un seuil de 105000 : dépassement de 6712 octets, déjà là. Deux options,
   à trancher hors de ce document : relever le budget avec une justification
   écrite, ou ouvrir une tranche CSS dédiée avec preuves visuelles. Aucun
   changement de code ou de seuil dans le cadre de cet ADR.
6. **Polices dupliquées : acceptées, sous conditions.** La duplication est
   tolérée tant que les deux artefacts restent séparés (build Vite d'un côté,
   assets API de l'autre). Si une police change, resynchroniser les deux
   copies à la main et vérifier les md5. L'unification n'est envisagée que
   si un mécanisme de build partagé est introduit.

## Alternatives considérées et rejetées pour l'instant

- **Migrer le portail en React (SPA ou SSR React).** Rejeté pour l'instant :
  coût et risque sur le SEO (métas serveur, sitemap, indexation), le
  hors-ligne PWA (service worker à la racine, page `/hors-ligne`) et le
  sans-JavaScript (repli `<noscript>` audio, formulaires `POST`). À
  réévaluer sur les déclencheurs ci-dessous, pas par défaut.
- **Iframe / embed d'une surface dans l'autre.** Rejeté : deux sessions et
  deux périmètres de cache différents (service worker racine du portail,
  assets versionnés par hash), et frontière d'audience brouillée pour un
  gain nul sur les recouvrements constatés, qui sont déjà côté API.
- **Statu quo non documenté.** Rejeté : c'est précisément ce que le mineur
  m4 demande de fermer ; sans cette frontière écrite, chaque nouvel asset ou
  page rouvre le débat au cas par cas.

## Déclencheurs de révision

Réouvrir cet ADR si l'un de ces faits survient :

- la part du trafic portail (ou son absence de mesure) rend la frontière
  coûteuse à maintenir sans bénéfice identifiable ;
- un SSR React viable est prouvé sur les trois exigences du portail (SEO,
  sans-JS, PWA hors-ligne) avec des preuves, pas seulement une maquette ;
- le budget assets est franchi durablement (`portal.css` reste au-dessus de
  105000 octets sans tranche de réduction, ou la somme des JS du profil
  approche 60000 octets) ;
- une police change et les md5 des deux copies divergent ;
- un mécanisme de build partagé est introduit (il deviendrait alors le bon
  moment pour unifier les polices) ;
- une fonction auditeur est demandée dans la console, ou une fonction de
  gestion dans le portail : la frontière doit être revisitée avant, pas après.

## Conséquence

Aucun changement de comportement : cet ADR fige l'existant mesuré, nomme la
dette CSS et la duplication de polices, et donne une règle de décision pour
les futurs assets et pages. Les deux chantiers ouverts (seuil CSS, polices)
restent des sujets séparés, à traiter avec leurs propres preuves.
