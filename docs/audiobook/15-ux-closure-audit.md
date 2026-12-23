# Audit des issues UX fermées — AURA Audiobooks

**Date de l'audit :** 23 décembre 2026  
**Périmètre :** issues #650 à #664 et frontend dédié `audiobook-web/`.  
**Nature :** revue documentaire et inspection statique du code GitHub.  
**Non effectué :** exécution locale de `npm ci`, `npm test`, `npm run build`, tests navigateur, revue visuelle réelle, audit axe/WCAG, validation en production.

## 1. Conclusion exécutive

Les 15 issues #650–#664 sont en état **closed** sur GitHub. Pourtant, les critères d'acceptation présents dans leurs descriptions sont tous laissés décochés. La fermeture des issues ne fournit donc pas, à elle seule, une preuve de conformité.

Le dépôt contient bien un frontend dédié `audiobook-web/` en React + Vite + TypeScript, des tokens, des composants, des écrans d'onboarding, des modules de découverte, un lecteur, une bibliothèque, AURA Moments, des parcours, des statistiques et un socle hors ligne.

Cependant, plusieurs écrans sont encore des démonstrateurs alimentés par des données fictives, et certains flux fondamentaux ne sont pas reliés au lecteur ou au backend réel. La présence d'un composant ou d'un écran ne prouve pas que le parcours produit fonctionne de bout en bout.

**Verdict :**
- **Design system :** socle présent, conformité et validation visuelle non démontrées.
- **Onboarding :** parcours UI présent, intégration réelle et instrumentation incomplètes.
- **Découverte :** recommandations backend consommées sur l'accueil, mais collections et reprise restent simulées.
- **Lecteur :** UI présente, mais la progression audio du PlayerContext est explicitement simulée ; le composant HLS n'est pas intégré au parcours du lecteur observé.
- **AURA Mind :** interface de notes présente, mais données mockées et état local ; pas de preuve d'une persistance backend.
- **Accessibilité :** checklist manuelle encore entièrement non cochée ; pas de pipeline axe/E2E constaté.

Ne pas considérer les EPIC #650–#654 ni leurs issues filles comme acceptées fonctionnellement tant que les preuves ci-dessous ne sont pas réunies.

## 2. Méthode et limites

Sources inspectées :
- état et critères des issues GitHub #650 à #664 ;
- arborescence du dépôt et fichiers `audiobook-web/` ;
- composants, écrans, services et hooks frontend ;
- `audiobook-web/package.json`, workflow `.github/workflows/audiobook-web.yml` ;
- ADR-0011 et documentation Audiobooks.

L'audit est une inspection statique du code sur la branche par défaut. Les affirmations « présent » signifient qu'un fichier ou un flux de code existe. Elles ne signifient pas que le flux a été exécuté avec succès, que le backend est déployé ou que le comportement est validé en production.

## 3. Matrice issue par issue

