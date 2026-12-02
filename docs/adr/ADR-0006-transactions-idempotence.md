# ADR-0006 — Transactions, idempotence et cohérence distribuée

- Statut: Proposé
- Date: 2026-11-26
- Auteurs: programme refactor architecture
- Issue: #333
- Domaines: objects/transfers, jobs/workers, storage/catalogue, ops

## Contexte

AURA combine un catalogue SQLite/PostgreSQL, SeaweedFS/S3, des URLs présignées, des workers in-process et des processus de réconciliation. Ces systèmes ne partagent pas de transaction atomique. Les flux critiques (upload/commit/abort/purge, replacement, verification, scrub, import/média) doivent donc avoir des garanties explicites.

## Décision

1. **Transaction locale DB uniquement** pour les invariants du catalogue. Aucun flux ne suppose une transaction distribuée DB+S3.
2. **Ordre sûr et réconciliable** pour les effets externes: réserver l’état DB avant suppression destructive quand nécessaire; vérifier S3 avant publication `available`.
3. **Idempotence obligatoire** sur les mutations critiques exposées aux retries (intents, commit, abort, jobs, webhooks futurs). Les clés sont opaques, bornées, scopées, non loguées.
4. **At-least-once, pas exactly-once** pour les workers/traitements asynchrones tant qu’aucun mécanisme démontré (outbox/dedup externe) n’existe.
5. **Réconciliation comme filet de sécurité**: `reconciler`, `verifier`, `scrubber`, `storage_reconcile` convergent vers un état sûr; ils ne masquent pas les bugs de transition.
6. **Outbox transactionnel différé**: ne l’introduire que pour un flux externe justifié (événement/bus/webhook non réconciliable).

## Détail opératoire

Le détail des flux, invariants, matrice d’échecs/compensations, courses, tests de reprise et plan de migration est maintenu dans:

- `docs/architecture/distributed-consistency.md`

## Conséquences

- Positives: langage commun sur les garanties réelles; réduction du risque de promesses incorrectes; base de tests concurrence/reprise.
- Négatives: documentation et discipline supplémentaires; certains correctifs (ex. cleanup abort) demandent du travail code/tests.
- Suivi: implémenter les tests C-01..C-10 et traiter les lacunes identifiées dans la matrice.

## Références

- Issue: #333
- Doc: `docs/architecture/distributed-consistency.md`
- Code: `api/routes_objects_transfers.py`, `api/transfer.py`, `api/lifecycle.py`, `api/reconciler.py`, `api/verifier.py`, `api/scrubber.py`, `api/import_worker.py`, `api/media_worker.py`, `api/db.py`, `api/db_pg.py`
