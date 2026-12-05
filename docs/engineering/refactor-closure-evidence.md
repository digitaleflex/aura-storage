# Dossier de clôture — refactor architecture

> **Périmètre** : issues #333, #334, #339, #340, #341, #342, #343, #344, #345, #349, #350, #351.  
> **Généré** : 2026-12-02 dans `/home/aura-admin/aura-storage`.  
> **Worktree sale** : nombreuses modifications/suppressions/fichiers non suivis non liés à ce dossier ; ce document ne ferme aucune issue, ne modifie pas le runtime et n'invente aucune exécution.  
> **Sources** : `gh issue view <n> --json number,title,body,state` exécuté dans cette session pour les 12 issues ; inspection du worktree courant (`git status --short`, lecture de docs/scripts/tests/code) ; historique git local récent.

## Légende des statuts

| Statut | Signification | Preuve attendue |
|---|---|---|
| **Implémenté** | Artefact/code/doc observable dans le worktree ou l'historique git local. | Fichier, commit, PR ou diff identifié. |
| **Test existe** | Test automatisé présent dans le dépôt ; non exécuté dans cette session sauf mention contraire. | Chemin de test + commande de lancement. |
| **Exécuté cette session** | Commande lancée pendant cette session, avec résultat observé. | Commande + sortie/résultat consigné ici. |
| **CI à valider** | Nécessite un run CI, stack réelle, PostgreSQL, ou validation externe non prouvée ici. | Lien run CI/PR, artefact, log. |
| **Décision humaine** | Choix produit, juridique, architecture ou process qui ne peut pas être prouvé par un test. | Commentaire d'issue, ADR accepté, approbation PR/revue. |

## Exécutions réalisées dans cette session

| Commande | Résultat observé | Portée |
|---|---|---|
| `AURA_API_ADMIN_PASSWORD=ci-dummy-password AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 AURA_S3_ENDPOINT=https://127.0.0.1:9 AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 .venv/bin/python -m pytest tests/test_consistency_c01_c10.py tests/test_openapi_contract.py -q` | **14 passed, 4 skipped, 1 xfailed, 1 warning** (6.71s) | Contrat OpenAPI + mapping C-01..C-10 #333 |
| `gh issue view <n> --json number,title,body,state` pour 333,334,339,340,341,342,343,344,345,349,350,351 | Métadonnées/issues récupérées | Inventaire des critères |
| Lecture/inspection fichiers (`docs/`, `api/`, `scripts/`, `tests/`, `.github/workflows/quality.yml`) | Preuves statiques consignées | État d'implémentation observé |
| `AURA_API_ADMIN_PASSWORD=ci-dummy-password AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 AURA_S3_ENDPOINT=https://127.0.0.1:9 AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 .venv/bin/python -m pytest tests/test_normalizers_serializers_pure.py tests/test_issue340_schemas.py tests/test_object_commit_usecase.py tests/test_object_uploads_usecase.py tests/test_issue339_app_lifecycle.py tests/test_ffmpeg_bounds_345.py tests/test_hls_usecases.py tests/test_object_transfers_usecase.py tests/test_transfers_usecase.py -q` | **90 passed, 1 warning** (4.22s) | Renfort ciblé #339/#340/#341/#344/#345 (tests ajoutés/étendus, exécutés cette session) |