| Issue | État GitHub | Constat dans le dépôt | Verdict audit |
|---|---|---|---|
| [#650 — Design system](https://github.com/digitaleflex/aura-storage/issues/650) | Closed, critères décochés | Tokens, composants UI et vitrine `/showcase` présents. Contrastes, captures et validation 390 px/desktop non prouvés. | **Partiel — preuve manquante** |
| [#651 — Onboarding](https://github.com/digitaleflex/aura-storage/issues/651) | Closed, critères décochés | Routes et écrans présents ; état local persistant. La migration vers le compte est un TODO. | **Partiel — intégration incomplète** |
| [#652 — Découverte**](https://github.com/digitaleflex/aura-storage/issues/652) | Closed, critères décochés | L'accueil appelle l'API de recommandations et enregistre des événements d'impression/clic. Collections et reprise d'écoute utilisent encore des mocks. | **Partiel — données mixtes** |
| [#653 — Lecteur et bibliothèque](https://github.com/digitaleflex/aura-storage/issues/653) | Closed, critères décochés | UI de lecteur, chapitres, mini-player et bibliothèque présents. `PlayerContext` simule le temps de lecture ; `LibraryScreen` utilise `MOCK_BOOKS`. | **Non accepté — lecteur réel à intégrer** |
| [#654 — AURA Mind](https://github.com/digitaleflex/aura-storage/issues/654) | Closed, critères décochés | Moments/notes, parcours et statistiques existent visuellement. Notes, parcours et statistiques principales utilisent des données mockées et un état local. | **Non accepté — persistance et données réelles manquantes** |
| [#655 — Tokens](https://github.com/digitaleflex/aura-storage/issues/655) | Closed, critères décochés | `tokens.css` contient les ambiances et thèmes ; hook `useAmbiance` et tests ciblés présents. Pas de preuve que tous les composants consomment exclusivement les tokens. | **Partiel — couverture à prouver** |
| [#656 — Ambiances**](https://github.com/digitaleflex/aura-storage/issues/656) | Closed, critères décochés | Switcher, hook, persistance locale, thèmes clair/sombre et test du hook présents. Captures light/dark des quatre ambiances et test de performance non trouvés. | **Partiel — validation visuelle manquante** |
| [#657 — Composants UI](https://github.com/digitaleflex/aura-storage/issues/657) | Closed, critères décochés | Bibliothèque de composants présente. Tests unitaires identifiés pour Button et Card ; la couverture complète des variants et états n'est pas démontrée. | **Partiel — couverture insuffisante** |
| [#658 — Responsive et accessibilité](https://github.com/digitaleflex/aura-storage/issues/658) | Closed, critères décochés | Styles de focus et reduced-motion présents. La checklist `src/__tests__/a11y-checklist.md` est entièrement décochée. Aucun axe/Playwright dans les dépendances ou scripts actuels. | **Non accepté — audit accessibilité à exécuter** |
| [#659 — Welcome](https://github.com/digitaleflex/aura-storage/issues/659) | Closed, critères décochés | Écran et route présents. Les critères de compréhension, rapidité et découverte sans inscription ne sont pas démontrés par un test E2E. | **Partiel — preuve UX manquante** |
| [#660 — Intérêts et intention](https://github.com/digitaleflex/aura-storage/issues/660) | Closed, critères décochés | Sélections et persistance locale présentes. La synchronisation compte/API n'est pas implémentée dans `migrateToAccount`. | **Partiel — local seulement** |
| [#661 — Recommandations guidées](https://github.com/digitaleflex/aura-storage/issues/661) | Closed, critères décochés | L'accueil utilise un service API de recommandations. L'écran d'onboarding `RecommendationsScreen` utilise explicitement `MOCK_RECOMMENDATIONS`. | **Non accepté pour l'onboarding** |
| [#662 — Aperçu sans inscription](https://github.com/digitaleflex/aura-storage/issues/662) | Closed, critères décochés | `PreviewPlayer` sait recevoir une source audio, mais `PreviewScreen` ne lui passe que le titre ; l'écran utilise des livres mockés et affiche un placeholder si la source manque. | **Non accepté — preview non relié à une source autorisée** |
| [#663 — Sauvegarde et gating compte](https://github.com/digitaleflex/aura-storage/issues/663) | Closed, critères décochés | Sauvegarde locale dans le provider. La migration vers le compte est un TODO ; aucun flux de rattachement validé n'est démontré. | **Non accepté — migration compte absente** |
| [#664 — Instrumentation activation](https://github.com/digitaleflex/aura-storage/issues/664) | Closed, critères décochés | Les événements de recommandations existent sur l'accueil. Les événements d'onboarding, preview, sauvegarde et création de compte demandés ne sont pas retrouvés dans le frontend ; aucun test E2E d'émission n'est présent. | **Non accepté — instrumentation activation à construire** |

**Note :** les intitulés marqués ** sont des liens de référence ; les verdicts portent sur les critères propres à chaque issue et non sur l'état du backend dans son ensemble.

## 4. Preuves techniques importantes

### 4.1 Design system

- `audiobook-web/src/styles/tokens.css` : tokens de base, ambiances Discover/Learn/Relax/Night et variantes de thème clair/sombre.
- `audiobook-web/src/hooks/useAmbiance.ts` : état d'ambiance/thème, persistance locale et application DOM.
- `audiobook-web/src/components/ui/` : composants Button, Card, Input, Dialog, Tabs, navigation, états, switchers, etc.
- `audiobook-web/src/__tests__/a11y-checklist.md` : checklist WCAG encore décochée.
- Tests repérés : Button, Card, hook d'ambiance et quelques composants. Ils ne prouvent pas une conformité WCAG globale.

### 4.2 Onboarding et découverte

- `OnboardingProvider.tsx` conserve les choix dans localStorage.
- `migrateToAccount()` contient explicitement un TODO d'intégration API.
- `RecommendationsScreen.tsx` définit des recommandations fictives.
- `PreviewScreen.tsx` ne passe pas de `src` au `PreviewPlayer`.
- `HomeScreen.tsx` consomme `fetchRecommendations()` pour le flux de recommandations de l'accueil, mais la reprise et les collections utilisent des données mockées.
- Les événements de recommandations ne remplacent pas l'instrumentation complète du funnel d'activation.

### 4.3 Lecteur, bibliothèque et Mind

- `PlayerContext.tsx` porte un commentaire explicite : minuterie de lecture simulée, à remplacer par un vrai élément audio.
- `HlsPlayer.tsx` existe, mais aucune intégration dans le flux `ImmersivePlayer` n'a été retrouvée lors de la recherche du symbole dans le dépôt.
- `LibraryScreen.tsx` initialise son état à partir de `MOCK_BOOKS`.
- `MomentsScreen.tsx` initialise ses notes à partir de `MOCK_NOTES` ; création/édition/suppression restent en mémoire React locale.
- `JourneyScreen.tsx` consomme `MOCK_JOURNEYS`.
- `InsightsScreen.tsx` consomme `MOCK_INSIGHTS`. Le bilan annuel possède, lui, un service API dédié ; cela ne rend pas les autres statistiques réelles.

### 4.4 CI et tests frontend

Le workflow `.github/workflows/audiobook-web.yml` exécute :
- `npm ci` ;
- `npx tsc -b` ;
- `npm run test` (Vitest) ;
- `npm run build` ;
- build Docker.

Le workflow ne montre pas de test Playwright ni axe. Le `package.json` inspecté ne déclare pas ces outils ni des scripts `lint`, `e2e` ou `a11y`. Les tests présents sont principalement unitaires. **Cet audit n'a pas exécuté ces commandes.**

## 5. Écart ADR-0011 / implémentation

ADR-0011 est accepté et valide React + Vite, le dossier `audiobook-web/`, same-origin, OpenAPI TypeScript, Vitest et un routage frontend/API via Compose/Traefik.

Le dépôt confirme le scaffold, le client typé généré, Vitest, un workflow de build/test et une image Docker frontend. Toutefois, l'overlay `docker-compose.audiobook.yml` inspecté ne déclare que `audiobook-api`, et le workflow frontend construit une image sans démontrer son intégration dans le Compose/Traefik de production. Le pipeline axe/Playwright décrit par l'ADR n'est pas présent dans le workflow inspecté.

L'ADR contient également des paragraphes historiques contradictoires (« aucun frontend n'existe », décisions « à valider », architecture « sous réserve ») alors que son statut et sa section de décisions finales sont acceptés. Ces passages doivent être harmonisés afin d'éviter que les agents suivent des instructions périmées.

## 6. Actions requises avant de considérer UX-01 à UX-05 comme livrés

### Bloquants fonctionnels
- [ ] Relier le lecteur à un vrai élément audio/HLS alimenté par une source issue du backend après décision d'accès positive.
- [ ] Relier progression, reprise, bibliothèque et favoris aux API Audiobooks ; supprimer les mocks de production.
- [ ] Brancher les recommandations de l'onboarding sur l'API réelle ; supprimer les recommandations fictives.
- [ ] Obtenir une URL/source d'aperçu autorisée côté serveur et la transmettre au PreviewPlayer ; appliquer la limite côté serveur.
- [ ] Implémenter la migration des choix et sauvegardes anonymes vers le compte.
- [ ] Persister notes et idées dans le backend avec isolation par auditeur, droits d'accès, suppression et export.
- [ ] Distinguer les données de démonstration des données de production et empêcher toute donnée fictive d'être présentée comme réelle.

### Qualité et preuves
- [ ] Ajouter des tests d'intégration des parcours onboarding → recommandation → aperçu → sauvegarde → création de compte.
- [ ] Instrumenter et tester les événements d'activation requis par #664.
- [ ] Ajouter Playwright pour les parcours critiques et axe-core pour les composants/écrans clés, ou documenter une alternative équivalente.
- [ ] Compléter la checklist accessibilité et produire les preuves de contraste, clavier, lecteur d'écran, reduced-motion et responsive.
- [ ] Produire les captures des quatre ambiances en clair/sombre à 390 px et desktop.
- [ ] Exécuter et joindre les résultats réels de typecheck, tests, build, E2E, a11y et build Docker.

### Livraison
- [ ] Vérifier le déploiement frontend + API sur la topologie same-origin approuvée par ADR-0011.
- [ ] Vérifier cookies, CSRF, OIDC, headers, cache et service worker sur l'environnement cible.
- [ ] Mettre à jour les issues #650–#664 avec des liens vers les preuves, puis décider lesquelles peuvent être réacceptées ou doivent être rouvertes.

## 7. Décision recommandée

Ne pas rouvrir mécaniquement les 15 issues ni créer une issue par critère. Garder ce rapport comme preuve d'audit, ouvrir une issue de suivi unique avec les blocages transverses, puis découper les livraisons verticales en sous-issues seulement lorsque leurs dépendances et critères sont précis.

**Ordre recommandé :**
1. vrai lecteur + accès média backend + progression ;
2. onboarding réel + preview autorisée + migration compte + événements ;
3. bibliothèque et AURA Mind persistants ;
4. validation design/accessibilité ;
5. intégration de déploiement et preuves de production.

La priorité n'est pas d'ajouter de nouvelles fonctions. Elle est de transformer le prototype visuel existant en produit fonctionnel fiable.
