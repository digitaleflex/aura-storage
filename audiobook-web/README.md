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
npm run build
npm run preview
```

## Références

- ADR-0011 : `docs/adr/ADR-0011-frontend-framework-audiobooks.md`
- Guide d'implémentation : `docs/audiobook/12-agent-implementation-guide.md`
- Garde-fous : `AGENTS.md`
- Doc produit/UX : `docs/audiobook/13-aura-experience-product-ux.md`