# Instructions obligatoires pour les agents — dépôt AURA

Ces règles s'appliquent à tout agent humain ou automatisé qui intervient dans ce dépôt. Elles priment sur les suppositions, les conventions implicites et les instructions génériques d'un outil.

## 1. Lire avant d'agir

Avant toute modification, lire :
- `docs/audiobook/12-agent-implementation-guide.md` pour tout travail Audiobooks ;
- `docs/audiobook/13-product-feature-catalog.md` pour le périmètre fonctionnel et les priorités ;\n- `docs/audiobook/15-ux-closure-audit.md` pour les écarts d'acceptation #650–#664 ;
- le README et la documentation du sous-système directement concerné ;
- les contrats, tests et implémentations existants avant de proposer une nouvelle abstraction.

Si une consigne, une issue et le code se contredisent, ne pas choisir silencieusement. Décrire le conflit, rechercher la source de vérité la plus récente et demander une décision si le doute affecte l'architecture, la sécurité, les données ou l'expérience produit.

## 2. Deux produits, un dépôt

Le dépôt héberge deux produits distincts :
- **AURA Vault / AURA Storage** : stockage privé, objets, transferts, partages et console de gestion ;
- **AURA Audiobooks** : catalogue éditorial, droits, auditeurs, bibliothèque, écoute et progression.

Un dépôt Git commun ne signifie pas une application, un domaine métier ou une interface communs.

### Interdictions par défaut
- Ne pas modifier `web/`, les écrans Vault, ses styles, ses routes ou ses composants pour réaliser une fonctionnalité Audiobooks.
- Ne pas déplacer, renommer ou mutualiser les composants Vault et Audiobooks sans ADR et accord explicites.
- Ne pas ajouter les règles commerciales Audiobooks au domaine de stockage AURA.
- Ne pas utiliser les comptes, sessions ou rôles opérateur de Vault comme identité des auditeurs.
- Ne pas publier des fichiers privés du Vault dans le catalogue Audiobooks.
- Ne pas contourner le backend Audiobooks en lisant directement sa base ou le stockage objet depuis le navigateur.

Toute modification transversale doit être justifiée dans la PR, limitée au contrat d'intégration nécessaire et accompagnée de tests de non-régression.

## 3. Frontières techniques connues

- `web/` : interface existante AURA Vault. Périmètre protégé.
- `api/` : API AURA Storage et portail public historique. Ne pas l'étendre pour y réimplémenter les règles métier Audiobooks.
- `audiobook/` : bounded context métier Audiobooks, API FastAPI, domaine, services, persistance et tests.\n- `audiobook-web/` : frontend dédié AURA Audiobooks en React + Vite + TypeScript, conformément à ADR-0011.
- `docs/audiobook/` : documentation de conception et de réalisation Audiobooks.
- `docker-compose.audiobook.yml` : overlay Compose optionnel du service backend Audiobooks.

Le backend Audiobooks possède ses propres identités auditeurs, droits, décisions d'accès et progression. Il utilise une frontière d'intégration explicite vers AURA Storage (`StoragePort`). Respecter cette frontière.

## 4. Respecter les décisions ADR-0011

Les décisions frontend sont validées :
- React + Vite + TypeScript en SPA ;
- dossier dédié `audiobook-web/` ;
- topologie same-origin : frontend et API sur `AUDIOBOOK_DOMAIN`, API sous `/api/v1` ;
- OIDC et sessions gérés par le backend, cookies sécurisés et CSRF ;
- client API typé généré depuis OpenAPI ;
- Vitest + Testing Library ; Playwright + axe-core sont prévus mais ne sont pas encore présents dans le workflow frontend ;
- image nginx et routage Compose/Traefik.

Ne pas remplacer ces choix, créer un second frontend, ou déplacer des fichiers vers `web/` sans nouvel ADR approuvé. Ne pas confondre les décisions approuvées avec les éléments déjà livrés : consulter `docs/audiobook/15-ux-closure-audit.md` pour les écarts d'implémentation constatés.

## 5. Sécurité et données

- Toute lecture/URL média doit résulter d'une décision d'accès positive du backend Audiobooks.
- Le navigateur ne reçoit jamais de secret serveur, jeton admin, clé privée KKiaPay, identifiant de service AURA ou credential PostgreSQL.
- Ne jamais activer `AUDIOBOOK_DEV_AUTH` en production.
- Ne pas contourner les droits, fenêtres temporelles, territoires, entitlements, suspension ou révocation.
- La présence d'un livre dans la bibliothèque ne prouve pas le droit de l'écouter.
- Ne pas rendre public un import personnel ou un objet privé.
- Ne pas introduire de migration destructive sans plan de migration, sauvegarde, compatibilité et tests.
- Ne jamais écrire de vraies valeurs secrètes dans le code, les fixtures, les logs ou la documentation.

## 6. Discipline de livraison

- Une PR = un objectif cohérent, un périmètre réduit et des critères d'acceptation vérifiables.
- Ne pas mélanger une refonte esthétique avec une migration backend ou une modification de sécurité non nécessaire.
- Préserver les contrats existants ; toute évolution d'API doit être documentée et testée.
- Ajouter ou mettre à jour les tests pertinents ; ne pas affaiblir/supprimer un test pour faire passer la CI.
- Exécuter les vérifications adaptées au périmètre et rapporter les commandes réellement exécutées et leurs résultats.
- Ne pas déclarer un test, un build, une migration ou un déploiement réussi sans preuve d'exécution.
- Ne pas fusionner ni déployer sans demande explicite du propriétaire.
- Mettre à jour la documentation dans la même PR que le changement qui la rend obsolète.

## 7. Format attendu dans chaque PR

La description doit préciser :
1. le problème et le résultat utilisateur ;
2. le produit et les répertoires touchés ;
3. les choix techniques et les raisons ;
4. les contrats/API/migrations modifiés ;
5. les risques de sécurité, de données et de régression ;
6. les tests exécutés avec résultats ;
7. les éléments non réalisés et les décisions encore ouvertes.

En cas d'incertitude, s'arrêter au périmètre sûr, documenter le blocage et poser une question ciblée plutôt que d'improviser.