> Mise à jour 2026-12-02 (session ciblée #339/#340/#341/#344/#345): ajout/extension de tests ciblés et exécution du pack ciblé ci-dessus (90 passed). Aucune autre suite complète/CI n'a été exécutée. Toute commande listée ailleurs reste une validation proposée, pas une exécution constatée.

## Synthèse

| Issue | Titre | État GH | Implémentation observée | Preuve test/CI | Blocants restants |
|---:|---|---:|---|---|---|
| #333 | Frontières de transaction, idempotence, cohérence distribuée | OPEN | Doc/ADR/mapping C-01..C-10 présents | Sous-ensemble exécuté cette session | C-09 xfail, parité PG/CI à valider |
| #334 | Gouvernance du changement et nouveaux domaines | OPEN | Templates ADR/feature proposal/checklist/gouvernance présents | CI/process à valider | ADR-0007 **Proposé**, adoption humaine |
| #339 | Extraire middlewares/événements/lifecycle | OPEN | `http_middleware.py`, `app_lifecycle.py`, `app_factory.py` présents | Tests existent, CI à valider | Preuve runtime headers/request-id/audit/shutdown |
| #340 | Extraire schémas Pydantic/HTTP | OPEN | `api/schemas/*` package, `api/schemas.py` supprimé | OpenAPI contract exécuté cette session | Inventaire exhaustif/cycles/CI complète |
| #341 | Extraire normalisation/sérialisation par domaine | OPEN | `api/normalizers.py` + modules domaine | OpenAPI contract exécuté cette session | Équivalence fine/cas limites/revue |
| #342 | Extraire routes/cas d'usage auth | OPEN | `api/routes_auth.py` + modules auth existants | OpenAPI contract exécuté cette session | Tests auth/sécurité/CSRF/cookies/rate-limit CI |
| #343 | Extraire portail/catalogue public | OPEN | Routes public/library/profile/bookmarks/playlists | OpenAPI contract exécuté cette session | Tests portail/SEO/CSP/autorisation CI |
| #344 | Extraire routes/cas d'usage objets/transferts | OPEN | Routes objets/ops/mutations/transfers/shares + lifecycle/transfer | OpenAPI contract exécuté cette session ; C-03..C-05,C-07,C-10 PASS | Concurrence complète, C-09, CI/stack |
| #345 | Extraire routes/traitements médias/collections | OPEN | Routes covers/hls/collections/audio classifications, media worker | OpenAPI contract exécuté cette session | Tests média/FFmpeg borné/headers/cache CI |
| #349 | Séparer contrôleurs, cas d'utilisation et domaine | OPEN | Nombreux use-cases/tests use-case présents ; doc plan #349 | Tests existent, CI à valider | Séparation incomplète, `main.py` encore gros, critères “pas SQL/S3 direct handlers” à prouver |
| #350 | Renforcer typage, tests et garde-fous qualité | OPEN | Ratchet, baseline, architecture guard, workflow quality modifiés | CI à valider | Worktree sale, baseline indicative, couverture/mypy/PG CI à confirmer sur commit propre |
| #351 | Programme refactor — monolithe modulaire | OPEN | Doc programme, PRs liées, evidence doc | Décision humaine + CI | Issue méta : ne fermer qu'après clôture/acceptation des sous-issues et DoD global |

---

## Dossiers par issue

### #333 — [ARCH][P1] Formaliser les frontières de transaction, idempotence et cohérence distribuée

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend plateforme / domaine stockage-transferts (avec revue architecture).
- **Résumé preuve** : `docs/architecture/distributed-consistency.md`, `docs/adr/ADR-0006-transactions-idempotence.md` modifié, `tests/test_consistency_c01_c10.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Carte des flux multi-systèmes | Implémenté | `docs/architecture/distributed-consistency.md` — table “Carte des flux multi-systèmes” | `rg -n "Carte des flux multi-systèmes" docs/architecture/distributed-consistency.md` | Section présente, flux DB/S3/workers couverts | Lien doc + approbation revue architecture | Décision humaine: complétude métier |
| Invariants de chaque flux critique documentés | Implémenté | `docs/architecture/distributed-consistency.md` — frontières transaction, transitions, courses | `rg -n "Frontières de transaction DB|Transitions d’état autorisées|Courses" docs/architecture/distributed-consistency.md` | Invariants/transitions/risques explicites par flux critique | Lien doc + revue domaine | Décision humaine: validation invariants |
| Politique d'idempotence et de retry | Implémenté | `docs/architecture/distributed-consistency.md` — “Politique d’idempotence”, “Garanties de livraison des jobs/événements” | `rg -n "Politique d’idempotence|retry|at-least-once" docs/architecture/distributed-consistency.md` | Clés idempotence/durées/retry/at-least-once documentés | Lien doc | CI à valider: conformité code sur flux touchés |
| Matrice des échecs et compensations | Implémenté | `docs/architecture/distributed-consistency.md` — “Matrice échecs et compensations” | `rg -n "Matrice échecs et compensations" docs/architecture/distributed-consistency.md` | Chaque flux critique a mode d'échec + compensation | Lien doc | Décision humaine: revue |
| Tests de concurrence et reprise définis | Implémenté, Test existe, Exécuté cette session (partiel) | `tests/test_consistency_c01_c10.py`; mapping C-01..C-10 dans doc | `AURA_API_ADMIN_PASSWORD=ci-dummy-password AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 AURA_S3_ENDPOINT=https://127.0.0.1:9 AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 .venv/bin/python -m pytest tests/test_consistency_c01_c10.py -q` | C-01..C-10 mappés; cas couverts verts ou gap explicite | Log CI pytest + artefact JUnit | CI à valider: suite complète; C-09 xfail |
| Aucune promesse d'exactly-once sans mécanisme démontré | Implémenté | `docs/architecture/distributed-consistency.md` — exactly-once/outbox | `rg -n "exactly-once|outbox" docs/architecture/distributed-consistency.md` | Pas de promesse exactly-once non démontrée; outbox seulement si justifié | Lien doc + revue | Décision humaine: discipline revue |
| Plan de migration incrémental | Implémenté | `docs/architecture/distributed-consistency.md` — “Plan de migration incrémental” | `rg -n "Plan de migration incrémental|P1|P2|P3" docs/architecture/distributed-consistency.md` | Étapes incrémentales P1/P2/P3 identifiées | Lien doc | Décision humaine: priorisation/exécution |

**Mapping C-01..C-10 (état observé)** :

| ID | Statut | Preuve | Exécution cette session | Résultat attendu | Blocant |
|---|---|---|---|---|---|
| C-01 | Test existe | `tests/test_transfer_engine.py::test_concurrent_commits_converge_to_one_available_object` | Non exécuté | 1 objet available, pas de double commit | CI à valider |
| C-02 | Test existe | `tests/test_reconciler.py::test_sweep_cas_never_deletes_bytes_of_a_concurrently_committed_object` | Non exécuté | Sweep ne supprime pas bytes d'un commit concurrent | CI à valider |
| C-03 | Exécuté cette session | `tests/test_consistency_c01_c10.py::test_c03_abort_then_commit_after_grace` | PASS | Abort puis commit après grace: comportement documenté/idempotent | - |
| C-04 | Exécuté cette session | `tests/test_consistency_c01_c10.py::test_c04_idempotency_key_replay_pending_then_available` | PASS | Replay Idempotency-Key converge vers état stable | - |
| C-05 | Exécuté cette session | `tests/test_consistency_c01_c10.py::test_c05_crash_between_mark_available_and_transfer_journal` | PASS | Crash journal après mark_available toléré best-effort | - |
| C-06 | Test existe | `tests/test_two_phase_purge.py::test_a_crash_between_bytes_and_row_is_finished_by_the_sweep` | Non exécuté | Purge deux phases reprise par sweep | CI à valider |
| C-07 | Exécuté cette session | `tests/test_consistency_c01_c10.py::test_c07_verifier_lease_prevents_double_claim` | PASS | Lease empêche double claim verifier | - |
| C-08 | Test existe | `tests/test_scrubber.py::test_silently_corrupted_bytes_are_reported_and_hidden`, `tests/test_m06_isolation_matrix.py::test_m06_reverify_*` | Non exécuté | Mismatch scrub masque/empêche download selon politique | CI à valider |
| C-09 | Test existe, Exécuté cette session (xfail) | `tests/test_consistency_c01_c10.py::test_c09_replacement_crash_after_archive_copy_before_swap` | XFAIL (`strict=False`) | Crash injection stable archive copy/swap couvert | Décision humaine/technique: hook faute-injection stable |
| C-10 | Exécuté cette session | `tests/test_consistency_c01_c10.py::test_c10_abort_with_s3_delete_failure_orphan_cleanup` | PASS | Échec delete S3 sur abort laisse cleanup réconciliable | - |

---

### #334 — [ARCH][P2] Mettre en place une gouvernance du changement et des nouveaux domaines

- **État GitHub** : OPEN.
- **Owner suggéré** : Architecture / tech lead backend (validation équipe).
- **Résumé preuve** : `docs/adr/TEMPLATE.md`, `docs/adr/ADR-0007-change-governance.md`, `docs/architecture/change-governance.md`, `docs/architecture/feature-proposal-template.md`, `docs/architecture/architecture-review-checklist.md`, `.github/PULL_REQUEST_TEMPLATE.md`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Template ADR versionné | Implémenté | `docs/adr/TEMPLATE.md`; ADR-0007 au format | `test -f docs/adr/TEMPLATE.md` | Template présent et utilisable | Lien fichier | - |
| Template proposition nouvelle fonctionnalité | Implémenté | `docs/architecture/feature-proposal-template.md` | `test -f docs/architecture/feature-proposal-template.md` | Template présent | Lien fichier | - |
| Checklist revue architecturale intégrée au processus PR | Implémenté, CI à valider | `docs/architecture/architecture-review-checklist.md`; `.github/PULL_REQUEST_TEMPLATE.md` modifié | `git diff -- .github/PULL_REQUEST_TEMPLATE.md` | PR template pointe/contient la checklist structurante | Capture PR réelle utilisant la checklist | Décision humaine: adoption reviewers |
| Politique de propriété des domaines et données | Implémenté | `docs/architecture/change-governance.md` | `rg -n "Politique de propriété|Carte de propriété initiale" docs/architecture/change-governance.md` | Domaines/données ont propriétaire identifié | Lien doc + revue | Décision humaine: maintenir carte |
| Procédure d'exception temporaire documentée | Implémenté | `docs/architecture/change-governance.md` | `rg -n "Procédure d’exception temporaire|Date d’expiration" docs/architecture/change-governance.md` | Exception a propriétaire, motif, date d'expiration | Lien doc | Décision humaine: application |
| Règles de dépréciation et suppression d'un module obsolète | Implémenté | `docs/architecture/change-governance.md` | `rg -n "Dépréciation et suppression" docs/architecture/change-governance.md` | Processus dépréciation/suppression défini | Lien doc | - |
| Gouvernance proportionnée, sans comité lourd | Implémenté, Décision humaine | `docs/architecture/change-governance.md` | `rg -n "comité|proportionnée|Local / non structurant" docs/architecture/change-governance.md` | Petits changements non sur-processés | Lien doc + retour équipe | Décision humaine |

**Blocant explicite** : `docs/adr/ADR-0007-change-governance.md` est au statut **Proposé**. Passage à **Accepté** = décision humaine.

---

### #339 — [REFACTOR][P1] Extraire middlewares, événements et cycle de vie de l'application

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend plateforme / API composition.
- **Résumé preuve** : `api/http_middleware.py`, `api/app_lifecycle.py`, `api/app_factory.py`, `api/main.py` délègue lifespan; tests `tests/test_app_factory.py`, `tests/test_issue339_app_lifecycle.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Middlewares testés indépendamment | Implémenté, Test existe, Exécuté cette session (ciblé) | `api/http_middleware.py`; `tests/test_issue339_app_lifecycle.py` | `pytest -q tests/test_issue339_app_lifecycle.py tests -k middleware` | Middlewares testables sans app complète | Log CI | CI à valider: couverture comportementale exacte |
| Lifespan démarre/arrête les ressources proprement | Implémenté, Test existe, Exécuté cette session (ciblé) | `api/app_lifecycle.py` (`lifespan`, start guard, stop events, `_stop_workers`), `api/main.py` | `pytest -q tests/test_issue339_app_lifecycle.py tests/test_app_factory.py -k lifespan` | Startup/shutdown propres, pas de fuite worker | Log CI + revue code | CI à valider |
| En-têtes, request ID et audit inchangés | Implémenté, CI à valider | `api/http_middleware.py` pose headers/security/request-id/audit context | `pytest -q tests/test_api_contract_hardening.py tests -k "request_id or audit or headers"` | Headers/request-id/audit identiques | Log CI | CI à valider: non exécuté cette session |
| Aucun thread démarré à l'import | Implémenté, Test existe, Exécuté cette session (ciblé) | Lifespan centralisé; `tests/test_issue339_app_lifecycle.py::test_extracted_modules_do_not_start_threads_on_import` | `rg -n "Thread\(|start_background" api/main.py api/app_factory.py api/http_middleware.py api/app_lifecycle.py` | Aucun worker/thread au simple import | Log CI + revue | CI à valider / revue humaine |
| Tests d'init multiple, startup et shutdown | Test existe, Exécuté cette session (ciblé) | `_reset_for_tests()` dans `app_lifecycle.py`; `tests/test_app_factory.py`, `tests/test_issue339_app_lifecycle.py` | `pytest -q tests/test_app_factory.py tests/test_issue339_app_lifecycle.py` | Init multiple idempotent/sûr; shutdown propre | Log CI | CI à valider |
| Pas de régression auth/rate limit | CI à valider | Middleware + auth routes extraites | `pytest -q tests -k "auth or rate_limit or csrf or session"` | Comportements auth/rate-limit inchangés | Log CI | CI à valider |

---

### #340 — [REFACTOR][P1] Extraire les schémas Pydantic et modèles HTTP

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend API / contrats.
- **Résumé preuve** : `api/schemas/` package; `api/schemas.py` supprimé; `tests/test_issue340_schemas.py`; `tests/test_openapi_contract.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Inventaire complet | Implémenté (structure), Décision humaine | `api/schemas/_common.py,admin.py,audio.py,auth.py,collections.py,folders.py,hls.py,imports.py,maintenance.py,objects.py,portal.py,shares.py,transfers.py` | `find api/schemas -maxdepth 2 -type f | sort` | Tous modèles HTTP inventoriés/migrés | Liste inventaire/PR | Décision humaine: complétude |
| Tests de validation ajoutés | Test existe, Exécuté cette session (ciblé) | `tests/test_issue340_schemas.py` étendu (frontières, `extra="forbid"` représentatifs, champs canoniques sans alias drift) | `pytest -q tests/test_issue340_schemas.py` | Validations Pydantic couvertes | Log CI | CI à valider sur suite complète |
| OpenAPI préservé | Exécuté cette session | `tests/test_openapi_contract.py` — 5 PASS dans la commande de session | `pytest -q tests/test_openapi_contract.py` | Contrat OpenAPI inchangé | Log CI + diff openapi si généré | CI à valider sur suite complète |
| Payloads et erreurs compatibles | CI à valider | Contrat OpenAPI partiel; tests domaine existants | `pytest -q tests -k "contract or api"` | Réponses/erreurs compatibles | Log CI | CI à valider |
| Imports sans cycles | Implémenté, CI à valider | `scripts/check_architecture_imports.py`, `tests/test_architecture_guard.py` | `python3 scripts/check_architecture_imports.py && pytest -q tests/test_architecture_guard.py` | Aucun cycle/import interdit top-level | Log CI | CI à valider |

---

### #341 — [REFACTOR][P1] Extraire les fonctions de normalisation et sérialisation par domaine

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend domaine/API.
- **Résumé preuve** : `api/normalizers.py`, modules domaine/routes/schemas; OpenAPI contract exécuté.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Chaque fonction a un propriétaire clair | Implémenté (partiel), Décision humaine | `api/normalizers.py` existe; extraction domaines visible | `rg -n "^def " api/normalizers.py` | Fonctions classées par domaine propriétaire | Revue code | Décision humaine: propriété claire |
| Pas de module utils fourre-tout | Décision humaine | `api/normalizers.py` présent (petit) mais sémantique à juger | Revue `api/normalizers.py` et imports | Pas de fourre-tout transversal | Commentaire revue | Décision humaine |
| Fonctions pures testées | Test existe, Exécuté cette session (ciblé) | `tests/test_normalizers_serializers_pure.py` étendu (cas limites normalizers/serializers: bornes slug/tags, projections défauts, etc.) | `pytest -q tests/test_normalizers_serializers_pure.py` | Cas limites normalisation/sérialisation couverts au niveau pur | Log CI | CI à valider sur suite complète |
| Sorties API identiques | Exécuté cette session (contrat), CI à valider | `tests/test_openapi_contract.py` PASS | `pytest -q tests/test_openapi_contract.py` | Pas de dérive sorties API | Log CI | CI à valider: contrat != tous payloads |
| Aucun cycle d'import | CI à valider | Guard architecture | `python3 scripts/check_architecture_imports.py` | Aucun cycle | Log CI | CI à valider |

---

### #342 — [REFACTOR][P1] Extraire les routes et cas d'utilisation d'authentification

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend auth/sécurité.
- **Résumé preuve** : `api/routes_auth.py`, `api/auth.py`, `api/authz.py`, `api/google_oauth.py`, `api/magic_link.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Routeurs dédiés | Implémenté | `api/routes_auth.py`; inclus par `api/main.py` | `rg -n "routes_auth|include_router\(auth_router\)" api/main.py api/routes_auth.py` | Routes auth isolées dans routeur dédié | Diff/PR | - |
| Contrat HTTP/OpenAPI identique | Exécuté cette session (contrat global), CI à valider | `tests/test_openapi_contract.py` PASS | `pytest -q tests/test_openapi_contract.py` | OpenAPI stable | Log CI | CI à valider |
| Scopes, CSRF, cookies, expiration et rate limiting préservés | CI à valider | Code auth/authz/middleware/routes_auth présents | `pytest -q tests -k "auth or authz or csrf or cookie or session or rate_limit"` | Sécurité/session inchangées | Log CI + revue sécurité | CI à valider; revue humaine sensible |
| Tests auth et sécurité verts | Test existe, CI à valider | Tests auth/sécurité dans `tests/` (à lancer) | `pytest -q tests -k "auth or security"` | Suites auth/sécurité vertes | Log CI | CI à valider |
| Aucun changement de stockage sans nécessité | Décision humaine, CI à valider | Pas d'audit diff profond dans cette session | Revue PR + tests intégration | Pas de migration/stockage involontaire | Approbation revue | Décision humaine |

---

### #343 — [REFACTOR][P1] Extraire le portail et le catalogue public

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend public/catalogue + frontend/public UI.
- **Résumé preuve** : `api/routes_public_library.py`, `api/routes_public_profile.py`, `api/routes_bookmarks_playlists.py`, `api/public_ui.py`, `api/public_book.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Routes et réponses inchangées | Exécuté cette session (contrat global), CI à valider | Contrat OpenAPI PASS; routes publiques présentes | `pytest -q tests/test_openapi_contract.py` | Contrats routes stables | Log CI | CI à valider |
| Tests catalogue, playlists, progression, favoris et pages | Test existe, CI à valider | `tests/test_public_portal.py`, `tests/test_public_portal_a11y.py`, `tests/test_public_profile_usecase.py`, `tests/test_public_library_usecase.py`, etc. | `pytest -q tests -k "public or portal or playlist or bookmark or progress or favorite"` | Cas fonctionnels publics verts | Log CI | CI à valider |
| Autorisation et séparation des comptes préservées | CI à valider | Routes/use-cases authz présents | `pytest -q tests -k "public and auth or isolation"` | Pas de fuite cross-compte | Log CI + revue | CI à valider |
| HTML/headers/CSP contrôlés | CI à valider | `api/public_ui.py`, `api/http_middleware.py` | `pytest -q tests -k "csp or headers or public_ui or portal"` | CSP/headers/HTML inchangés ou compatibles | Log CI + capture headers | CI à valider |

---

### #344 — [REFACTOR][P1] Extraire les routes et cas d'utilisation des objets et transferts

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend stockage/transferts.
- **Résumé preuve** : `api/routes_objects.py`, `api/routes_objects_ops.py`, `api/routes_objects_mutations.py`, `api/routes_objects_transfers.py`, `api/routes_shares.py`, `api/transfer.py`, `api/lifecycle.py`, use-cases objets/transferts.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Routes et payloads identiques | Exécuté cette session (contrat global), CI à valider | OpenAPI contract PASS; routeurs objets/transferts montés | `pytest -q tests/test_openapi_contract.py` | Contrat stable | Log CI | CI à valider |
| Tests single PUT, multipart, commit, abort, retry et erreurs | Test existe, Exécuté cette session (partiel) | `tests/test_transfer_engine.py`, `tests/test_async_verify.py`, `tests/test_consistency_c01_c10.py`, `tests/test_object_*usecase.py`; renfort ciblé cette session: `tests/test_object_commit_usecase.py` (CAS replay même digest, statut non committable, head manquant) et `tests/test_object_uploads_usecase.py` (replay verifying, refresh replay pending proche grace) | `pytest -q tests/test_transfer_engine.py tests/test_async_verify.py tests/test_consistency_c01_c10.py tests/test_object_uploads_usecase.py tests/test_object_commit_usecase.py` | Flux transfert majeurs verts; idempotence/replay/erreurs use-case renforcés | Log CI | CI à valider: suite complète |
| Tests de concurrence critiques | Test existe, Exécuté cette session (partiel) | C-03/C-04/C-05/C-07/C-10 PASS; C-01/C-02/C-06/C-08 existent; C-09 xfail | `pytest -q tests/test_consistency_c01_c10.py tests/test_transfer_engine.py tests/test_reconciler.py tests/test_two_phase_purge.py` | Concurrence/reprise critiques couvertes | Log CI | CI à valider; C-09 gap |
| Aucun octet de gros fichier transite inutilement par l'API | Décision humaine, CI à valider | Architecture historique `docs/ARCHITECTURE.md`; routes transferts extraites | Revue `api/routes_objects_transfers.py`, `api/transfer.py`, `api/s3.py` + test intégration presigned/multipart | Presigned/direct-to-S3 conservé | Revue + test stack | Décision humaine / validation stack |
| Aucun changement de permissions | CI à valider | `authz`/scopes dans code; contrat OK | `pytest -q tests/test_authz.py tests/test_security_isolation.py tests/test_openapi_contract.py` | Permissions inchangées | Log CI | CI à valider |

---

### #345 — [REFACTOR][P1] Extraire les routes et traitements médias et collections

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend médias/collections.
- **Résumé preuve** : `api/routes_covers.py`, `api/routes_hls.py`, `api/routes_collections.py`, `api/routes_audio_classifications.py`, `api/media_worker.py`, `api/thumbnail_service.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Routes et contrats inchangés | Exécuté cette session (contrat global), CI à valider | OpenAPI contract PASS; routes médias/collections présentes | `pytest -q tests/test_openapi_contract.py` | Contrat stable | Log CI | CI à valider |
| Tests thumbnail/HLS/subtitles/covers/tags/collections | Test existe, Exécuté cette session (ciblé) | `tests/test_hls_usecases.py`, `tests/test_covers_usecase.py`, `tests/test_cover_*`, `tests/test_tags_packs.py`, `tests/test_audio_classifications.py` etc.; `tests/test_hls_usecases.py` exécuté dans le pack ciblé | `pytest -q tests -k "thumbnail or hls or subtitle or cover or tag or collection or audio_classification"` | Fonctionnalités médias/collections vertes | Log CI | CI à valider: suite complète |
| FFmpeg borné en durée, ressources et arguments | Implémenté, Test existe, Exécuté cette session (ciblé) | `api/media_worker.py`, `api/routes_hls.py`, `api/thumbnail_service.py`; `tests/test_ffmpeg_bounds_345.py` (bornes timeout/threads/no-shell/args fixes) exécuté; aucun gap réel ajouté cette session | Revue code FFmpeg + `pytest -q tests/test_ffmpeg_bounds_345.py` | Arguments/temps/ressources bornés (preuves statiques) | Revue sécurité + log CI | Décision humaine/sécurité; CI à valider |
| Autorisations et cache/headers conservés | CI à valider | Routes extraites, middleware headers global | `pytest -q tests -k "cover or hls or collection or authz or headers"` | Authz/cache/headers conformes | Log CI | CI à valider |

---

### #349 — [REFACTOR][P2] Séparer progressivement contrôleurs, cas d'utilisation et domaine

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend architecture/domaine (par tranches).
- **Résumé preuve** : `docs/engineering/refactor-349-controllers-usecases.md`; nombreux `api/usecases/*` et `tests/test_*usecase*.py` non suivis/présents; routes extraites.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Routeurs minces, centrés sur transport et autorisation HTTP | Implémenté (partiel), Décision humaine | Routes extraites (`api/routes_*.py`) mais `api/main.py` encore important; use-cases présents | `wc -l api/main.py api/routes_*.py` + revue handlers | Handlers sans logique métier non triviale | Revue PR par domaine | Décision humaine: seuil “mince” |
| Cas d'utilisation testables sans serveur FastAPI | Implémenté, Test existe, CI à valider | `tests/test_*usecase*.py` (27 fichiers détectés) | `pytest -q tests/test_*usecase*.py` | Use-cases testés hors FastAPI | Log CI | CI à valider |
| Invariants métier testés au niveau domaine | Test existe, CI à valider | Tests domaine/use-cases + consistency/transfers existants | `pytest -q tests/test_*usecase*.py tests/test_consistency_c01_c10.py` | Invariants couverts au bon niveau | Log CI | CI à valider |
| Ports/adaptateurs limités aux frontières utiles | Décision humaine | Use-cases/infra séparés partiellement visibles | Revue `api/usecases/`, `api/routes_*`, `api/db*.py`, `api/s3.py` | Pas d'abstraction cérémonielle | Note revue architecture | Décision humaine |
| Pas d'abstraction purement cérémonielle | Décision humaine | Nécessite revue de conception | Revue PR/ADR | Abstractions justifiées par frontière réelle | Commentaires revue | Décision humaine |

**Blocants #349** : implémentation encore progressive; certains domaines/handlers peuvent conserver SQL/S3/logique métier. La preuve doit être apportée par domaine/tranche, pas globalement.

---

### #350 — [REFACTOR][P2] Renforcer le typage, les tests et les garde-fous de qualité

- **État GitHub** : OPEN.
- **Owner suggéré** : Backend plateforme / qualité.
- **Résumé preuve** : `docs/engineering/quality-debt-baseline.json`, `scripts/check_quality_ratchet.py`, `scripts/check_architecture_imports.py`, `.github/workflows/quality.yml`, `pyproject.toml`, `tests/test_architecture_guard.py`.

| Critère | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| Plan de réduction de dette quantifié | Implémenté | `docs/engineering/quality-debt-baseline.json` (Ruff advisory total 421, mypy errors 64, coverage 66%, fail_under 60) | `python3 -c "import json; print(json.load(open('docs/engineering/quality-debt-baseline.json'))['ruff']['advisory']['total'])"` | Baseline chiffrée et versionnée | Lien baseline + PR | Décision humaine: mettre à jour baseline seulement avec paydown réel |
| Mypy strictifié progressivement sans bascule brutale | Implémenté (ratchet), CI à valider | `check_quality_ratchet.py` compare erreurs mypy à baseline; baseline notes dirty worktree | `python3 scripts/check_quality_ratchet.py --skip-mypy` (Ruff seul) / `python3 scripts/check_quality_ratchet.py` | Pas de régression mypy; durcissement progressif | Log CI | CI à valider; baseline peut dériver sur worktree sale |
| Ruff warnings en baisse et règle promue au blocage quand à zéro | Implémenté (ratchet + workflow), CI à valider | `quality.yml` a Ruff blocking + ratchet; baseline advisory par code | `python3 scripts/check_quality_ratchet.py` | Pas d'augmentation dette; promotion règle à zéro possible | Log CI + diff baseline | CI à valider |
| Tests PostgreSQL réellement exécutés en CI | Implémenté (workflow), CI à valider | `.github/workflows/quality.yml` job `postgres-tests` | Run GitHub Actions `Quality / postgres-tests` | `test_pg_parity.py`, `test_pg_pool.py`, `test_repository_parity.py`, `tests/audiobook_service` verts sur PG | Lien run CI | CI à valider; non exécuté cette session |
| Contrôles d'architecture automatiques | Implémenté, Test existe, CI à valider | `scripts/check_architecture_imports.py`, `tests/test_architecture_guard.py`, workflow `Architecture import guard` | `python3 scripts/check_architecture_imports.py && pytest -q tests/test_architecture_guard.py` | Imports interdits/cycles détectés | Log CI | CI à valider |
| Seuil de couverture justifié par baseline | Implémenté (baseline/pyproject), CI à valider | Baseline: 66.0%, fail_under 60, note indicative; `pyproject.toml` modifié | `pytest tests/ -q --timeout=45 --cov=api --cov=audiobook --cov-report=term:skip-covered` | Couverture >= seuil ratchet/baseline retenu | Log CI + rapport couverture | CI à valider; baseline mesurée sur env imparfait (note) |
| Documentation qualité actualisée | Implémenté (partiel), CI à valider | `docs/engineering/QUALITE.md`, `docs/quality-guardrails.md`, `docs/engineering/quality-debt-baseline.json` modifiés/non suivis selon git status | `git diff -- docs/engineering/QUALITE.md docs/quality-guardrails.md` | Docs reflètent guardrails/ratchet réels | Diff PR | Décision humaine: cohérence doc/process |

**Blocants #350** : worktree sale ; baseline/ratchet doivent être évalués sur commit propre en CI. La couverture de baseline est explicitement marquée indicative dans le JSON.

---

### #351 — [PROGRAMME][ARCH] Refactorisation évolutive du backend AURA — monolithe modulaire

- **État GitHub** : OPEN.
- **Owner suggéré** : Tech lead / owner programme refactor.
- **Résumé preuve** : `docs/engineering/refactor-program-351.md`, issues #329-#350 listées, PRs de refactor mergées mentionnées dans docs/commits.

| Critère / DoD | Statut | Preuve | Commande de validation | Résultat attendu | Preuve à attacher en PR/CI | Blocant humain/CI |
|---|---|---|---|---|---|---|
| `api/main.py` ne contient plus de logique métier et devient point d'entrée/composition minimal | Implémenté (partiel), Décision humaine | `api/main.py` délègue lifespan/factory; routes extraites; mais fichier encore substantiel | `wc -l api/main.py && rg -n "@app\.|def " api/main.py` | main.py limité à composition/wiring | Revue architecture + métriques | Décision humaine: définition “minimal” |
| Chaque domaine a un propriétaire et des frontières documentées | Implémenté (partiel), Décision humaine | `docs/architecture/change-governance.md` carte initiale; docs refactor | `rg -n "Carte de propriété initiale|domain" docs/architecture/change-governance.md docs/architecture/README.md` | Propriétaires/frontières à jour | Lien doc | Décision humaine |
| Dépendances et contrats inter-domaines vérifiés automatiquement | Implémenté, CI à valider | `check_architecture_imports.py`, `test_architecture_guard.py`, `test_openapi_contract.py`, quality workflow | `python3 scripts/check_architecture_imports.py && pytest -q tests/test_architecture_guard.py tests/test_openapi_contract.py` | Guards/contrats verts en CI | Log CI | CI à valider |
| Aucun import circulaire non justifié | Implémenté, CI à valider | `check_architecture_imports.py` vérifie cycles top-level | `python3 scripts/check_architecture_imports.py` | Pas de cycle top-level non justifié | Log CI | CI à valider |
| Routes, permissions, payloads et invariants préservés | CI à valider | Contrat OpenAPI exécuté cette session; suites domaine existantes | `pytest -q tests/test_openapi_contract.py` + pack domaine/CI complet | Pas de régression contrat/sécurité/invariants | Log CI complet | CI à valider |
| Tests API, contrats, DB et flux critiques verts | CI à valider | Workflow quality inclut postgres-tests; suites nombreuses | Run CI `Quality` complet sur commit propre | Jobs verts | Liens runs CI | CI à valider |
| Documentation d'architecture et gouvernance maintenues | Implémenté, Décision humaine | Docs architecture/ADR/refactor/qualité présentes | Revue `docs/architecture/*`, `docs/adr/*`, `docs/engineering/*` | Docs alignées avec état réel | Diff PR | Décision humaine |
| Aucune technologie ni couche superflue ajoutée sans justification | Décision humaine | Revue PR/programme | Revue changements dépendances/infra | Pas de couche/techno non justifiée | Approbation revue | Décision humaine |

**Blocants #351** : issue programme/méta. Ne pas fermer avant que les sous-issues critiques soient fermées ou explicitement requalifiées, avec preuves CI/PR et décisions humaines enregistrées.

---

## Ordre de fermeture recommandé

> Ordre prudent, basé sur dépendances et risque de preuve. Ne pas fermer une issue sur la seule présence de code dans un worktree sale.

1. **#340 — Schémas Pydantic/HTTP** : prérequis de contrat/stabilité pour les extractions routes. Fermer après CI verte (`openapi`, `issue340_schemas`, architecture guard) sur commit/PR propre.
2. **#339 — Middlewares/lifecycle** : socle runtime transverse. Fermer après tests lifecycle/middleware + non-régression auth/rate-limit/headers en CI.
3. **#341 — Normalisation/sérialisation** : fermer après revue de propriété des fonctions, tests cas limites, et confirmation absence de fourre-tout.
4. **#342 — Auth** : fermer après suite auth/sécurité/CSRF/cookies/rate-limit verte en CI; revue sécurité humaine.
5. **#343 — Portail/catalogue public** : fermer après suites public/portail/CSP/headers/isolation en CI.
6. **#344 — Objets/transferts** : fermer après suites transfert/multipart/concurrence/reprise en CI; traiter ou accepter formellement le gap C-09.
7. **#345 — Médias/collections** : fermer après suites média/HLS/covers/tags/collections + revue bornage FFmpeg.
8. **#333 — Cohérence distribuée** : fermer quand doc + mapping C-01..C-10 sont validés, C-09 gap a décision explicite (fix/hook/faute-injection ou acceptation documentée), et CI couvre les cas critiques.
9. **#350 — Garde-fous qualité** : fermer après ratchet/architecture guard/PG tests/couverture verts en CI sur commit propre; baseline à jour.
10. **#349 — Contrôleurs/use-cases/domaine** : fermer par tranches/domaines ou après preuve explicite que critères sont satisfaits; nécessite revue humaine d'architecture.
11. **#334 — Gouvernance** : fermer après passage ADR-0007 à **Accepté** (ou décision formelle) et adoption visible du process PR.
12. **#351 — Programme** : fermer en dernier, comme issue méta, quand DoD global vérifié, sous-issues closes/requalifiées, et décisions humaines consignées.

## Commandes pack de validation

> Pack proposé. **Non exécuté dans cette session** sauf la ligne explicitement marquée. Adapter les variables d'environnement aux secrets CI.

### Pack rapide (déjà exécuté cette session)

```bash
AURA_API_ADMIN_PASSWORD=ci-dummy-password \
AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 \
AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 \
AURA_S3_ENDPOINT=https://127.0.0.1:9 \
AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 \
.venv/bin/python -m pytest tests/test_consistency_c01_c10.py tests/test_openapi_contract.py -q
```

Résultat observé 2026-12-02 : **14 passed, 4 skipped, 1 xfailed, 1 warning**.

### Pack contrats / architecture / qualité (CI local ou CI)

```bash
python3 scripts/check_architecture_imports.py
python3 scripts/check_quality_ratchet.py
pytest -q tests/test_architecture_guard.py tests/test_openapi_contract.py
pytest -q tests/test_issue339_app_lifecycle.py tests/test_issue340_schemas.py
pytest -q tests/test_app_factory.py
```

Résultat attendu : tous verts ; ratchet sans régression par rapport à `docs/engineering/quality-debt-baseline.json`.

### Pack domaines/use-cases

```bash
pytest -q tests/test_*usecase*.py
pytest -q tests -k "auth or authz or csrf or session or rate_limit"
pytest -q tests -k "public or portal or playlist or bookmark or progress"
pytest -q tests -k "thumbnail or hls or subtitle or cover or tag or collection or audio_classification"
```

Résultat attendu : suites domaine vertes, aucune régression contrat/sécurité.

### Pack transferts/concurrence/reprise

```bash
pytest -q tests/test_consistency_c01_c10.py
pytest -q tests/test_transfer_engine.py tests/test_async_verify.py tests/test_reconciler.py tests/test_two_phase_purge.py
pytest -q tests/test_object_uploads_usecase.py tests/test_object_commit_usecase.py tests/test_object_transfers_usecase.py tests/test_object_lifecycle_usecase.py
```

Résultat attendu : transferts/idempotence/reprise verts ; C-09 reste un gap connu tant que faute-injection stable absente.

### Pack PostgreSQL / CI

```bash
# Nécessite AURA_TEST_PG_DSN et AUDIOBOOK_TEST_DSN
pytest -q tests/test_pg_parity.py tests/test_pg_pool.py tests/test_repository_parity.py tests/audiobook_service --timeout=60
```

Résultat attendu : parité PG et tests audiobook verts sur service PostgreSQL réel (workflow `Quality / postgres-tests`).

### Pack couverture (informatif/ratchet selon politique)

```bash
AURA_API_ADMIN_PASSWORD=ci-dummy-password \
AURA_S3_ACCESS_KEY=ci-dummy-access-key-1234 \
AURA_S3_SECRET_KEY=ci-dummy-secret-12345678901234567890 \
AURA_S3_ENDPOINT=https://127.0.0.1:9 \
AURA_API_DB=:memory: AURA_COOKIE_SECURE=0 \
pytest tests/ -q --timeout=45 --cov=api --cov=audiobook --cov-report=term:skip-covered
```

Résultat attendu : couverture >= seuil défini (`fail_under` baseline 60, baseline mesurée 66.0% indicative selon `quality-debt-baseline.json`).

## Blocants humains / CI restants (globaux)

| Blocant | Type | Impact | Preuve/action de sortie |
|---|---|---|---|
| CI complète non exécutée sur commit propre | CI à valider | Impossible de clore #339-#345/#349/#350 avec preuve suffisante | Liens runs GitHub Actions verts sur PR/commit cible |
| Worktree sale | Décision humaine / process | Les preuves statiques peuvent inclure changements non commités | Isoler les changements de refactor dans PR(s) propres, puis relancer CI |
| C-09 faute-injection stable absente | Technique / Décision humaine | #333 ne peut pas être “entièrement prouvé” sur ce point | Implémenter hook faute-injection ou acter acceptation documentée du gap avec tests nominaux/replay |
| ADR-0007 statut Proposé | Décision humaine | #334 non actée formellement | Décision revue architecture: passer ADR à Accepté/Remplacé + commentaire issue |
| Adoption process gouvernance | Décision humaine | Templates/checklists peuvent exister sans usage | Preuve d'usage en PRs réelles / commentaire maintainers |
| Baseline couverture/mypy indicative | CI à valider / Décision humaine | #350 peut régresser ou être mal calibré | Relever baseline sur CI propre; mettre à jour `quality-debt-baseline.json` dans même PR de paydown |
| Preuves d'équivalence fine (headers/CSP/cookies/FFmpeg borné/presigned direct-to-S3) | CI à valider / revue humaine | #339/#343/#344/#345 | Logs CI ciblés + revue sécurité/perf |
| #351 méta dépend des sous-issues | Décision humaine | Fermeture prématurée risquée | Fermer en dernier avec checklist DoD globale |

## Preuves à attacher avant fermeture d'issue (gabarit)

Pour chaque issue fermée, attacher dans le commentaire de clôture :

1. **Commit/PR de référence** : SHA ou PR mergée sur `main`.
2. **CI** : lien(s) run(s) verts (Quality, postgres-tests, suites domaine).
3. **Tests ciblés** : commande + extrait de résultat.
4. **Doc/ADR** : lien vers doc/ADR mise à jour si critère documentaire.
5. **Décision humaine** : nom/date/commentaire pour tout critère “Décision humaine”.
6. **Écarts acceptés** : gap explicitement accepté (ex. C-09) avec justification et issue de suivi si nécessaire.

## Références

- Issues : #333, #334, #339, #340, #341, #342, #343, #344, #345, #349, #350, #351.
- Docs : `docs/architecture/distributed-consistency.md`, `docs/architecture/change-governance.md`, `docs/architecture/architecture-review-checklist.md`, `docs/architecture/feature-proposal-template.md`, `docs/adr/ADR-0007-change-governance.md`, `docs/adr/TEMPLATE.md`, `docs/ARCHITECTURE.md`.
- Refactor/qualité : `docs/engineering/refactor-program-351.md`, `docs/engineering/refactor-349-controllers-usecases.md`, `docs/engineering/refactor-closure-evidence.md`, `docs/engineering/quality-debt-baseline.json`, `docs/engineering/QUALITE.md`, `docs/quality-guardrails.md`.
- Scripts/CI : `scripts/check_architecture_imports.py`, `scripts/check_quality_ratchet.py`, `.github/workflows/quality.yml`.
- Tests clés : `tests/test_consistency_c01_c10.py`, `tests/test_openapi_contract.py`, `tests/test_architecture_guard.py`, `tests/test_app_factory.py`, `tests/test_issue339_app_lifecycle.py`, `tests/test_issue340_schemas.py`, `tests/test_*usecase*.py`.
- Code clés : `api/main.py`, `api/app_factory.py`, `api/app_lifecycle.py`, `api/http_middleware.py`, `api/normalizers.py`, `api/schemas/`, `api/routes_*.py`, `api/usecases/`.
