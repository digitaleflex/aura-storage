# Portail public — release / réconciliation

## Contexte

Le portail public peut être déployé via une image Docker dérivée lorsque le
worktree contient des refactors non liés ou que le conteneur runtime est en
lecture seule. Cela crée un risque de dérive entre:

- le code versionné dans git,
- l’image effectivement en production,
- un contexte de build temporaire (ex. `/tmp/opencode/aura-mobile-build/`).

## Règles

1. **Ne pas rebuilder/redeployer depuis un worktree sale** sans audit explicite.
2. Toute correction portail live doit finir en **commits/PR propres** sur base
   `origin/main` (ou branche de release dédiée).
3. L’image déployée doit être reconstruite depuis une source versionnée.
4. Conserver les tags de rollback avant chaque bascule.

## Checklist release

- [ ] Worktree propre ou worktree dédié pour le portail.
- [ ] Tests ciblés verts: `test_public_portal.py`, `test_public_portal_a11y.py`,
      `test_public_classification.py` (+ sécurité si concerné).
- [ ] PR revue/mergée (pas de patch uniquement dans image dérivée).
- [ ] Image construite depuis commit/tag identifié.
- [ ] Tag rollback créé (`aura-api:pre-...`).
- [ ] Déploiement `docker compose up -d --force-recreate aura-001-api`.
- [ ] Vérifications live: `/`, `/api/public/search/suggest?q=...`, assets hashés,
      parcours mobile/desktop, logs conteneur.

## Rollback

```bash
docker tag aura-api:pre-<tag> aura-api:local
docker compose up -d --force-recreate aura-001-api
docker compose ps aura-001-api
```

## État connu (audit 2026-12-02)

- Image live dérivée: `aura-api:mobile-instant3-20261201` (alias `aura-api:local`).
- Rollback tags: `pre-instant-20261201`, `pre-search-20261201`, `pre-mobile-20261201`.
- Correctifs portail doivent être réconciliés via PRs #425/#426 puis rebuild propre.
