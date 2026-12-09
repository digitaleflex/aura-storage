# Rapport de série — S07 Paramètres et zone sensible

**Branche :** `feature/ui-settings` (dérivée de `feature/ui-analytics`)
**Série :** S07 — dépend de S01–S05
**Date :** 09 décembre 2026

## Tâches terminées

1. Section `#supprimer` transformée en **« Zone sensible · Paramètres du compte »** : contour d'avertissement, explication des conséquences, vocabulaire clair.
2. **Double confirmation** : ouverture d'un `<dialog>` natif, puis saisie obligatoire de `SUPPRIMER` pour activer le bouton de validation.
3. Nouveau script externe `api/portal_assets/account-settings.js` : ouverture, focus, activation conditionnelle, annulation, clic sur le backdrop. Aucun handler inline (CSP conservée).
4. **Fallback sans JavaScript** : le formulaire POST d'origine avec `data-confirm` est conservé dans `<noscript>` (contrat `test_public_portal.py:755` intact).
5. `#compte` reste le formulaire de nom d'affichage / email readonly ; toutes les ancres, notamment `#supprimer`, sont préservées.

## Fonctionnalités préservées

`POST /profil/supprimer` avec CSRF, anonymisation de l'historique (`usecases/public_profile.py:58-61`), effacement des cookies et redirection vers `/`. La route API `DELETE /api/public/me` reste inchangée.

## Tests

- `ruff check api` : OK ; `pytest` ciblé : **126 passed** ; nouveau `web/e2e/account-delete.spec.ts` : **2 passed**.
- Vérification E2E : bouton désactivé tant que la saisie n'est pas `SUPPRIMER` (insensible à la casse), annulation fonctionnelle, aucun débordement à 390 px.
- Captures : `docs/ui-refactor/evidence/after-s07/`.

## Points restants

- S08 : revue responsive exhaustive sur 9 résolutions.
- S09 : accessibilité (piège de focus de la feuille « Plus », live regions) et branchement de la recherche du header.
