# Gouvernance du changement et des nouveaux domaines

> Issue: [#334](https://github.com/digitaleflex/aura-storage/issues/334)  
> Statut: proposition documentée (P2) — gouvernance légère, applicable au flux PR existant  
> Portée: évolutions structurantes, nouveaux domaines, contrats, schémas, workers, intégrations

## Objectif

Garder une architecture stable quand AURA ajoute des domaines, intégrations ou règles métier, sans imposer un comité lourd pour chaque petit changement. La gouvernance doit être **proportionnée**: un correctif local suit la revue normale; un changement structurant laisse une trace courte, versionnée et vérifiable.

## Quand appliquer cette gouvernance

| Type de changement | Exemples | Artefact requis |
|---|---|---|
| Local / non structurant | bugfix, refactor interne sans contrat, doc ponctuelle, test | PR normale |
| Structurant modéré | nouveau endpoint, champ API, job, migration compatible, nouvelle règle d’autorisation | Section “Impact architecture” dans PR + checklist revue |
| Structurant majeur | nouveau domaine, nouvelle table propriétaire, nouveau worker/process, intégration externe, changement de contrat, décision durable | Feature proposal + ADR + checklist revue |
| Exception temporaire | contournement dette, dépendance transitoire, feature flag temporaire, bypass contrôlé | Entrée d’exception dans ADR/proposal + date d’expiration + issue de retrait |

## Artefacts versionnés

| Artefact | Emplacement | Rôle |
|---|---|---|
| ADR | `docs/adr/ADR-XXXX-<slug>.md` | Décision durable, contexte, options, conséquences, statut |
| Template ADR | `docs/adr/TEMPLATE.md` | Format standard des ADR |
| Proposition de fonctionnalité | `docs/architecture/feature-proposals/FP-XXXX-<slug>.md` (ou lien issue/PR pour petits cas) | Cadrage avant implémentation structurante |
| Template proposition | `docs/architecture/feature-proposal-template.md` | Champs obligatoires |
| Checklist revue architecture | `docs/architecture/architecture-review-checklist.md` | Revue PR/proposal |
| Registre exceptions | section dans ADR/proposal concerné + issue de suivi | Dette/exception temporaire tracée |

## Processus léger

1. **Qualifier le changement**: local, modéré, majeur, exception.
2. **Identifier le domaine propriétaire**: voir politique de propriété ci-dessous.
3. **Rédiger le minimum utile**:
   - majeur: proposal + ADR brouillon (`Proposé`) avant implémentation large;
   - modéré: PR avec checklist complétée;
   - local: PR normale.
4. **Revue**: un reviewer code + un reviewer domaine/architecture quand le changement touche contrat, donnée, sécurité, état ou opération.
5. **Décider**: ADR passe à `Accepté`, `Rejeté`, ou `Remplacé`; l’exception reçoit une date de fin.
6. **Implémenter par incréments**: petits PR, tests, rollback/migration, observabilité.
7. **Clore**: mettre à jour docs, OpenAPI, ETAT-DES-FONCTIONNALITES, issues.

Aucun comité permanent n’est requis. Pour les changements majeurs, une revue asynchrone écrite (issue/PR/ADR) suffit; une réunion n’est nécessaire qu’en cas de désaccord bloquant ou risque élevé.

## Politique de propriété des domaines et données

### Règles

- **Chaque table a un domaine propriétaire.** Le propriétaire définit schéma, invariants, transitions, migrations et API d’accès.
- **Pas d’écriture cross-domaine directe par défaut.** Les autres domaines passent par un service applicatif, un port, ou une vue/lecture explicitement autorisée.
- **Les lectures cross-domaine** sont tolérées si elles sont stables, documentées et non couplées à des détails internes fragiles; préférer un read model ou une interface.
- **Les migrations** sont portées par le domaine propriétaire, avec compatibilité rollout/rollback documentée.
- **Les contrats publics** (HTTP/OpenAPI, événements, jobs, formats de fichiers) ne changent pas implicitement.

### Carte de propriété initiale

> Cette carte est un point de départ; elle doit être ajustée lors des extractions réelles. Les noms de modules cibles suivent ADR-0001.

| Domaine propriétaire | Tables / données principales | Code actuel principalement concerné | Responsabilités |
|---|---|---|---|
| auth/session | `users`, `sessions`, `identities`, magic links, rate limits publics | `api/auth.py`, `api/authz.py`, `api/routes_auth.py`, `api/identity.py` | AuthN/AuthZ, sessions, CSRF, M2M, scopes |
| objects/transfers | `objects`, `transfer_records`, `object_revisions`, multipart/intent fields | `api/routes_objects*.py`, `api/transfer.py`, `api/lifecycle.py`, `api/verifier.py`, `api/scrubber.py`, `api/storage_reconcile.py` | Cycle de vie objet, intents, commit/abort, intégrité, révisions |
| shares/public access | `shares`, `folder_shares`, public grants/tokens | `api/shares.py`, `api/folder_shares.py`, routes shares/public | Liens, révocation, expiration, accès public borné |
| folders | `folders` | `api/routes_folders.py`, repo folder methods | Hiérarchie logique, ownership, ACL dossier |
| collections/tags | collections/tags/membership | `api/routes_collections.py` | Organisation logique, visibilité |
| media/catalogue public | HLS/thumb metadata, publication, portail, covers | `api/media_worker.py`, `api/routes_hls.py`, `api/routes_covers.py`, `api/public_*`, `api/routes_public_*` | Dérivés média, publication, lecture publique |
| import | `import_jobs` | `api/import_worker.py`, `api/routes_import_jobs.py` | Ingestion batch, reprise, idempotence item |
| admin/ops/audit | audit, settings ops, reconcile/scrub reports | `api/routes_admin.py`, `api/audit.py`, workers ops | Opérations, audit, contrôles admin |

Toute nouvelle table doit déclarer son propriétaire avant merge. Une table “partagée” est un smell: préférer un propriétaire et des contrats.

## Critères mesurables de revue architecturale

Ces critères ne sont pas des murs absolus; ils déclenchent une discussion explicite dans la PR.

| Critère | Seuil / signal | Action attendue |
|---|---|---|
| Cycles d’import | Nouveau cycle entre modules/domaines | Refuser ou casser par port/interface |
| Dépendance interdite | Domaine importe FastAPI/SQL/S3/boto3 direct hors adaptateur prévu | Déplacer derrière port/adaptateur |
| Taille module | Fichier > ~800 lignes ou responsabilité multiple évidente | Plan d’extraction incrémental |
| Complexité changement | > 1 domaine propriétaire modifié par la même PR | Justifier orchestration; découper si possible |
| Contrat public | Changement OpenAPI/schéma/event/job | Mettre à jour contrat, tests, versioning/dépréciation |
| Consommateurs contrat | > 3 consommateurs internes/externes connus | Exiger compatibilité, fenêtre de dépréciation |
| Duplication règle métier | Même invariant implémenté à >= 2 endroits | Centraliser dans domaine/service |
| Coût opérationnel | Nouveau worker, cron, table, dépendance infra, secret, quota | Documenter runbook, observabilité, rollback |
| Risque données | Migration destructive, backfill large, changement statut | Plan rollout/rollback, idempotence, sauvegarde |

## Procédure d’exception temporaire

Une exception est autorisée seulement si elle est **explicite, bornée et retirée**.

Champs obligatoires:
- Contexte et raison (pourquoi pas la solution cible maintenant).
- Périmètre exact (fichiers, endpoints, tables, flux).
- Risque accepté.
- Garde-fous (tests, logs, feature flag, limitation de portée).
- Propriétaire.
- Date d’expiration.
- Issue de retrait / ADR de suivi.

Règles:
- Pas d’exception sans date d’expiration.
- Une exception expirée bloque la prochaine évolution structurante du même périmètre tant qu’elle n’est pas renouvelée explicitement ou retirée.
- Les exceptions se documentent dans la proposal/ADR/PR, pas dans la mémoire orale.

## Dépréciation et suppression d’un module obsolète

1. **Marquer**: ADR ou note de dépréciation, statut, date cible, remplacement.
2. **Mesurer l’usage**: logs, métriques, consommateurs, routes appelées, jobs actifs.
3. **Fournir migration**: guide, compatibilité, fenêtre de transition.
4. **Rendre observable**: warnings, audit, compteurs d’usage du chemin déprécié.
5. **Retirer par paliers**: désactiver par défaut / feature flag, puis supprimer code, puis supprimer schéma/données après sauvegarde et fenêtre de rétention.
6. **Clore**: retirer docs mortes, mettre à jour OpenAPI, ADR en `Remplacé` ou note de suppression.

## Définition de “fait” pour un changement structurant

- [ ] Domaine propriétaire identifié.
- [ ] Contrat/API/migration documenté.
- [ ] Idempotence/états/reprise analysés si flux multi-systèmes.
- [ ] Sécurité/autorisations évaluées.
- [ ] Observabilité ajoutée ou justifiée.
- [ ] Tests ajoutés (contrat, non-régression, concurrence/reprise si pertinent).
- [ ] Rollback/migration documenté.
- [ ] OpenAPI/docs/ADR mis à jour.
