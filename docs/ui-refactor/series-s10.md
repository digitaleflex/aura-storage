# Rapport de série — S10 Performance et qualité

**Branche :** `feature/ui-performance` (dérivée de `feature/ui-polish`)
**Série :** S10 — dépend de S01–S09
**Date :** 09 décembre 2026

## Tâches terminées

1. Suppression de la requête redondante `repo.list_listen_playlists(principal["id"])` dans `GET /profil` et `POST /profil` : le dashboard use-case charge déjà les listes une fois, et `profile_page()` transmettait cette valeur à `_library_tabs()` qui l'ignorait.
2. Signature simplifiée : `profile_page(principal, message, error, stats, dashboard)` et `_library_tabs(dashboard, csrf)`. Aucun appelant de test n'utilisait l'ancien paramètre.
3. Vérification de la taille des assets servis sur `/profil` : `portal.css` < 100 Ko, somme des six scripts < 60 Ko (mesurés par `tests/test_portal_profile_performance.py`).
4. Aucune bibliothèque ajoutée, aucun chargement réseau supplémentaire : le nouveau `library-manager.js` travaille sur le DOM déjà rendu.

## Contrôles réseau/console

Le harnais de capture Chromium ne signale aucune erreur JavaScript sur les 9 résolutions ; les seules requêtes vers `/portal-assets/*` sont celles déclarées dans `_head()` et en fin de `profile_page()`, toutes versionnées par `asset_url()`.

## Non retenu

- Aucune optimisation de `web/dist` : le portail public est servi par l'API Python, ce bundle concerne la console admin uniquement.
- Aucune suppression de fonctionnalité pour améliorer un score Lighthouse artificiel.

## Tests

- `ruff check api tests` : OK ; `pytest` ciblé : **114 passed**.
- Nouveau `tests/test_portal_profile_performance.py` verrouillant l'absence de double requête et la taille des assets.

## Points restants

- S11 : exécution complète des suites Python et Playwright + document de régression.
