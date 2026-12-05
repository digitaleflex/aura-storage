# Cohérence distribuée, transactions et idempotence

> Issue: [#333](https://github.com/digitaleflex/aura-storage/issues/333)  
> Statut: proposition documentée (P1) — base de travail pour l’implémentation incrémentale  
> Périmètre: backend AURA (`api/`), catalogue SQLite/PostgreSQL, SeaweedFS/S3, workers en process

## Objectif

Formaliser les garanties réelles des flux qui traversent plusieurs systèmes (DB catalogue, S3, workers, horloge, clients HTTP). AURA ne dispose pas de transaction distribuée entre PostgreSQL/SQLite et S3: les garanties doivent donc être explicites, testables, et ne jamais promettre *exactly-once* sans mécanisme démontré.

## Sources de vérité

| Système | Rôle | Source de vérité pour | Ce qu’il ne garantit pas |
|---|---|---|---|
| Catalogue DB (`objects`, `transfer_records`, `import_jobs`, `media_jobs`, `object_revisions`, shares/grants) | État métier, ownership, transitions, audit/journal | Statut objet, métadonnées, intent, journal terminal, jobs | Que les bytes S3 existent / sont supprimés au même instant |
| SeaweedFS/S3 | Bytes objet, multipart, thumbnails/HLS dérivés | Présence/taille/ETag/objets stockés | Atomicité avec le commit DB |
| Workers in-process (`verifier`, `scrubber`, `reconciler`, `import_worker`, `media_worker`) | Réconciliation, vérification, nettoyage, traitement asynchrone | Reprise best-effort après crash | Exécution unique; au plus une exécution sans lease/CAS |
| Client HTTP / navigateur | Déclenchement des intents, PUT S3, commit/abort | Intention utilisateur | Rejeu unique, ordre réseau, complétion |

Code de référence: `api/store.py` (façade), `api/db.py`/`api/db_pg.py` (repos), `api/routes_objects_transfers.py`, `api/transfer.py`, `api/lifecycle.py`, `api/reconciler.py`, `api/verifier.py`, `api/scrubber.py`, `api/import_worker.py`, `api/media_worker.py`, `api/storage_reconcile.py`, `api/config.py`.

## Carte des flux multi-systèmes

| Flux | Systèmes | Écriture DB | Effet S3 | Garantie actuelle | Mécanisme de reprise |
|---|---|---|---|---|---|
| Création intent upload simple | DB + S3 presign | `objects.status=pending`, `expected_size_bytes`, `intent_expires_at`, `idempotency_key?`, `transfer_session_id?` | URL PUT présignée (pas d’écriture S3 par l’API) | Intent durable avant exposition URL; pas d’atomicité avec upload client | `reconcile_pending` expire après `intent_ttl + intent_grace_s [+ extra]` |
| Création intent multipart | DB + S3 | Intent pending + `multipart_upload_id`, `multipart_part_bytes` | `CreateMultipartUpload` | Session multipart liée à l’intent; échec S3 => intent `failed` | `reconcile_pending` abort multipart + delete object + marque expired; `abort` explicite |
| Replay intent (`Idempotency-Key`) | DB + S3 presign | Lecture intent pending existant; éventuel `set_transfer_session` | Nouveau presigned PUT/part URLs | Même intent logique pour même acteur+clé+espace en pending; replay proche deadline peut retirer ancien intent et en créer un nouveau | G6 refresh margin; audit `replay` |
| Commit upload simple | DB + S3 + worker possible | CAS `mark_available` pending/verifying -> available; journal `transfer_records` best-effort | HEAD + GET stream hash; delete sur mismatch/unencrypted/AV infected | Aucun objet `available` sans SHA-256 vérifié (sync) ou sans passage `verifying` (async) | Commit idempotent si déjà available; CAS conflit 409; async verifier lease/retry |
| Commit multipart | DB + S3 | Clear multipart session après `CompleteMultipartUpload` réussi/gone; puis commit normal | `ListParts`, `CompleteMultipartUpload`, HEAD, hash | Liste de parts lue depuis S3, jamais depuis client; completion puis hash complet | Retry commit: si NoSuchUpload, re-vérifie l’objet; parts manquantes => 409 |
| Remplacement (archive-on-replace) | DB + S3 | Création intent replacement, archive revision, CAS swap target, suppression intent row | CopyObject old head -> revision key, PUT new bytes sur intent key | Pas d’overwrite in-place; swap CAS sur version/statut/clé | Idempotent si target reflète déjà intent; cleanup intent best-effort; échec CAS => 409 |
| Abort intent | DB + S3 | `set_status(..., aborted)` après abort multipart/delete best-effort; journal terminal via `set_status` | AbortMultipart + DeleteObject best-effort | Transition catalogue idempotente; cleanup bytes best-effort | `reconcile_terminal` retente le cleanup des rows `aborted` après `retention_s` puis supprime la row; delete S3 échoué à l’abort laisse les bytes jusqu’au sweep terminal |
| Purge objet | DB + S3 | Marque `purging` (CAS), supprime shares, delete rows/revisions | Delete object, thumbnail, HLS, revisions | Pas de perte de référence catalogue sur échec S3: row conservée/revertie | `resume_purges` finit les rows `purging` anciennes; échec storage => 502/compteur |
| Réconciliation pending | DB + S3 | CAS pending -> purging -> expired/pending | Abort multipart, delete bytes/thumbnail/HLS | Ne supprime bytes qu’après réservation `purging`; échec storage remet `pending` | Sweep périodique borné; extra grace automatique |
| Réconciliation terminal/reverse | DB + S3 | Delete row terminale seulement après delete S3 réussi | Delete bytes/thumbnail/HLS, abort multipart résiduel | Jamais “nettoyé” si storage échoue | Sweep périodique; `storage_reconcile` scan read-only + suppression explicite admin |
| Vérification async | DB + S3 + AV optionnel | Lease `verify_lease_until`; mark available/failed/retry | GET stream hash; HEAD ETag avant/après | Hash complet avant available; ETag change => failed | Lease expirée reprise; heartbeat; backoff exponentiel; max attempts => failed |
| Scrub intégrité | DB + S3 | `record_scrub`, `set_status(..., suspect, allowed_from=available)` | GET stream hash | Read-only sur bytes; ne supprime jamais; finding confirmé rend suspect | Lease; outage storage => release/retry; busy window |
| Jobs import | DB | `claim_import_job` CAS lease, `running/done/failed/cancelled` | Aucun (stub actuel) | At-least-once par claim/reclaim; pas d’exécution concurrente active sous lease | Lease expiry reclaim; idempotence métier à implémenter dans `process_import_job` |
| Jobs média/HLS | DB + S3 + ffmpeg | `claim_media_job`, `finish_media_job`, `set_object_hls` | GET source, PUT segments/playlist | Un job à la fois; idempotence par état objet/job | Lease/job status; échec => failed, re-enqueue possible côté appelant |

## Frontières de transaction DB

### Règle générale

- Une transaction DB locale ne couvre **que** le catalogue. Toute opération S3 avant/après doit être traitée comme un effet externe compensable ou réconciliable.
- Les transitions critiques utilisent des garde-fous DB: `WHERE status IN (...)`, `expected_version`, `COALESCE(version,0)`, leases et unicités/index.
- SQLite utilise `conn.execute` + `commit` par méthode; PostgreSQL utilise `Repository._run/_one/_all` (autocommit/transaction par statement selon implémentation psycopg du repo). Les invariants ne doivent pas dépendre d’un comportement transactionnel multi-statements non explicite.

### Frontières actuelles

| Opération | Frontière DB | Effet externe | Ordre sûr |
|---|---|---|---|
| `create_pending_object` | Insert objet pending | Aucun avant presign; S3 create multipart après insert pour multipart | DB d’abord, puis S3; si S3 échoue, intent marqué `failed` |
| `mark_available` | UPDATE CAS pending/verifying->available | Hash/HEAD/AV déjà faits | S3 vérifié avant DB commit; journal transfer best-effort après |
| `set_status` terminal | UPDATE CAS + terminal_since | Souvent après delete/abort S3 | Pour purge/reconcile: réserver `purging` avant delete S3, puis terminal/final delete |
| `record_transfer_record` | INSERT journal `ON CONFLICT DO NOTHING` / lecture existant | Aucun | Best-effort: ne doit pas annuler la transition métier |
| `claim_import_job` / `claim_media_job` | CAS lease/status/attempts | Traitement externe | Claim DB avant travail; renouveler lease pendant travail long |
| Remplacement | DELETE intent row + UPDATE target CAS (SQLite: séquence dans même connexion; PG: statements séparés) | CopyObject S3 avant swap | **Point d’attention**: la séquence replacement est multi-étapes; elle est idempotente/rejouable mais pas atomique DB+S3. |

### Règle de conception

Ne pas ajouter de logique qui suppose “S3 a réussi donc DB a réussi” ou l’inverse. Tout flux multi-systèmes doit documenter: point de commit DB, effet S3, état observable en cas de crash entre les deux, et mécanisme de convergence.

## Politique d’idempotence

### Clés et portée

| Surface | Clé d’idempotence | Portée | Durée / rétention | Comportement |
|---|---|---|---|---|
| `POST /api/v1/objects/upload-intents` | Header `Idempotency-Key` (opaque, max `AURA_IDEMPOTENCY_KEY_MAX`, défaut 200) | `actor_id + idempotency_key + space_id` | Tant que l’objet intent/journal existe; replay pending soumis à `intent_expires_at + intent_grace_s + replay_refresh_margin` | Pending: renvoie même intent avec URL fraîche; si proche deadline, retire ancien intent et crée un nouveau. Objet déjà verifying/available: renvoie état actuel sans re-upload |
| `POST /api/v1/objects/{oid}/commit` | Cache réponse en mémoire `_RESP_CACHE` par `commit:principal:oid:idem` | Process local, clé optionnelle | TTL court en mémoire (`_RESP_CACHE_TTL`, max entries) | Évite retraitement immédiat; idempotence métier principale = état objet/CAS |
| `POST /api/v1/objects/{oid}/abort` | Implicite par état | Objet ciblé dans scope | Jusqu’à purge catalogue | `aborted/expired` => réponse idempotente; `available/deleted` => 409 |
| Journal transferts | `transfer_records.object_id` unique partiel/indexé | Objet | `AURA_TRANSFER_HISTORY_RETENTION_DAYS` (défaut 90) | `record_transfer_record` insère une seule fois; replay terminal retourne row existante |
| Jobs import | Lease + état | `import_jobs.id` | Jusqu’à rétention/purge métier (non formalisée ici) | Claim CAS; crash => lease expire, reclaim. Le traitement doit être idempotent par item |
| Jobs média | `media_jobs` unique actif par `(object_id, kind)` en queue/processing | Objet+kind | Jusqu’à fin/purge job | Évite doublon actif; worker ne garantit pas exactly-once |

### Règles

1. Les clés d’idempotence sont opaques, bornées, sans caractères de contrôle; ne jamais les logger.
2. Une clé d’idempotence ne doit pas être réutilisée pour une charge utile sémantiquement différente par le même acteur.
3. Toute route mutable critique doit définir: portée de clé, fenêtre, réponse de replay, et effet sur ressources externes.
4. Les workers doivent être *at-least-once* avec effets idempotents ou protégés par CAS/lease.

## Transitions d’état autorisées

### Objets (`objects.status`)

États observés: `pending`, `verifying`, `available`, `failed`, `aborted`, `expired`, `deleted`, `purging`, `suspect`.

| Depuis | Vers | Déclencheur | Garde-fou |
|---|---|---|---|
| `pending` | `verifying` | Commit async / defer slow commit | `mark_verifying` |
| `pending`/`verifying` | `available` | Commit sync/verifier/reverify | `mark_available` / `mark_reverified` CAS |
| `pending` | `failed` | Validation commit, SSE, AV, size mismatch, storage unavailable, multipart create fail | `set_status` direct ou via helpers |
| `pending` | `aborted` | Abort explicite | `set_status(..., aborted)` |
| `pending` | `purging` | Réconciliation pending / purge path | CAS `expected_version`, `allowed_from=('pending',)` |
| `purging` | `pending` | Échec delete S3 pendant reconcile pending | CAS `allowed_from=(PURGING,)` |
| `purging` | `expired` | Reconcile pending après delete S3 réussi | CAS `allowed_from=(PURGING,)` |
| `available` | `suspect` | Scrub mismatch/missing | `set_status(..., SUSPECT, allowed_from=('available',))` |
| `available`/`suspect`/`failed` | `available` | Révérification opérateur | `mark_reverified` |
| `available`/`deleted` | `purging` | Purge API | `set_status(oid, PURGING)` puis delete |
| `purging` | `<previous>` | Purge bloqué/échec avant suppression row | restore best-effort |
| `purging` | row deleted | Purge terminé / resume_purges | delete row après S3 cleanup |

Invariants:
- `available` implique checksum SHA-256 vérifié côté catalogue (ou reverify). Aucun chemin normal ne doit publier sans vérification.
- `purging` est non téléchargeable et non committable.
- `deleted` est terminal logique côté produit (soft delete/trash selon flux), mais peut encore avoir des bytes jusqu’au cleanup terminal.
- `suspect` bloque le téléchargement jusqu’à décision opérateur.

### Jobs import (`import_jobs.status`)

`queued -> running -> done|failed|cancelled`. Reclaim: `running` avec lease expirée peut être repris par `claim_import_job`. `cancelled` est idempotent.

### Jobs média (`media_jobs.status`)

`queued -> processing -> done|failed` (selon `finish_media_job`). Claim par `claim_media_job`.

## Matrice échecs et compensations

| Flux | Échec | État observable | Compensation / convergence | Risque résiduel |
|---|---|---|---|---|
| Intent multipart | `CreateMultipartUpload` échoue | intent `failed` | Aucun byte multipart créé; client peut retenter | Bruit catalogue d’intents failed |
| Commit | HEAD/Get S3 échoue | 422/502 selon point | Objet reste pending/verifying; retry commit | Latence client; dépend disponibilité S3 |
| Commit | Taille/ETag/SSE/AV invalide | intent `failed`, delete S3 best-effort | Re-upload nécessaire | Delete best-effort peut échouer => orphan bytes |
| Commit | Deadline sync dépassée | 202 `verifying` (simple) | Worker async termine | Remplacement large refusé en sync; pas de defer |
| Commit replacement | Crash après copy/archive avant swap | archive revision + intent encore présent | Idempotence finale sur replay commit; cleanup best-effort | Fenêtre de doublon bytes/revision à auditer |
| Abort | Delete S3 échoue après `aborted` | Row aborted, bytes potentiellement encore présents, journal terminal écrit | `reconcile_terminal` inclut `aborted` et retente delete+drop après rétention; `storage_reconcile` peut le signaler en read-only | Fenêtre de rétention avant cleanup; vérifier que `retention_s`/politique est acceptable pour gros volumes |
| Purge | Delete S3 échoue | Row reste `purging` ou restaurée selon phase | `resume_purges` / retry | Blocage purge si keep-forever revision |
| Reconcile pending | Delete S3 échoue | Row remise `pending`, `storage_failures++` | Prochain sweep | Intent reste plus longtemps |
| Verifier | Storage indispo | Lease repoussée, retry backoff | Retry jusqu’à `verify_max_attempts` puis failed | Délai avant disponibilité |
| Scrub | Mismatch/missing | `suspect` + audit | Révérification/restauration opérateur | Objet indisponible jusqu’à traitement |
| Import worker | Exception traitement | job `failed`, audit | Retry manuel/reclaim selon design futur | Stub actuel masque vraie idempotence item |

## Courses et fenêtres de cohérence

| Course | Comportement attendu | Protection actuelle | Test/revue requis |
|---|---|---|---|
| Commit vs reconcile pending | Commit gagne ou reconcile n’agit pas sur row non pending | CAS `set_status` vers `purging` avec `allowed_from=('pending',)` et version; commit vérifie statut | Test concurrence commit/sweep |
| Double commit | Un seul commit effectif, l’autre reçoit 200 idempotent ou 409 conflit | `mark_available` CAS + relecture | Test idempotence/replay |
| Abort vs commit tardif | Après grace, commit refuse; avant grace, selon statut | `intent_expires_at + intent_grace_s`, statut pending | Test frontière grace |
| Replay Idempotency-Key proche expiration | Ne pas délivrer URL inutilisable | G6 refresh margin | Test unitaire/route |
| Purge vs download/share | Objet purging/deleted non accessible | checks statut + CAS purging | Test accès après purge |
| Scrub vs delete/purge | Scrub ne doit pas ressusciter/supprimer | CAS suspect `allowed_from=('available',)`; scrub release on outage | Test transition suspect |
| Worker reclaim après crash | Un seul worker actif sous lease; reprise après expiration | `claim_*` CAS + lease_until | Test crash/reclaim |
| Replacement swap concurrent | Une seule version gagne | CAS version/status/object_key sur target; relecture fraîche | Test concurrence replace |

## Garanties de livraison des jobs/événements

- **Pas de broker d’événements durable** actuellement. Les workers sont des threads daemon en process, démarrés depuis `api/main.py`.
- **Livraison au moins une fois** pour le travail réclamé via lease quand un crash survient après claim mais avant terminalisation; le travail peut donc être rejoué.
- **Pas d’exactly-once**: aucun outbox transactionnel, aucun dedupe global de side-effects externes, aucun ack broker.
- **Audit/logs**: best-effort, utiles pour observabilité mais pas une garantie transactionnelle.
- **Conséquence**: tout handler de job doit être idempotent ou rendre ses effets sûrs au rejeu.

## Évaluation outbox transactionnel

### Décision actuelle

**Ne pas introduire d’outbox transactionnel générique maintenant.** L’ajouter partout augmenterait la complexité sans besoin démontré par un broker/consommateur externe.

### Quand c’est justifié

Introduire un outbox seulement pour un flux qui remplit au moins un critère:
- publication d’événements vers un système externe (webhook, bus, CDC consommateur indépendant);
- besoin de garantie “état DB commité => événement publié au moins une fois”;
- side-effect externe non idempotent ne pouvant pas être réconcilié.

### Design minimal si requis

- Table `outbox_events` dans la même transaction DB que l’écriture métier.
- Colonnes: `id`, `aggregate_type/id`, `event_type`, `payload_json`, `created_at`, `available_at`, `attempts`, `locked_until`, `published_at`, `last_error`.
- Publisher poller avec lease; consommateurs idempotents; rétention/archivage.
- Ne pas utiliser l’outbox pour masquer une incohérence S3/DB déjà réconciliable.

## Plan de migration incrémental

1. **P1 — Documenter et tester les invariants existants** (ce document + tests ciblés). Priorité: commit/abort/reconcile/replace/reverify.
2. **P1 — Durcir le cleanup abort**: `reconcile_terminal` couvre déjà `aborted`, mais la fenêtre dépend de `retention_s` (7j par défaut). Évaluer si les aborts doivent avoir une rétention plus courte ou un sweep dédié, exposer métriques `aborted_bytes_pending_cleanup`, et ajouter test crash après échec delete S3 à l’abort.
3. **P1 — Durcir replacement**: encapsuler la séquence critique dans une stratégie explicitement idempotente et instrumentée; documenter le point de non-retour.
4. **P2 — Uniformiser les contrats de job**: interface commune `claim/heartbeat/complete/fail/requeue`, idempotency key métier, métriques.
5. **P2 — Observabilité**: compteurs par transition, âge des pending/verifying/purging, taux de retries, dead letters logiques.
6. **P3 — Outbox ciblé** uniquement si un événement externe durable est ajouté.

## Tests de concurrence et reprise à définir

| ID | Scénario | Type | Attendu |
|---|---|---|---|
| C-01 | Deux commits concurrents même intent | intégration/concurrence | un 200 available, l’autre 200 idempotent ou 409 sans double publication |
| C-02 | Commit vs reconcile_pending sur même intent | intégration | jamais de suppression bytes d’un commit réussi; reconcile voit CAS échouer |
| C-03 | Abort puis commit après grace | intégration | 410/409 selon état, pas de available |
| C-04 | Replay Idempotency-Key pendant pending puis après available | API | même intent/payload stable, pas de second objet |
| C-05 | Crash entre mark_available DB et journal transfer | faute injectée | objet available, journal absent acceptable puis backfill/retry best-effort |
| C-06 | Crash après delete S3 pendant purge avant delete row | faute injectée | row `purging` récupérée par `resume_purges` |
| C-07 | Verifier lease expirée / double worker | concurrence | un seul hash actif, reprise après lease |
| C-08 | Scrub mismatch puis tentative download | intégration | objet devient `suspect`, download refusé |
| C-09 | Replacement crash après archive copy avant swap | faute injectée | replay commit aboutit à état cohérent, pas de perte du head |
| C-10 | Abort avec delete S3 en échec | faute injectée | bytes orphelins détectés; test doit documenter comportement actuel ou valider correctif |

## Mapping couverture actuelle

> Inventaire mis à jour avec tests réels ajoutés dans `tests/test_consistency_c01_c10.py` pour les gaps faisables (C-03, C-04, C-05, C-07, C-09, C-10). C-01/C-02/C-06/C-08 restent en `skip` car déjà couverts ailleurs. L'exécution est reportée dans le compte-rendu de l'agent, pas inventée dans ce document.

| ID | Couverture existante | Statut | Gap / note |
|---|---|---|---|
| C-01 | `tests/test_transfer_engine.py::test_concurrent_commits_converge_to_one_available_object` | couvert | 8 commits concurrents, tous 200, même checksum/status `available`. Pas de couverture PostgreSQL live hors suite de parité. |
| C-02 | `tests/test_reconciler.py::test_sweep_cas_never_deletes_bytes_of_a_concurrently_committed_object` | couvert | Simule la course commit/sweep via CAS; vérifie qu’aucun delete S3 n’est émis et que l’objet reste `available`. |
| C-03 | `tests/test_transfer_engine.py::test_expired_intent_is_refused_and_terminal`, `tests/test_transfer_engine.py::test_abort_pending_intent_deletes_bytes_and_is_idempotent`, `tests/test_consistency_c01_c10.py::test_c03_abort_then_commit_after_grace` | couvert | Scénario combiné (abort puis commit après grace) vérifié: refuse 409, statut reste `aborted`, jamais `available`. |
| C-04 | `tests/test_transfer_engine.py::test_same_idempotency_key_replays_the_same_intent`, `tests/test_async_verify.py::test_a_reload_after_upload_does_not_send_the_bytes_again`, `tests/test_consistency_c01_c10.py::test_c04_idempotency_key_replay_pending_then_available` | couvert | Replay pending couvert; test ajouté prouvant replay après passage `available` (même id, `idempotent_replay`, `upload_url` nul) sans second objet. |
| C-05 | `tests/test_consistency_c01_c10.py::test_c05_crash_between_mark_available_and_transfer_journal` (faute injectée `record_transfer_record`) | couvert (best-effort) | Simulation d'exception après `mark_available` commité: objet reste `available`, journal de transfert absent toléré (comportement documenté). |
| C-06 | `tests/test_two_phase_purge.py::test_a_crash_between_bytes_and_row_is_finished_by_the_sweep`, `tests/test_two_phase_purge.py::test_the_sweep_keeps_the_row_while_storage_is_down` | couvert | Crash simulé entre delete bytes et delete row; `resume_purges` finalise; row reste `purging` tant que storage down. |
| C-07 | `tests/test_async_verify.py::test_a_crashed_worker_lease_expires_and_the_object_is_taken_again`, `tests/test_async_verify.py::test_the_lease_is_renewed_while_hashing`, `tests/test_consistency_c01_c10.py::test_c07_verifier_lease_prevents_double_claim` | couvert (claim/lease) | Exclusion mutuelle de claim sous lease vérifiée (second claim retourne None), puis reprise après expiration et finalisation `available`. |
| C-08 | `tests/test_scrubber.py::test_silently_corrupted_bytes_are_reported_and_hidden`, `tests/test_scrubber.py::test_a_lost_object_is_reported_missing`, `tests/test_m06_isolation_matrix.py::test_m06_reverify_recovers_suspect_object`, `tests/test_m06_isolation_matrix.py::test_m06_reverify_keeps_suspect_on_mismatch` | couvert | Mismatch/missing -> `suspect`, download refusé 409; reverify admin couvert. |
| C-09 | `tests/test_replace_intent.py::test_replace_intent_commit_archives_head_and_swaps_target`, `tests/test_replace_intent.py::test_replace_intent_commit_idempotent_replay_same_key`, `tests/test_consistency_c01_c10.py::test_c09_replacement_crash_after_archive_copy_before_swap` | couvert | Faute injectée via hook test-only `replacement_after_archive_before_swap_hook` (`api/usecases/object_commit.py`) après archive copy/revision avant swap CAS: head préservé, intent présent, archive existante; replay commit converge sans perte du head. |
| C-10 | `tests/test_transfer_engine.py::test_abort_tolerates_storage_failure`, `tests/test_transfer_history.py::test_abort_creates_aborted_record`, `tests/test_consistency_c01_c10.py::test_c10_abort_with_s3_delete_failure_orphan_cleanup` | couvert | Après abort avec delete S3 en échec, backdate rétention puis `reconcile_terminal`: bytes supprimés et row catalogue retirée (comportement attendu documenté). |

## Critères d’acceptation #333 — couverture

| Critère | Couverture dans ce doc | Statut |
|---|---|---|
| Carte des flux multi-systèmes | Section “Carte des flux multi-systèmes” | couvert |
| Invariants de chaque flux critique | Sections flux, frontières, transitions, courses | couvert (niveau doc) |
| Politique d’idempotence et de retry | Section “Politique d’idempotence”, “Garanties de livraison”, matrice | couvert |
| Matrice des échecs et compensations | Section “Matrice échecs et compensations” | couvert |
| Tests de concurrence et reprise définis | Sections “Tests de concurrence et reprise à définir” et “Mapping couverture actuelle”, `tests/test_consistency_c01_c10.py` | défini + tests réels pour C-03/C-04/C-05/C-07/C-09/C-10, C-01/C-02/C-06/C-08 déjà couverts |
| Aucune promesse d’exactly-once sans mécanisme démontré | Sections garanties jobs/événements et outbox | couvert |
| Plan de migration incrémental | Section “Plan de migration incrémental” | couvert |
