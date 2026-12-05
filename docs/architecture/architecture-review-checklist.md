# Checklist de revue architecturale (PR / proposal)

> À utiliser pour les changements modérés et majeurs. Copier/coller la section pertinente dans la PR ou la proposal. Voir `docs/architecture/change-governance.md`.

## Qualification

- [ ] Type de changement identifié: local / modéré / majeur / exception temporaire.
- [ ] Domaine(s) propriétaire(s) identifié(s).
- [ ] ADR/proposal créé(e) si requis.

## Frontières et dépendances

- [ ] Pas de nouveau cycle d’import.
- [ ] Pas de dépendance interdite (domaine -> HTTP/SQL/S3 direct hors adaptateur prévu).
- [ ] La responsabilité du module reste claire; extraction planifiée si fichier devient trop large.
- [ ] Les dépendances entrantes/sortantes sont documentées.

## Contrats et compatibilité

- [ ] Contrats HTTP/OpenAPI mis à jour si nécessaire.
- [ ] Changements de schéma/job/event documentés.
- [ ] Compatibilité ascendante évaluée; dépréciation planifiée si rupture.
- [ ] Impact sur consommateurs connus évalué.

## Données et migrations

- [ ] Table/donnée propriétaire identifiée.
- [ ] Migration forward documentée/testée.
- [ ] Rollback/compatibilité rollout documenté.
- [ ] Compatibilité SQLite/PostgreSQL vérifiée ou isolée derrière port.
- [ ] Backfill/rétention/purge évalués.

## États, idempotence et reprise

- [ ] États/transitions explicites.
- [ ] Frontières transaction DB identifiées.
- [ ] Effets externes S3/workers/mail/webhooks identifiés.
- [ ] Idempotence définie pour opérations mutables critiques.
- [ ] Retry/backoff/timeout définis.
- [ ] Compensation/réconciliation définie pour échecs partiels.

## Sécurité et exploitation

- [ ] AuthN/AuthZ/scopes vérifiés.
- [ ] Données sensibles non loguées.
- [ ] Audit/observabilité ajoutés si nécessaire.
- [ ] Quotas/limites/perf évalués.
- [ ] Runbook/impact opérationnel documenté.

## Tests

- [ ] Tests unitaires/intégration pertinents ajoutés.
- [ ] Tests contrat/non-régression ajoutés si contrat touché.
- [ ] Tests concurrence/reprise/fault injection évalués pour flux multi-systèmes.
- [ ] Tests non exécutés listés avec raison.

## Exceptions

- [ ] Aucune exception cachée.
- [ ] Si exception temporaire: périmètre, risque, garde-fous, propriétaire, date d’expiration, issue de retrait documentés.