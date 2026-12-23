# ADR-0011 — Choix du framework et de l'architecture frontend AURA Audiobooks

- Statut: Accepté
- Date: 2026-12-20
- Approuvé le: 2026-12-20
- Auteurs: propriétaire du produit (validation), agent (rédaction)
- Issue/PR: EPIC #650 (UX-01), #651 (UX-02), dépendance documentée dans `docs/audiobook/12-agent-implementation-guide.md` §7
- Domaines: frontend Audiobooks, UX, intégration API, déploiement
- Remplace: N/A
- Remplacé par: N/A

## État consolidé au 23-12-2026

Les décisions de cet ADR sont acceptées. Le scaffold `audiobook-web/` existe. L'implémentation n'est toutefois pas complète :
- le workflow frontend exécute typecheck, Vitest, build et build Docker ;
- Playwright et axe-core, bien que prévus dans la stratégie cible, ne sont pas encore intégrés ;
- le service frontend n'est pas encore déclaré dans `docker-compose.audiobook.yml` ;
- le service worker est implémenté manuellement, sans dépendance `vite-plugin-pwa` ;
- plusieurs parcours UX utilisent encore des mocks ou des états locaux (voir `docs/audiobook/15-ux-closure-audit.md`).

Ce statut d'implémentation ne remet pas en cause les décisions d'architecture acceptées ; il décrit le travail restant.

## Contexte

AURA Audiobooks est un produit autonome dans le dépôt commun `digitaleflex/aura-storage`. L'interface Vault (`web/`) est un produit distinct et protégé. À la rédaction initiale de cet ADR, aucun frontend dédié n'existait ; depuis, le socle `audiobook-web/` en React + Vite + TypeScript a été créé. Le service backend `audiobook/` expose l'API FastAPI sous `/api/v1`, tandis que le portail public historique (`api/public_ui.py`) reste un prototype à migrer.

Le guide d'implémentation Audiobooks (`docs/audiobook/12-agent-implementation-guide.md` §7) liste comme bloquants pour le scaffold frontend :

| Décision à l'ouverture de l'ADR | Statut historique |
|---|---|
| Framework frontend | À valider à l'ouverture ; validé ci-dessous |
| Dossier frontend dédié | À valider à l'ouverture ; validé ci-dessous |
| Origines frontend/API | À valider à l'ouverture ; validées ci-dessous |
| CORS, cookies, CSRF et OIDC | À valider à l'ouverture ; validés ci-dessous |
| Contrat API et client typé | À valider à l'ouverture ; validés ci-dessous |
| Tests UI/E2E et CI | À valider à l'ouverture ; stratégie cible validée ci-dessous |
| Compose, Traefik et déploiement | À valider à l'ouverture ; stratégie cible validée ci-dessous |

