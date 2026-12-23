# Guide d'implémentation pour les agents — AURA Audiobooks

**Statut :** règles de travail applicables immédiatement. Les décisions marquées « à valider » ne sont pas des choix techniques autorisés.
**Périmètre :** interface Audiobooks, backend métier, intégration avec AURA Storage et livraison.
**Référence obligatoire :** `/AGENTS.md` à la racine du dépôt.

---

## 1. Vision produit et séparation

AURA Audiobooks est un produit autonome dans le dépôt commun `digitaleflex/aura-storage`. AURA Vault demeure une interface et un produit distincts.

- Promesse éditoriale : **AURA — Écouter. Comprendre. Évoluer.**
- Positionnement : premium, éditorial, accessible et chaleureux.
- Parcours produit : découvrir → écouter → comprendre → progresser → revenir.
- La qualité de l'expérience d'écoute et la confiance dans les droits d'accès priment sur les effets visuels et les fonctionnalités secondaires.

**Important :** « deux interfaces séparées » ne signifie pas qu'il faut créer deux dépôts. Cela signifie des applications, composants, routes, styles, configurations et responsabilités séparés dans le même dépôt.

## 2. Carte du dépôt et responsabilités

| Chemin | Responsabilité | Règle |
|---|---|---|
| `web/` | Interface AURA Vault | Hors périmètre des PR Audiobooks par défaut |
| `api/` | API Storage et portail historique | Ne pas y réimplémenter le domaine Audiobooks |
| `audiobook/` | Backend métier Audiobooks | Source des règles d'accès, droits, progression et identité auditeur |\n| `audiobook-web/` | Frontend dédié Audiobooks (React + Vite + TypeScript) | Application séparée de Vault ; utiliser les contrats API backend |
| `tests/audiobook_service/` | Tests du service Audiobooks | À étendre avec toute évolution backend |
| `docs/audiobook/` | Documentation produit et technique Audiobooks | À maintenir synchronisée |
| `docker-compose.audiobook.yml` | Overlay de déploiement du backend Audiobooks | Ne pas confondre backend et frontend |

