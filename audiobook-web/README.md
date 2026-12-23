# AURA Audiobooks — Frontend

Interface web dédiée à AURA Audiobooks. Produit autonome, séparé de `web/` (AURA Vault).

## Statut

**Socle frontend en cours d'intégration** — ADR-0011 (Accepté). Framework : React + Vite + TypeScript. Les écrans et composants présents ne signifient pas que tous les parcours sont connectés aux API ou validés en production.

## Décisions validées

- Framework : React + Vite + TypeScript (ADR-0011)
- Répertoire : `audiobook-web/` (ADR-0011)
- Architecture : SPA, pas de SSR au lancement

## Décisions validées par ADR-0011

- Same-origin : frontend et API sur `AUDIOBOOK_DOMAIN`, API sous `/api/v1`.
- OIDC délégué au backend ; cookies HttpOnly/Secure/SameSite=Lax et CSRF sur mutations.
- Client typé `openapi-typescript` depuis le schéma OpenAPI.
- Vitest + Testing Library pour les tests unitaires.
- Nginx statique, Compose + Traefik et routage par path.

## Écarts d'implémentation à traiter

- Le service `audiobook-web` n'est pas encore déclaré dans `docker-compose.audiobook.yml`.
- Le workflow actuel lance typecheck, Vitest, build et build Docker ; Playwright et axe-core ne sont pas encore intégrés.
- Plusieurs écrans consomment encore des données mockées ou des états locaux. Voir `docs/audiobook/15-ux-closure-audit.md` et issue #685.

## Développement

```bash
npm install
npm run dev
```

## Build

```bash
npm run typecheck
npm run build
npm run preview
```

## Écoute hors ligne

- `public/sw.js` : service worker (coquille applicative + cache audio, support des requêtes `Range` pour la lecture/le seek).
- `src/features/offline/` : stockage des téléchargements (Cache Storage + métadonnées locales), bouton de téléchargement et indicateur hors ligne.
- `src/hooks/useOfflineStatus.ts` / `useOfflineDownloads.ts` : état réseau et téléchargements côté interface.

Le service worker n'est enregistré qu'en production. La politique de production doit continuer à exiger un grant backend autorisé avant tout téléchargement ; le streaming n'est jamais mis en cache implicitement. La présence de la logique de cache ne prouve pas que le flux de téléchargement est déjà intégré de bout en bout au backend.

## Références

- ADR-0011 : `docs/adr/ADR-0011-frontend-framework-audiobooks.md`
- Guide d'implémentation : `docs/audiobook/12-agent-implementation-guide.md`
- Garde-fous : `AGENTS.md`
- Doc produit/UX : `docs/audiobook/13-aura-experience-product-ux.md`