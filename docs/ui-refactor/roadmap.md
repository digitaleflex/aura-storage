# Roadmap de refonte UI — Portail public `/profil#bibliotheque`

**Branche de référence :** `main` (HEAD `f2fb5cd` au moment de l'audit)
**Branche d'audit :** `feature/ui-audit`
**Principe :** une série = une branche = un objectif vérifiable = des tests dédiés = une PR. Aucune série non validée n'est fusionnée dans `main`.

> ⚠️ Le portail public est **server-renderé** (`api/public_ui.py`), avec CSS/JS vanilla dans `api/portal_assets/`. Les phases « React/Next.js » du brief générique se traduisent ici par des modifications de gabarits Python, de `portal.css` et de scripts externes. Le React `web/` n'est concerné que pour les tests Playwright (`web/e2e/profile-sidebar.spec.ts`) et uniquement si la charte de la console doit suivre.

---

## 1. Correspondance des priorités

| Priorité | Série | Branche | Objectif mesurable |
|---|---|---|---|
| **P0** | Layout & navigation | `feature/ui-layout` | Contenu à 1 280–1 440 px, sidebar 240–260 px, plus de saut initial, barre mobile non chevauchante |
| **P0** | Design system | `feature/ui-design-system` | Tokens uniques, palette du brief, focus/contrastes conformes, zéro valeur codée en dur divergente |
| **P1** | Bienvenue & média | `feature/ui-dashboard-home` | Bloc d'accueil avec action principale, carte de reprise immersive desktop / compacte mobile |
| **P1** | Bibliothèque | `feature/ui-library` | Recherche, filtres, tri, vues liste/grille, détails, actions contextuelles sur données réelles |
| **P1** | Responsive | `feature/ui-responsive` | 9 résolutions sans débordement, cibles tactiles ≥ 44 px |
| **P2** | Statistiques | `feature/ui-analytics` | 4 indicateurs synthétiques + 2 graphiques maximum, légendes et états vides |
| **P2** | Lecteur | `feature/ui-media-player` | Reprise preserving position, raccourcis, mini-lecteur si compatible |
| **P2** | Paramètres & profil | `feature/ui-settings` | « Zone sensible » regroupant la suppression, double confirmation |
| **P3** | Accessibilité & polish | `feature/ui-polish` | WCAG AA, clavier, `prefers-reduced-motion`, focus visible |
| **P3** | Performance | `feature/ui-performance` | Requêtes éliminées (playlists redondantes), CSS allégé, bundle JS stable |
| **P3** | Tests de régression | `feature/ui-regression-tests` | Pytest + E2E Playwright + captures toutes résolutions |
| **Finale** | Intégration | `integration/ui-redesign` | PR finale vers `main` après validation complète |

L'ordre d'intégration est contraignant : **design system → layout → pages dépendantes → responsive → polish → tests → intégration**. Le responsive est vérifié à chaque série, pas seulement à la fin.

---

## 2. Séries détaillées

### S00 — Audit et préparation ✅ (en cours de livraison)

- **Branche :** `feature/ui-audit`
- **Tâches :** explorer le dépôt, identifier la surface réelle, cartographier routes/composants/tests, produire captures avant.
- **Fichiers créés :** `docs/ui-refactor/{audit,roadmap,component-inventory}.md`, `docs/ui-refactor/evidence/before/*.png`.
- **Fichiers modifiés :** aucun code applicatif.
- **Validation :** `git status` propre hors `docs/` ; aucune fonctionnalité touchée.

### S01 — Design System (`feature/ui-design-system`)

Dépend de : S00. Dépendance de : toutes les séries.

1. Remplacer les jetons de `:root` (`portal.css:10-40`) par la palette du brief en conservant les noms de variables (`--nuit`, `--encre`, `--graphite`, `--aurore`) pour limiter le diff.
2. Résoudre le conflit de police : Inter disponible localement ; Geist absent et non téléchargeable sous CSP stricte → défaut **Inter + system-ui**. Documenter le choix dans `docs/ui-refactor/design-decisions.md`.
3. Ajouter les jetons manquants : `--line` (utilisé 17× sans définition), espacements 4/8/12/16/24/32, durées d'animation, rayons unifiés 12/16.
4. Remplacer les valeurs codées en dur (`:526,545,573-576,632,670,676…`) par des jetons.
5. Uniformiser primitives : boutons primaire/secondaire/terciaire/destructif, champs, badges, cartes, onglets, skeleton, toast, empty state, dialog.
6. Focus visible 2 px / offset 2 px, contrastes recalculés (`#F97316` sur `#0B0B0D`), `prefers-reduced-motion` conservé.
7. Mettre à jour `tests/test_public_portal.py:1065-1074` (test de charte) **uniquement** pour refléter la nouvelle direction explicitement validée, et ajouter un test de présence de `--line`.

**Fichiers :** `api/portal_assets/portal.css`, `tests/test_public_portal.py`, `docs/design/charte-nuit-aurore/README.md` (ou nouveau `docs/ui-refactor/charte.md`), `docs/ui-refactor/design-decisions.md`.
**Commandes :** `.venv/bin/python -m pytest tests/test_public_portal.py -q --timeout=45`, `.venv/bin/python -m ruff check api tests`, capture 1440/390.
**Gate :** contraste AA vérifié, zéro `on*` inline, postflight CSS OK.

### S02 — Architecture du layout (`feature/ui-layout`)

Dépend de : S01.

1. `.profile-shell` : `max-width` 760 px → ~1 440 px ; padding 28–36 px ; `.profile-layout` en grille `240-260px / 1fr` avec gap 20–24 px.
2. Réorganiser `profile_page()` (`:1370-1421`) en sections porteuses : en-tête de bienvenue, reprise, aperçu synthétique, bibliothèque, compte. **Conserver tous les IDs d'ancrage** (`tests/test_public_profile_sidebar.py:30`).
3. Corriger le saut initial : `library-tabs.js:76` ne doit pas modifier l'URL lors de l'activation initiale ; `profile-nav.js` ne doit pas surligner « Ma bibliothèque » au chargement sans hash explicite.
4. Sidebar : groupes fonctionnels (Vue d'ensemble / Espace personnel / Analyse / Compte) avec uniquement des entrées réelles. Corriger l'incohérence de breakpoint 641/900 (`profile-nav.js:89`).
5. Header : logo, recherche globale, notifications, avatar, menu déroulant, `aria-current` sur la page courante. La recherche doit pouvoir atteindre la bibliothèque du profil.
6. Mobile : barre basse non chevauchante (`padding-bottom` dynamique ou `position:sticky` étudié), feuille « Plus » accessible, safe-area.
7. Lien « Retour à la bibliothèque » → `/bibliotheque`.

**Fichiers :** `api/public_ui.py` (`profile_page`, `_profile_sidebar`, `_profile_bottombar`, `site_header`), `api/portal_assets/portal.css`, `api/portal_assets/library-tabs.js`, `api/portal_assets/profile-nav.js`, `tests/test_public_profile_sidebar.py`, `web/e2e/profile-sidebar.spec.ts`.
**Gate :** captures 1440/1280/768/390, aucun saut au chargement, ancores intactes, E2E sidebar vert.

### S03 — Bienvenue & média (`feature/ui-dashboard-home`)

Dépend de : S01, S02.

1. Séparer dateline (mercredi 09 décembre 2026), salutation, description courte, actions principales (« Importer un fichier », « Ma bibliothèque ») et carte de reprise.
2. Supprimer la statistique du bloc de bienvenue (elle appartient à la série analytics).
3. Carte de reprise : pochette agrandie, titre/auteur séparés, format de fichier réel si disponible, progression, bouton principal « Reprendre la lecture », menu secondaire.
4. Transmettre les champs `content_type`/`size_bytes` depuis `listen_dashboard._resume_item()` **sans invention de valeurs** ; si indisponibles, ne pas afficher le champ.
5. Mobile : pochette à gauche, titre à droite, bouton pleine largeur, barre de progression dessous.

**Fichiers :** `api/public_ui.py`, `api/usecases/listen_dashboard.py`, `api/portal_assets/portal.css`, `tests/test_public_profile_sidebar.py`, `tests/test_public_portal.py`.
**Gate :** pas de donnée factice, lien `?lecture=&t=` préservé, capture desktop/mobile.

### S04 — Bibliothèque (`feature/ui-library`)

Dépend de : S01, S02. **Chantier prioritaire.**

1. En-tête : titre, nombre réel d'éléments, bouton « Importer », recherche instantanée, filtres par type, tri (date d'ajout, nom, taille, dernière consultation), bascule liste/grille.
2. Implémenter recherche/filtre/tri **côté client sur les collections déjà rendues par le serveur** (données réelles, pas de faux pagination) ; réutiliser `common.js` pour la délégation d'événements et le CSP.
3. Lignes compactes : miniature/icône de type, nom, auteur, format · taille · durée **uniquement si disponibles**, date, menu contextuel.
4. Menu contextuel : lire/ouvrir, détails, renommer, télécharger, favori, supprimer — **uniquement les opérations réellement existantes** (pas de renommage factice).
5. Panneau de détails desktop à droite ; sur mobile, feuille modale (<details> ou `<dialog>` natif).
6. Chargement progressif réel (réutiliser le motif de `shelf.js:4-31` sur les éléments déjà présents) ; **pas de pagination visuelle factice** ; la pagination serveur reste celle de `/bibliotheque`.
7. Empty state « recherche sans résultat » + état de chargement cohérent.
8. Corriger les compteurs tronqués (100/100/500) ou les signaler explicitement.

**Fichiers :** `api/public_ui.py` (`_library_tabs`, `_in_progress_html`, `_finished_html`, `_favorites_html`, `_bookmarks_html`, `_playlists_html`), `api/portal_assets/library-tabs.js`, `api/portal_assets/common.js`, `api/portal_assets/portal.css`, `tests/test_public_profile_sidebar.py`, `tests/test_public_portal_phase3.py`.
**Gate :** toutes les mutations d'onglets conservées avec/sans JS, recherche sur données réelles, capture desktop/mobile.

### S05 — Statistiques (`feature/ui-analytics`)

Dépend de : S01, S02.

1. Découpler l'objectif/série des indicateurs synthétiques.
2. Quatre tuiles uniformes (fichiers, stockage si disponible, temps d'écoute, activité récente) avec icônes discrètes, valeurs dominantes, unités explicites, évolutions seulement calculables.
3. Deux graphiques maximum : activité sur 12 semaines et répartition des types/habitudes ; conserver le calendrier dans un bloc replié plutôt que comme graphique principal.
4. Légendes, périodes sélectionnables si le use-case les fournit, infobulles au survol, états vides.
5. Supprimer `--or` mort et les couleurs hors charte.

**Fichiers :** `api/public_ui.py` (`_figures_html`, `_trends_html`, `_goal_html`, `_calendar_html`), `api/usecases/public_profile.py` (si nouvel indicateur réel), `api/portal_assets/portal.css`, `tests/test_public_portal.py`.
**Gate :** exactitude des données (`listen_dashboard` = source unique), une colonne sur mobile, pas de graphique inventé.

### S06 — Lecteur (`feature/ui-media-player`)

Dépend de : S02, S03.

- Préserver intégralement `player.js` (706 lignes) : progression serveur `POST /api/public/progress`, reprise `?lecture=&t=`, chapitres, file d'attente, minuteur, plein écran, MediaSession, raccourcis.
- Améliorations possibles seulement si compatibles : états de lecture explicites, contrôle de volume, position restaurée, mini-lecteur persistant. **Aucune réécriture du lecteur** sans justification technique.
- Corriger les erreurs silencieuses identifiées (`player.js:93` ne vérifie pas `response.ok`, `:23` `JSON.parse` non protégé, `:672` fetch sans `keepalive`).
- Ne pas charger `player.js` sur `/profil` si le lecteur reste sur l'accueil : documenter le choix.

**Fichiers :** `api/portal_assets/player.js`, `api/public_ui.py`, `tests/test_public_portal.py`, `web/e2e/`.
**Gate :** lecture/pause/progression/resume testés, zéro régression sur accueil et fiche livre.

### S07 — Paramètres & profil (`feature/ui-settings`)

Dépend de : S01, S02.

1. Réorganiser `#compte` : informations, préférences, puis **« Zone sensible / Actions du compte »** contenant la suppression (conserver `id="supprimer"`).
2. Couleur d'avertissement réservée à cette zone ; explication des conséquences ; **double confirmation** (dialog natif + champ de confirmation) ; gestion d'erreur serveur.
3. Conserver `POST /profil/supprimer`, CSRF, anonymisation et redirection.
4. Formulaires : labels, validation, feedback, email readonly.

**Fichiers :** `api/public_ui.py`, `api/portal_assets/common.js` (confirmation), `api/portal_assets/portal.css`, `tests/test_public_profile_sidebar.py`, `tests/test_public_portal.py`, `tests/test_public_profile_usecase.py`.
**Gate :** `test_public_profile_sidebar.py:30` toujours vert, suppression réelle vérifiée.

### S08 — Responsive global (`feature/ui-responsive`)

Dépend de : S02-S07.

Tester 360×800, 375×812, 390×844, 430×932, 768×1024, 1024×768, 1280×800, 1440×900, 1920×1080. Corriger débordements, cartes étroites, textes tronqués, menus hors écran, graphiques illisibles, espacements, cibles tactiles, modales, zones de sécurité.

**Fichiers :** `api/portal_assets/portal.css`, gabarits concernés, `docs/ui-refactor/evidence/after-*/*.png`.
**Gate :** rapport de mesures `scrollWidth === clientWidth` pour les 9 résolutions.

### S09 — Accessibilité & micro-interactions (`feature/ui-polish`)

Dépend de : S08.

- Contrastes AA, labels accessibles, navigation clavier complète, ARIA correct, focus visible, transitions < 200 ms, `prefers-reduced-motion`.
- Corriger : piège de focus de la feuille « Plus », `aria-modal`, double modèle de focus des suggestions (`common.js:342-359`), calendrier non focusable, live region pour les favoris.

**Fichiers :** `api/public_ui.py`, `portal.css`, `common.js`, `library-tabs.js`, `profile-nav.js`, `tests/test_public_portal_a11y.py`, `web/e2e/a11y.spec.ts`.
**Gate :** Axe WCAG A/AA vert sur desktop et mobile.

### S10 — Performance & qualité (`feature/ui-performance`)

Dépend de : S09.

- Supprimer la requête `playlists` redondante (`routes_public_profile.py:160,190` + argument ignoré `public_ui.py:1182`).
- Éviter les rendus inutiles : le calendrier de 371 cellules reste server-renderé mais peut être différé/replié.
- Vérifier console JS, requêtes réseau, taille de `portal.css`, cache des assets versionnés, service worker.
- Lighthouse / Web Vitals sur snapshot local si l'environnement le permet ; ne pas dégrader les fonctionnalités pour les scores.

### S11 — Tests de régression (`feature/ui-regression-tests`)

Dépend de : S02-S10.

- Pytest complet, ruff, mypy (ratchet), build web.
- Compléter `web/e2e/profile-sidebar.spec.ts` : recherche/filtres/tri, vue grille, panneau détails, double confirmation, absence de saut initial, 390×844 et 768×1024.
- Captures après sur les 4 résolutions de référence ; comparer avec `docs/ui-refactor/evidence/before/`.

### S12 — Intégration finale (`integration/ui-redesign`)

1. Créer `integration/ui-redesign` depuis `main` à jour.
2. Fusionner les PR validées dans l'ordre des dépendances (S01 → S02 → …), résoudre les conflits sans écraser le travail.
3. Vérifier routes, styles globaux, duplications, CSP, postflight.
4. Tests complets + inspection visuelle desktop/mobile.
5. PR finale vers `main` — **aucune fusion directe**.

---

## 3. Protocole Git appliqué à chaque série

```bash
git status
git branch --show-current
git fetch origin
git switch main && git pull --ff-only origin main
git switch -c feature/<serie>
# commits petits et explicites : feat(ui): ..., fix(ui): ..., test(ui): ...
.venv/bin/python -m ruff check api audiobook scripts tests
.venv/bin/python -m pytest tests/ -q --timeout=45
cd web && npm run lint && npm run build
git push -u origin feature/<serie>
gh pr create --base main --head feature/<serie>
```

Pour les séries dépendantes, la PR cible la branche d'intégration (`integration/ui-redesign`) plutôt que `main`, conformément à la règle de fusion.

---

## 4. Risques et points d'attention

| Risque | Mitigation |
|---|---|
| Direction artistique en conflit avec la charte « Nuit & Aurore » existante | Décision explicite en S01 + test de charte mis à jour intentionnellement + doc de décision |
| Régression des mutations sans JavaScript | Conserver les formulaires POST et les ancres ; tests avec et sans JS |
| Fausse pagination / fausses données | Uniquement les données de `listen_dashboard` ; pas de pagination serveur simulée |
| CSP bloquant une nouvelle interaction | Scripts externes uniquement dans `/portal-assets/` ; `<dialog>`/`<details>` natifs |
| Divergence de la console React | Ne pas toucher `web/src/styles.css` sauf décision explicite ; documenter l'écart de palette |
| Déploiement du portail | `scripts/deploy.sh` + `scripts/portal-postflight.sh` obligatoires après chaque livraison visible |
| Branches historiques anciennes | Ne jamais repartir de `claude/*` ou `feat/profile-sidebar` : leur contenu est déjà sur `main` sous forme de squash |
