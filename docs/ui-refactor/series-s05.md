# Rapport de série — S05 Statistiques et analytics

**Branche :** `feature/ui-analytics` (dérivée de `feature/ui-library`)
**Série :** S05 — dépend de S01–S04
**Date :** 09 décembre 2026

## Tâches terminées

1. Objectif/série séparés des indicateurs : `.stats-layout` en deux colonnes (320 px / 1fr) sur grand écran, une colonne ≤ 900 px.
2. Quatre indicateurs uniformes (`.stat-card`) : Fichiers, Temps d’écoute, Livres terminés, Écoutes enregistrées — icône discrète, valeur dominante, unité et note.
3. Deux graphiques seulement : activité sur 12 semaines et répartition par thème. La répartition horaire devient une phrase (« Vous écoutez surtout… »), plus un troisième graphique.
4. Calendrier 53 semaines replié dans `<details class="calendar-fold">`, fermé par défaut.
5. Tableaux `sr-only` conservés pour l’accessibilité des barres, états vides explicites (`Vos tendances apparaîtront…`).
6. Ancien CSS `.figures-grid` / `.figure-*` supprimé, `--or` mort retiré de la charte en S01.

## Non-invention

Le **stockage** (`size_bytes`) n’est pas exposé par `public_profile` ni `listen_dashboard` : aucun pourcentage ni « Go » n’a été inventé. Le quatrième indicateur utilise `listen_events`, champ réel. La note « mesurée » / « estimée » reflète la source réelle (`measured_listened_seconds` vs `estimated_listened_seconds`).

## Fonctionnalités préservées

Objectif hebdomadaire, `POST /profil/objectif`, `#progres`, série de 8 semaines, calendrier et détails par mois, compteurs réels.

## Tests

- `ruff check api tests` : OK ; `pytest` ciblé : **110 passed** ; Playwright : **20 passed**.
- Le test `test_progress_records_measured_events_without_double_counting` a été adapté aux nouveaux libellés tout en vérifiant toujours que la valeur **mesurée** est affichée.
- Captures : `docs/ui-refactor/evidence/after-s05/` ; aucun débordement horizontal.

## Points restants

- S07 : zone sensible et double confirmation de suppression.
- S08 : revue responsive complète sur 9 résolutions.