Les décisions structurantes du frontend sont validées dans **ADR-0011** : React + Vite + TypeScript, SPA dans `audiobook-web/`, same-origin (frontend et API sur `AUDIOBOOK_DOMAIN`, API sous `/api/v1`), client OpenAPI typé, cookies/CSRF/OIDC gérés par le backend et déploiement prévu via nginx + Compose/Traefik. Le scaffold existe. Ne pas rouvrir ces décisions ni choisir une architecture concurrente sans nouvel ADR approuvé. En revanche, distinguer décision approuvée et implémentation effectivement livrée : le rapport [audit UX #650–#664](15-ux-closure-audit.md) documente les écarts actuels.

## 3. Architecture cible et frontières

### 3.1 Responsabilités Audiobooks

Le backend `audiobook/` est responsable de :
- l'identité et du profil des auditeurs ;
- du catalogue éditorial (œuvres, éditions, contributeurs, pistes, chapitres) ;
- des bibliothèques et favoris personnels ;
- des contrats, droits, fenêtres temporelles, territoires et entitlements ;
- des décisions d'accès auditées ;
- des sessions d'écoute, événements, progression, historique et statistiques personnelles ;
- de l'administration éditoriale et des audits métier.

AURA Storage reste responsable des objets binaires, de leur intégrité, de leur stockage et de leur diffusion technique. Le backend Audiobooks communique avec lui via `StoragePort` et une identité de service à privilèges minimaux.

### 3.2 Flux média obligatoire

Le frontend ne doit jamais fabriquer une URL de stockage ou accéder directement à SeaweedFS/S3 pour contourner les règles métier.

Flux attendu :
1. le client demande au backend Audiobooks l'accès à une édition/piste ;
2. le backend évalue compte, publication, droits actifs, territoire, entitlement, appareil et disponibilité de l'asset ;
3. le backend journalise la décision ;
4. uniquement après `ALLOW`, le backend utilise l'adaptateur de stockage pour obtenir une capacité média courte ;
5. le client lit le média avec l'URL/capacité délivrée.

Une bibliothèque ou un favori n'accorde aucun droit d'écoute. Un refus d'accès doit rester un refus même si le client connaît l'identifiant, le slug ou l'URL d'un média.

### 3.3 Identité

Les auditeurs Audiobooks sont distincts des utilisateurs opérateurs/admin de Vault. Ne pas partager les cookies, sessions, rôles ou mécanismes d'autorisation par simple commodité.

L'authentification Google OIDC et les sessions Audiobooks existent côté backend. Le frontend suit la stratégie same-origin, cookies HttpOnly/Secure/SameSite, CSRF et redirection OIDC décrite dans ADR-0011. Ne pas introduire de flux d'authentification concurrent.

## 4. État réel : ne pas reconstruire l'existant

D'après les documents d'implémentation actuels :
- Lot 1 : fondations métier, identité auditeur, catalogue, bibliothèque, contrôle d'accès initial, écoute et progression événementielle implémentés ;
- Lot 2 : droits/territoires, entitlements, révocation, historique, statistiques personnelles et tableau de bord des refus implémentés ;
- paiement réel, facturation et abonnement commercial complet : Lot 3, ne pas les considérer comme livrés ;
- téléchargement/hors ligne complet : Lot 4, ne pas le considérer comme livré ;
- recherche/recommandations avancées, notifications et analytique approfondie : selon le périmètre des lots suivants ; vérifier le code avant de réutiliser ou d'annoncer une capacité.

Ces statuts décrivent le code et les tests documentés, pas une acceptation en production. Le service backend n'est pas réputé déployé en production simplement parce que l'overlay Compose existe.

Avant toute nouvelle implémentation :
1. lire `10-lot1-implementation.md` et `11-lot2-implementation.md` ;
2. vérifier les routes et schémas réellement présents dans le code ;
3. lire les tests correspondants ;
4. réutiliser le domaine et les services existants ;
5. signaler toute divergence entre documentation et code.

## 5. Décisions produit UI déjà retenues

### 5.1 Identité visuelle et ambiances

L'expérience doit être adaptative et premium, sans créer quatre applications différentes.

| Ambiance | Intention | Accent |
|---|---|---|
| Discover | Curiosité, exploration | Violet `#B66AFF` |
| Learn | Concentration, apprentissage | Ambre `#FFB547` |
| Relax | Détente, confort | Turquoise/vert `#54D6B5` |
| Night | Écoute nocturne | Bleu `#78A9FF` |

Références de surfaces sombres initialement proposées :
- Discover : fond `#170D28`, surface `#241638`
- Learn : fond `#21150B`, surface `#302113`
- Relax : fond `#0B2425`, surface `#153536`
- Night : fond `#080F20`, surface `#111D35`

Ces valeurs sont des tokens de direction visuelle, pas une permission de coder des couleurs en dur. Les variantes claires et les contrastes doivent être calculés et vérifiés WCAG AA.

### 5.2 Thème et ambiance sont deux réglages indépendants

- Thème d'affichage : clair, sombre ou système.
- Ambiance AURA : Discover, Learn, Relax ou Night.
- L'utilisateur garde le contrôle de son ambiance.
- Une suggestion contextuelle peut être proposée, jamais imposée ni appliquée de façon inattendue.
- Un changement d'ambiance ne doit pas recharger l'application.
- Respecter `prefers-reduced-motion`.

### 5.3 Direction d'interface

- Typographies de référence : Manrope pour l'interface, DM Serif Display pour les titres éditoriaux.
- Grille d'espacement de base : 4 px, avec priorité aux multiples de 8 px.
- Cartes : rayons de 16–20 px ; boutons : 12–14 px ; panneaux : 20–24 px.
- Cibles tactiles : au moins 44 px.
- Transitions : environ 200–300 ms, réduites/désactivées selon la préférence de mouvement.
- Couvertures de livres valorisées, hiérarchie éditoriale claire, densité modérée.
- Responsive mobile-first, navigation clavier, focus visible et contrastes WCAG AA.

Ne pas introduire de néons, dégradés décoratifs omniprésents, glassmorphism systématique, animations lourdes ou composants génériques sans cohérence éditoriale.

## 6. Navigation et expérience cible

La navigation produit prévue comprend :
- Découvrir ;
- Écouter / reprise de lecture ;
- Ma bibliothèque ;
- AURA Mind ;
- Profil et préférences.

Un mini-lecteur persistant est prévu lorsqu'une écoute est en cours. Le lecteur complet doit couvrir au minimum : couverture, titre, auteur/narrateur, piste/chapitre, lecture/pause, progression, vitesse, minuterie de sommeil, reprise et états d'erreur/chargement.

### Onboarding

Parcours court, guidé et ignorable :
1. présenter la promesse ;
2. proposer une intention facultative (Discover/Learn/Relax/Night) ;
3. proposer quelques centres d'intérêt facultatifs ;
4. afficher au maximum trois recommandations réelles, avec une raison compréhensible ;
5. proposer un aperçu autorisé sans inscription lorsque les droits le permettent ;
6. permettre de sauvegarder localement une sélection ;
7. demander un compte au moment où la synchronisation ou la persistance le justifie.

Aucune inscription ou demande de paiement prématurée. Aucun contenu ou résultat de recommandation fictif.

### AURA Mind

Espace personnel pour notes, passages/idées sauvegardés et progression. Ne pas le transformer en réseau social ni introduire une IA conversationnelle sans issue/ADR dédiée, règles de confidentialité, sources autorisées et contrôle des coûts.

### Rétention éthique

Pas de pénalités de séries, culpabilisation, urgence artificielle ou notifications excessives. Les rappels doivent être configurables et faciles à désactiver.

## 7. Décisions techniques frontend — ADR-0011

Les décisions ci-dessous sont **validées**. Un agent doit les appliquer, pas les remettre en débat sans nouvelle demande explicite et nouvel ADR approuvé.

| Sujet | Décision |
|---|---|
| Framework | React + Vite + TypeScript, SPA |
| Dossier | `audiobook-web/` |
| Origines | Same-origin : frontend et API sur `AUDIOBOOK_DOMAIN`, API sous `/api/v1` |
| Authentification | OIDC géré par le backend ; cookies HttpOnly/Secure/SameSite=Lax ; CSRF sur les mutations |
| Contrat API | OpenAPI FastAPI, types générés par `openapi-typescript`, fetch natif |
| Tests unitaires | Vitest + Testing Library |
| Tests E2E/accessibilité | Playwright + axe-core prévus par l'ADR ; non présents dans le workflow frontend inspecté au 23-12-2026 |
| Déploiement | Image nginx statique, Compose + Traefik, routage par path |

**État d'implémentation :** le scaffold, le client typé, les tests Vitest, le workflow typecheck/tests/build et le build Docker existent. L'intégration frontend dans `docker-compose.audiobook.yml` et les contrôles Playwright/axe restent à terminer. Voir [l'audit UX](15-ux-closure-audit.md).

## 8. Règles API et intégration frontend

- L'API Audiobooks est sous le préfixe documenté `/api/v1` ; vérifier chaque endpoint dans le code avant utilisation.
- Ne pas inventer de payloads. Lire les schémas Pydantic, les routes et les tests.
- Ne pas exposer le token admin bootstrap dans le navigateur.
- Ne pas appeler les endpoints admin depuis l'application auditeur.
- Gérer explicitement les états : non authentifié, interdit, droits expirés, territoire restreint, édition suspendue, média indisponible, réseau indisponible, conflit de progression et session/appareil révoqué.
- Ne pas traiter une erreur d'accès comme une erreur réseau ni faire de fallback vers une URL publique historique.
- Les événements analytiques ne doivent contenir ni secrets, ni données de paiement, ni données personnelles non nécessaires.
- Les préférences d'ambiance et d'affichage peuvent être locales avant connexion ; leur synchronisation serveur dépend du contrat réellement disponible.

## 9. Règles backend

- Garder les règles métier dans le domaine/services Audiobooks, pas dans les route handlers ou le frontend.
- Maintenir les invariants d'accès, de droits et de progression.
- Les événements d'écoute sont append-only et idempotents ; ne pas revenir à un simple last-write-wins.
- Respecter les versions/CAS et les conflits de progression explicites.
- Toute décision d'accès reste explicable et auditée.
- Toute migration doit être additive et réversible lorsque possible ; documenter les exceptions.
- Toute intégration Storage utilise `StoragePort`, jamais une dépendance métier directe au SDK S3 dans le domaine.

## 10. Tests et définition de fini

Pour une modification backend :
- tests domaine ;
- tests API/intégration pertinents ;
- tests PostgreSQL avec `AUDIOBOOK_TEST_DSN` lorsque la modification touche la persistance ;
- vérification des refus d'accès, révocations, droits territoriaux et cas de concurrence pertinents.

Commande de référence documentée :
```bash
PYTHONPATH=$PWD .venv/bin/python -m pytest tests/audiobook_service -q
```

Pour le frontend, le package réel est `audiobook-web/package.json`. Le workflow `.github/workflows/audiobook-web.yml` exécute `npm ci`, `npx tsc -b`, `npm run test`, `npm run build` et le build Docker. Ne pas prétendre que Playwright, axe-core ou lint sont exécutés : ils ne figurent pas dans le workflow inspecté ; leur ajout est un travail restant.

Toute PR UI doit au minimum vérifier :
- mobile (largeur de référence 390 px) et desktop ;
- clavier et focus visible ;
- états loading/empty/error/unauthorized ;
- contrastes WCAG AA ;
- `prefers-reduced-motion` ;
- aucune régression de Vault ;
- appels API conformes au backend et aux droits.

Une fonctionnalité n'est pas « terminée » parce que son écran s'affiche : son flux réel, ses états d'échec, ses permissions et ses tests doivent être couverts.

## 11. Règles PR et changements interdits sans validation

Chaque PR doit être petite, traçable et limitée à une issue ou un objectif cohérent. Elle doit indiquer les fichiers touchés, les décisions, les tests exécutés, les risques et les limites restantes.

Accord explicite requis avant :
- modifier `web/` ou le portail historique pour une tâche Audiobooks ;
- modifier le contrat d'intégration AURA Storage / `StoragePort` ;
- changer l'authentification, les origines, cookies, CORS ou la politique d'accès ;
- ajouter un fournisseur de paiement ou modifier les règles commerciales ;
- changer le framework ou la structure du frontend ;
- lancer une migration destructive, fusionner ou déployer.

## 12. Sources de vérité à consulter

- [Dossier de conception](README.md)
- [Catalogue fonctionnel produit](13-product-feature-catalog.md) — priorités, périmètre, statuts et liens vers les issues\n- [Audit des issues UX fermées](15-ux-closure-audit.md) — preuves et écarts constatés sur #650–#664
- [Modèle métier](02-domain-model.md)
- [Invariants](03-invariants.md)
- [Cycle de vie](04-lifecycles.md)
- [Plan de livraison et risques](08-delivery-plan-and-risks.md)
- [Revue de conception et décisions](09-design-review-and-decisions.md)
- [Implémentation Lot 1](10-lot1-implementation.md)
- [Implémentation Lot 2](11-lot2-implementation.md)
- [EPIC UX-01 — design system](https://github.com/digitaleflex/aura-storage/issues/650)
- [EPIC UX-02 — onboarding](https://github.com/digitaleflex/aura-storage/issues/651)

**Règle finale :** le catalogue fonctionnel est la référence de cadrage produit ; les ADR sont la référence des décisions techniques ; les issues sont la référence du travail à exécuter. Si le code, les tests et la documentation ne concordent pas, ne pas masquer l'écart. Le signaler et corriger la source de vérité dans la même PR ou ouvrir une tâche dédiée.
