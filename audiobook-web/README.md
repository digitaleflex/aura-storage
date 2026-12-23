# AURA Audiobooks — Frontend

Interface web dédiée à AURA Audiobooks. Produit autonome, séparé de `web/` (AURA Vault).

## Statut

**Socle initial** — ADR-0011 (Accepté). Framework : React + Vite + TypeScript.

## Décisions validées

- Framework : React + Vite + TypeScript (ADR-0011)
- Répertoire : `audiobook-web/` (ADR-0011)
- Architecture : SPA, pas de SSR au lancement

## Décisions non validées (bloquantes)

- Topologie des origines et domaine public
- Stratégie CORS/cookies/CSRF détaillée
- Outil de génération du client API
- Outil de tests UI/E2E et pipeline CI
- Service Compose et routage Traefik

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

Le service worker n'est enregistré qu'en production. Les octets audio ne sont mis en cache que pour un téléchargement explicitement autorisé par le backend ; le streaming n'est jamais mis en cache implicitement. La lecture hors ligne est refusée pour un livre non téléchargé.

## Références

- ADR-0011 : `docs/adr/ADR-0011-frontend-framework-audiobooks.md`
- Guide d'implémentation : `docs/audiobook/12-agent-implementation-guide.md`
- Garde-fous : `AGENTS.md`
- Doc produit/UX : `docs/audiobook/13-aura-experience-product-ux.md`