L'EPIC UX-01 (#650) pose le système de design et l'EPIC UX-02 (#651) pose l'onboarding. Le présent ADR a été accepté le 20-12-2026 ; ses décisions sont la référence technique. La table ci-dessus décrit les inconnues au moment de l'ouverture de la décision, et non l'état actuel.

### Contraintes connues

- **Séparation stricte** : le frontend Audiobooks ne doit pas toucher `web/`, ni réutiliser ses composants sans ADR dédié.
- **API backend Audiobooks** : FastAPI, prefix `/api/v1`, authentification Google OIDC côté backend, grants courts pour média, sessions auditeur distinctes des opérateurs Vault.
- **PWA et écoute hors ligne** : le portail public historique possède déjà PWA + téléchargement hors ligne ; la nouvelle interface doit au moins égaler cette capacité.
- **Mobile-first** : cible de référence 390 px, desktop secondaire.
- **Accessibilité** : WCAG AA, clavier, focus visible, `prefers-reduced-motion`.
- **Équipe** : petite (probablement 1–3 développeurs), besoin de vélocité et de maintenabilité.
- **Déploiement** : Docker Compose + Traefik, ports 80/443 uniquement sur l'hôte.
- **État actuel** : les décisions d'architecture ont été approuvées le 20-12-2026 ; leur mise en œuvre est suivie séparément.

## Décision

**Framework retenu : Option A — React + Vite (SPA).**

Le frontend Audiobooks sera une application monopage React bundlée par Vite, déployée comme assets statiques. Cette décision valide le point bloquant « Framework frontend » du guide d'implémentation (§7). Les autres points bloquants (dossier, origines, CORS/cookies/CSRF, client API, tests, déploiement) restent à valider au fur et à mesure de l'implémentation, conformément au plan de mise en œuvre de cet ADR.

**Périmètre décidé maintenant :**
- Framework : React + Vite + TypeScript.
- Architecture : SPA (pas de SSR au lancement).
- PWA via service worker ; le scaffold actuel utilise un service worker manuel (`public/sw.js`) et n'installe pas `vite-plugin-pwa`.
- Client API typé généré depuis OpenAPI FastAPI.
- Authentification déléguée au backend (cookies, CSRF).
- Nom définitif du dossier frontend : `audiobook-web/`.

**Périmètre décidé (validé 2026-12-20) :**
- Topologie des origines : same-origin (frontend + API sur AUDIOBOOK_DOMAIN, API sous /api/v1). Pas de sous-domaine dédié.
- CORS : non nécessaire (same-origin). Cookies : SameSite=Lax; Secure; HttpOnly sur le domaine partagé. CSRF : token sur routes mutantes (existant). OIDC : redirection via backend, frontend ne touche jamais au token.
- Client API typé : openapi-typescript (types only, fetch natif). Script npm run gen:api. Régénéré en CI.
- Tests/E2E/CI : Vitest + Testing Library (unitaires), Playwright (E2E), axe-core (a11y). Pipeline : lint → tsc → vitest → build → playwright → axe.
- Compose/Traefik : conteneur nginx dans docker-compose.audiobook.yml, routage par path (/ → frontend, /api → backend).

**Périmètre non décidé :** aucun choix d'architecture frontend restant dans le périmètre de cet ADR. Les écarts de réalisation et les fonctionnalités UX non intégrées sont suivis dans les issues et le rapport d'audit.

## Options considérées

### Option A — React + Vite (SPA)

- **Description** : application monopage React, bundlée par Vite, déployée comme assets statiques servis par nginx ou directement par Traefik.
- **Avantages** :
  - Stack largement maîtrisée, écosystème mature (React Router, TanStack Query, Zustand).
  - Build rapide, HMR excellent pour le DX.
  - Pas de contrainte serveur : le frontend est un ensemble de fichiers statiques.
  - PWA possible via `vite-plugin-pwa` (service worker, cache, offline).
  - Facile à intégrer dans le Compose existant (conteneur nginx ou assets dans l'image backend).
  - Pas de couplage avec un runtime Node en production.
- **Inconvénients** :
  - SEO limité (SPA) — acceptable pour une app d'écoute authentifiée, mais moins bon pour la découverte publique.
  - Gestion du routing et du SSR à la main si besoin futur.
  - Pas de rendu serveur pour les métadonnées Open Graph (partage social).
- **Risques** : faible. La principale question est la stratégie d'authentification (cookies cross-origin ou tokens).

### Option B — Next.js (App Router)

- **Description** : framework React full-stack avec rendu serveur (SSR/SSG), routing intégré, API routes.
- **Avantages** :
  - SSR/SSG pour le SEO et les métadonnées sociales (partage de livres).
  - Routing et layouts intégrés.
  - Optimisation d'images et de polices.
  - Écosystème React complet.
- **Inconvénients** :
  - Runtime Node en production (conteneur supplémentaire ou mode standalone).
  - Complexité accrue : server components, streaming, cache, middleware.
  - Couplage avec le runtime Next.js ; mises à jour majeures parfois disruptives.
  - Surdimensionné pour une app principalement authentifiée (dashboard/écoute), où le SEO compte peu.
  - Risque de dérive vers l'ajout de logique serveur côté frontend (duplication avec le backend Audiobooks).
- **Risques** : moyen. Complexité opérationnelle et tentation de mélanger logique métier frontend/backend.

### Option C — SvelteKit

- **Description** : framework full-stack basé sur Svelte, avec SSR/SSG et routing intégré.
- **Avantages** :
  - Bundle plus léger, performance runtime supérieure.
  - Syntaxe concise, moins de boilerplate.
  - SSR/SSG natif.
- **Inconvénients** :
  - Écosystème plus petit que React (composants, bibliothèques UI, tooling).
  - Moins de développeurs familiers avec Svelte.
  - Moins de bibliothèques d'accessibilité et de composants matures.
  - Risque d'isolement de l'équipe sur un stack moins répandu.
- **Risques** : moyen. Disponibilité des développeurs et des bibliothèques.

### Option D — Ne rien faire / différer le frontend dédié

- **Description** : continuer à utiliser le portail public historique (`api/public_ui.py`) comme interface auditeur.
- **Avantages** : zéro travail frontend nouveau.
- **Inconvénients** : le portail historique n'est pas prévu pour les parcours premium, l'onboarding guidé, les ambiances, AURA Mind, etc. Il accumule de la dette et mélange stockage et commerce.
- **Risques** : élevé à moyen terme. Bloque toute la vision AURA Experience.

## Recommandation

**Option A — React + Vite (SPA)** est recommandée pour les raisons suivantes :

1. **Adéquation au produit** : AURA Audiobooks est une application principalement authentifiée (écoute, bibliothèque, progression). Le SEO est secondaire ; la découverte publique peut être gérée par le portail historique ou des pages statiques légères.
2. **Vélocité** : l'équipe est petite. React + Vite offre le meilleur ratio familiarité/outillage. TanStack Query couvre la gestion des données serveur ; React Router couvre le routing.
3. **Simplicité opérationnelle** : assets statiques, pas de runtime Node en production, intégration Compose simple (nginx ou assets copiés dans l'image backend).
4. **PWA** : `vite-plugin-pwa` couvre service worker, cache et offline sans complexité serveur.
5. **Évolutivité** : si le SEO devient critique, une migration vers Next.js ou l'ajout de pages statiques côté Vault reste possible sans réécrire les composants React.
6. **Alignement avec les garde-fous** : pas de logique serveur côté frontend, pas de tentation de dupliquer le backend Audiobooks.

**Ce qui ne change pas** : le backend Audiobooks reste l'autorité unique pour les droits, l'authentification et la progression. Le frontend est un client.

## Architecture de référence validée

### Structure de répertoire

```
aura-storage/
├── web/                    # Vault (protégé, inchangé)
├── audiobook/              # Backend métier (inchangé)
├── audiobook-web/          # Frontend Audiobooks (dossier validé par ADR-0011)
│   ├── src/
│   │   ├── app/            # Routing, layout, providers
│   │   ├── components/     # Composants design system (tokens, primitives)
│   │   ├── features/       # Par domaine : discover, player, library, moments, insights, plans
│   │   ├── services/       # Client API typé, auth, storage
│   │   └── styles/         # Tokens CSS, thèmes, ambiances
│   ├── public/             # Assets statiques, manifest PWA
│   ├── index.html
│   ├── vite.config.ts
│   └── package.json
├── docs/adr/
└── ...
```

Le nom `audiobook-web/` est le dossier validé et utilisé.

### Gestion des contrats API

- **OpenAPI** généré par FastAPI (`/openapi.json`) comme source de vérité.
- **Client typé** généré via `openapi-typescript` ou `orval` (à valider) à partir du schéma OpenAPI.
- Le client généré est versionné dans le repo et régénéré en CI.
- Les endpoints sont vérifiés contre le backend réel avant tout appel.

### Authentification et origines

- **Same-origin** : frontend et API partagent `AUDIOBOOK_DOMAIN`, avec l'API sous `/api/v1`.
- **Cookies** : le backend gère les sessions auditeur ; cookies `HttpOnly`, `Secure`, `SameSite=Lax`, transmis avec `credentials: 'include'`.
- **CORS** : non requis pour ce routage same-origin.
- **CSRF** : token requis sur les routes mutantes.
- **OIDC** : le frontend redirige vers le backend ; le backend gère le callback et la session. Le frontend ne manipule pas de jeton OIDC.

### Déploiement

- **Conteneur frontend** : image nginx servant les assets statiques buildés par Vite.
- **Overlay Compose** : ajout d'un service `audiobook-web` dans `docker-compose.audiobook.yml` (ou un nouveau overlay).
- **Traefik** : routage par host/path vers le conteneur frontend.
- **Build** : `npm run build` produit `dist/`, copié dans l'image nginx.

### Tests

- **Unitaires** : Vitest + Testing Library (composants, hooks, services).
- **E2E** : Playwright (parcours utilisateur, accessibilité, responsive).
- **Accessibilité** : axe-core dans les tests E2E.
- **CI** : lint (ESLint), type-check (tsc), tests, build, audit accessibilité.

État d'implémentation : le package réel utilise Vitest + Testing Library et le workflow exécute typecheck, tests unitaires, build et build Docker. Playwright et axe-core sont prévus par la décision, mais ne sont pas encore présents dans le workflow au 23-12-2026.

## Conséquences

### Positives

- Vélocité maximale pour une petite équipe.
- Pas de runtime serveur supplémentaire en production.
- PWA et offline possibles sans complexité.
- Séparation claire frontend/backend (pas de logique métier côté client).
- Composants React réutilisables entre les features.

### Négatives / coût

- SEO limité pour la découverte publique (acceptable pour MVP).
- Pas de SSR pour les métadonnées sociales (partage de liens de livres).
- Gestion manuelle du routing et des layouts (React Router).
- Le client API typé doit être régénéré et versionné (processus à automatiser).

### Impact opérationnel

- Ajout d'un conteneur frontend dans le Compose.
- Configuration Traefik pour le nouveau sous-domaine.
- Pipeline CI pour build/test frontend.
- Documentation des commandes de développement local.

### Impact sécurité

- Aucun secret dans le frontend (règle AGENTS.md §5).
- Authentification déléguée au backend.
- CORS/CSRF configurés côté backend.
- Aucun appel direct au stockage objet.

### Impact données/migrations

- Aucune migration de données (frontend = client).
- Préférences d'ambiance/thème peuvent être locales avant connexion.

### Impact contrats/API

- Le client typé est généré depuis OpenAPI ; toute évolution d'API doit mettre à jour le client. La présence des types générés ne prouve pas que tous les écrans utilisent déjà ce client.
- Les endpoints sont vérifiés contre le backend avant utilisation.

## Plan de mise en œuvre

1. **ADR accepté** le 20-12-2026.
2. **Scaffold** : `audiobook-web/` existe avec Vite + React + TypeScript, routing et providers.
3. **Design system** : tokens et composants initiaux présents ; validation visuelle et accessibilité encore à prouver.
4. **Client API** : schéma OpenAPI et types générés présents.
5. **Authentification** : stratégie backend same-origin définie ; intégration bout en bout à valider sur environnement déployé.
6. **Onboarding** : écrans présents, mais recommandations, aperçu, migration compte et instrumentation restent incomplets (voir audit UX).
7. **PWA** : service worker et cache offline manuels présents ; vérifier le flux de grant backend de bout en bout.
8. **Déploiement** : Dockerfile et workflow de build frontend présents ; service frontend à intégrer dans l'overlay Compose/Traefik.

### Compatibilité / migration

- Le portail public historique reste en place pendant la migration.
- Aucune suppression de l'existant avant validation du nouveau frontend.
- Les données de progression sont déjà côté backend (pas de migration frontend).

### Rollback

- Le frontend est un client : un rollback consiste à revenir à la version précédente des assets statiques.
- Le backend et les données ne sont pas affectés.

### Observabilité

- Métriques frontend : temps de chargement, erreurs JS, taux d'échec API.
- Logs d'accès Traefik pour le frontend.
- Événements produit déjà définis dans la doc produit/UX.

### Tests requis

- Tests unitaires (Vitest) pour composants et services.
- Tests E2E (Playwright) pour les parcours principaux.
- Tests d'accessibilité (axe-core) dans les E2E.
- Vérification responsive (390 px et desktop).
- Vérification `prefers-reduced-motion`.

## Critères de réévaluation

Revisiter cette décision si :
- le SEO devient un critère business majeur (passage à Next.js ou ajout de SSR).
- l'équipe dépasse 5 développeurs (évaluation de la complexité).
- les besoins en rendu serveur deviennent critiques (métadonnées sociales, partage).
- le portail public historique est définitivement remplacé et ses fonctionnalités PWA ne sont pas couvertes par le nouveau frontend.

## Références

- Issues/PR : EPIC #650 (UX-01), #651 (UX-02), #652 (UX-03), #653 (UX-04), #654 (UX-05)
- Docs : `docs/audiobook/12-agent-implementation-guide.md` §4, §7, §11 ; `docs/audiobook/13-aura-experience-product-ux.md` §3, §4, §8 ; `AGENTS.md` §4, §6
- Code : `audiobook/main.py`, `audiobook/config.py`, `docker-compose.audiobook.yml`, `api/public_ui.py` (portail historique)