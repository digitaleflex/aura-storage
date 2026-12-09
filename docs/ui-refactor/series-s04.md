# Rapport de série — S04 Bibliothèque multimédia

**Branche :** `feature/ui-library` (dérivée de `feature/ui-dashboard-home`)
**Série :** S04 — dépend de S01, S02, S03
**Date :** 09 décembre 2026

## Tâches terminées

1. Barre d'outils au-dessus des onglets : recherche instantanée, filtres par collection réelle, tri (activité, nom, progression, durée), bascule liste/grille, compteur de résultats.
2. Nouveau script externe `api/portal_assets/library-manager.js` (CSP-safe, aucun `fetch`) : recherche sur `data-title`/`data-author`, filtres `data-kind`, tri, vues, panneau de détails, chargement progressif par lots de 12.
3. Attributs `data-library-item` sur les cinq types de lignes, alimentés **uniquement** par le dashboard réel (`_library_attrs`).
4. Panneau de détails `<dialog>` natif : titre, auteur, durée/progression réels, lien vers la fiche ; bouton « Détails » ajouté progressivement en JavaScript.
5. Empty state « aucun résultat » avec lien vers la bibliothèque complète.
6. Style dédié : toolbar responsive, chips actifs à l'orange, vues grille, `[hidden]` fiable, dialogue natif dimensionné.

## Limites assumées (aucune donnée inventée)

- **Pas de filtres « Audio / Vidéo / Documents / Images »** : la bibliothèque du profil ne contient que des livres audio ; les filtres proposés sont les cinq collections réelles (En cours, Terminés, Favoris, Marque-pages, Listes) + « Tout ».
- **Pas de bouton « Importer »** : aucune route d'import n'existe sur le portail public.
- **Pas de pagination serveur simulée** : le chargement progressif ne fait que révéler des lignes déjà rendues par le serveur (12 par lot). La vraie pagination reste celle de `/bibliotheque` (`page_size=60`).
- **Pas de tri par taille** : `size_bytes` n'est pas exposé par `listen_dashboard` ; seuls les champs réellement présents sont proposés.
- **Pas de favori contextualisé par ligne** : l'état « favori » d'un livre en cours n'est pas exposé par le use-case ; le bouton n'a pas été ajouté.
- **Sélection multiple non ajoutée** : aucune opération groupée n'existe côté backend.

## Fonctionnalités préservées

Les cinq onglets ARIA et leurs deep-links `#panel-*`, toutes les actions POST existantes (terminer, recommencer, retirer, réécouter, remettre en cours, retirer des favoris, éditer/supprimer un marque-page, déplacer/renommer/supprimer des listes, créer une liste), les formulaires CSRF et le fonctionnement sans JavaScript (toutes les lignes restent visibles sans le nouveau script).

## Résultats

- Recherche et filtres testés sur données réelles du dashboard ; compteur et empty state dynamiques.
- Captures : `docs/ui-refactor/evidence/after-s04/` ; `scrollWidth === clientWidth` sur 1440/1280/768/390 px.

## Tests

- `ruff check api tests` : OK ; `pytest` ciblé : **109 passed**.
- `playwright test e2e/library-manager.spec.ts e2e/profile-sidebar.spec.ts` : **20 passed** (dont 2 tests Axe WCAG A/AA).
- Nouveau `web/e2e/library-manager.spec.ts` : recherche, tri, vues, filtres, détails, overflow mobile.

## Points restants

- S05 : indicateurs synthétiques et graphiques lisibles.
- S07 : déplacement de la suppression dans une « Zone sensible » avec double confirmation.
- Le header global pointe encore vers `/bibliotheque#recherche` : la recherche du profil est désormais disponible via `#bibliotheque`, un branchement direct du header sera évalué en S09 (accessibilité/navigation).
