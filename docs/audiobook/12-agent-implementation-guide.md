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
| `audiobook/` | Backend métier Audiobooks | Source des règles d'accès, droits, progression et identité auditeur |
| `tests/audiobook_service/` | Tests du service Audiobooks | À étendre avec toute évolution backend |
| `docs/audiobook/` | Documentation produit et technique Audiobooks | À maintenir synchronisée |
| `docker-compose.audiobook.yml` | Overlay de déploiement du backend Audiobooks | Ne pas confondre backend et frontend |

Le framework du frontend dédié est validé : **React + Vite (SPA)**, conformément à l'ADR-0011. En revanche, le dossier frontend dédié, la stratégie monorepo, les domaines/origines, l'authentification navigateur et le déploiement restent à décider. Ne pas créer le scaffold ni choisir ces éléments avant les ADR correspondants.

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

L'authentification Google OIDC et les sessions Audiobooks existent côté backend. Le choix d'une stratégie frontend, des origines et du partage éventuel de cookies doit être documenté dans un ADR et validé avant implémentation.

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

## 7. Décisions techniques encore à valider

Les points suivants sont bloquants pour le scaffold du frontend et ne doivent pas être devinés par un agent :

| Décision | Statut |
|---|---|
| Framework frontend | **Validé : React + Vite (SPA)** — ADR-0011 |
| Dossier frontend dédié et stratégie monorepo | À valider |
| Domaine public du frontend et séparation des origines API | À valider |
| Stratégie CORS, cookies, CSRF et redirections OIDC | À valider |
| Gestion des contrats API (OpenAPI, client généré ou client manuel typé) | À valider |
| Outil de tests UI/E2E et pipeline CI du frontend | À valider |
| Service Compose, routage Traefik et stratégie de déploiement frontend | À valider |

Un agent peut préparer une proposition d'ADR, un inventaire ou une analyse comparative. Il ne peut pas appliquer seul une option à cette liste.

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

Pour le frontend, les commandes de lint, tests, build, accessibilité et E2E seront ajoutées après validation du framework et de l'outillage. Ne pas inventer de scripts npm avant d'avoir inspecté le package réellement choisi.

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
- [Catalogue fonctionnel produit](13-product-feature-catalog.md) — priorités, périmètre, statuts et liens vers les issues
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
