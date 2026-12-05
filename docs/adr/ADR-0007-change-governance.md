# ADR-0007 — Gouvernance du changement et nouveaux domaines

- Statut: Proposé
- Date: 2026-11-26
- Auteurs: programme refactor architecture
- Issue: #334
- Domaines: tous domaines backend, docs, processus PR

## Contexte

AURA va continuer à recevoir de nouveaux domaines, intégrations, règles métier et workers. Sans cadre léger, le risque est la dérive des frontières, des contrats implicites, des migrations non maîtrisées et des exceptions non retirées.

## Décision

Adopter une gouvernance **proportionnée** et versionnée:

1. **Qualification du changement**: local / modéré / majeur / exception temporaire.
2. **Artefacts obligatoires selon niveau**: PR normale pour local; checklist architecture pour modéré; feature proposal + ADR pour majeur.
3. **Propriété explicite** des domaines et tables; pas d’écriture cross-domaine directe par défaut.
4. **Revue mesurable**: cycles, dépendances interdites, taille/complexité, contrats, duplication, coût opérationnel.
5. **Exceptions temporaires bornées**: propriétaire, risque, garde-fous, date d’expiration, issue de retrait.
6. **Dépréciation progressive** des modules obsolètes: marquer, mesurer, migrer, observer, retirer par paliers.

## Artefacts

- `docs/architecture/change-governance.md` — processus, propriété, seuils, exceptions, dépréciation.
- `docs/adr/TEMPLATE.md` — template ADR.
- `docs/architecture/feature-proposal-template.md` — template proposition.
- `docs/architecture/architecture-review-checklist.md` — checklist PR/revue.

## Conséquences

- Positives: décisions traçables, onboarding plus simple, dette explicite, moins de couplage accidentel.
- Négatives: petite surcharge documentaire pour les changements structurants; à compenser en gardant les templates courts.
- Non objectif: créer un comité lourd; les petits changements restent légers.

## Références

- Issue: #334
- Doc: `docs/architecture/change-governance.md`
- ADR liées: `docs/adr/ADR-0001-modular-monolith-boundaries.md`, `docs/adr/ADR-0003-contract-governance.md`
