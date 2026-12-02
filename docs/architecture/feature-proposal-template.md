# Proposition de fonctionnalité / changement structurant

> Utiliser ce template pour toute capacité nouvelle ou évolution structurante. Pour un petit changement local, la PR normale suffit. Voir `docs/architecture/change-governance.md`.

## Résumé

- Titre:
- Issue/PR:
- Auteur:
- Date:
- Statut: Brouillon | En revue | Accepté | Rejeté | Implémenté
- Niveau: modéré | majeur

## Problème et valeur métier

- Problème observé:
- Utilisateurs / acteurs concernés:
- Valeur métier:
- Pourquoi maintenant:
- Hors périmètre:

## Domaine propriétaire

- Domaine propriétaire:
- Domaines impactés:
- Propriétaire des données:
- Propriétaire opérationnel:

## Données possédées et migrations

- Tables/colonnes/index créés ou modifiés:
- Source de vérité:
- Migration forward:
- Migration rollback:
- Compatibilité SQLite/PostgreSQL:
- Backfill / réindexation:
- Rétention / purge:

## Cas d’utilisation et contrats

- Cas d’utilisation principaux:
- Endpoints/API/CLI/UI impactés:
- Changements OpenAPI/schéma:
- Contrats jobs/événements/webhooks:
- Compatibilité ascendante / dépréciation:

## Dépendances entrantes/sortantes

- Dépendances entrantes (qui appelle):
- Dépendances sortantes (S3, DB, workers, services externes):
- Dépendances interdites à éviter:
- Impact sur les modules existants:

## Sécurité et autorisations

- Acteurs autorisés:
- Scopes/capabilities/rôles:
- Données sensibles:
- Audit requis:
- Menaces / abus / rate limiting:

## États, idempotence et reprise

- États/transitions:
- Invariants:
- Frontières transaction DB:
- Effets externes (S3, mail, webhook, etc.):
- Idempotence / clés / déduplication:
- Retry / backoff / timeout:
- Compensation / réconciliation:

## Observabilité

- Logs structurés:
- Métriques:
- Audit events:
- Alertes / SLO impacté:
- Dashboard/runbook:

## Stratégie de test

- Tests unitaires:
- Tests intégration:
- Tests contrat/OpenAPI:
- Tests concurrence/reprise/fault injection:
- Tests SQLite/PostgreSQL:
- Tests non exécutés + raison:

## Impact performance et exploitation

- Charge attendue (QPS, volume, taille, latence):
- Impact DB/S3/CPU/disque/réseau:
- Limites / quotas / pagination:
- Runbook opérationnel:
- Coût infra/maintenance:

## Rollout et rollback

- Plan de déploiement:
- Feature flag / migration progressive:
- Critères de succès:
- Critères de rollback:
- Nettoyage post-rollout:

## Décision / ADR

- ADR requis: oui/non
- Lien ADR:
- Exceptions temporaires: