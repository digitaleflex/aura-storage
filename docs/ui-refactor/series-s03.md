# Rapport de série — S03 Bienvenue et média

**Branche :** `feature/ui-dashboard-home` (dérivée de `feature/ui-layout`)
**Série :** S03 — dépend de S01, S02
**Date :** 09 décembre 2026

## Tâches terminées

1. Bloc de bienvenue restructuré : dateline localisée (`Mercredi 09 décembre 2026`), salutation agrandie (64 px desktop), description courte séparée, trois actions réelles sous le message.
2. Statistique retirée du bloc de bienvenue (elle reste dans `#stats`).
3. Carte de reprise immersive desktop : pochette 180 px, type et durée réels, auteur séparé du titre, chapitre, progression, bouton principal orange, menu « Autres actions » vers la fiche livre.
4. Carte compacte mobile : pochette 96 px à gauche, texte à droite, actions pleine largeur en dessous.
5. Nouveaux tests : contenu du bloc d'accueil, absence de bouton d'import inexistant, absence de format inventé.

## Décisions de non-invention

- **Aucun bouton « Importer un fichier »** : le portail public n'a aucune route d'import (`routes_import_jobs.py` appartient à la console/admin). Le bouton aurait été une fonctionnalité factice, donc interdite par la mission. Actions réelles retenues : « Reprendre l'écoute », « Ma bibliothèque », « Découvrir des livres ».
- **Aucun format « MP3 » affiché** : `list_listen_progress()` (`db.py:277-285`) et `_resume_item()` (`listen_dashboard.py:93-113`) n'exposent pas `content_type`/`size_bytes`. La carte affiche « Livre audio · <durée réelle> », sans invention.
- La mention « Arrêté à … sur <appareil> » et la progression proviennent du lecteur réel.

## Fonctionnalités préservées

`data-resume-object-id` / `data-resume-position`, lien `/?lecture=<id>&t=<pos>`, ancres `#reprendre` / `#bibliotheque`, classe `profile-card profile-resume`, tous les tests de navigation.

## Résultats

- desktop : titre 64 px, carte de reprise en 180 px/1fr, actions alignées.
- mobile 390×844 : carte 96 px/1fr, titre 22 px, actions pleine largeur, aucun débordement.
- Captures : `docs/ui-refactor/evidence/after-s03/`.

## Tests

- `ruff check api tests` : OK.
- `pytest tests/test_public_profile_sidebar.py tests/test_public_portal.py` : **108 passed**.
- `playwright test e2e/profile-sidebar.spec.ts` : **15 passed** (2 tests Axe WCAG A/AA). Le test de carte de reprise a été adapté à la nouvelle composition mobile (côte à côte au lieu d'empilé).

## Points restants

- S04 : recherche, filtres, tri, vues et panneau de détails de la bibliothèque.
- Les préférences de reprise (volume, vitesse, temps restant) restent dans `player.js`, inchangé.
