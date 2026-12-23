# Catalogue fonctionnel — AURA Audiobooks

**Version :** 1.0  
**Statut :** référence produit de travail — priorités et propositions, pas une déclaration de livraison.  
**Périmètre :** AURA Audiobooks uniquement. AURA Vault / AURA Storage reste un produit distinct.

> Ce document consolide les fonctionnalités envisagées, les chantiers déjà représentés par des issues et les évolutions proposées. Une idée inscrite ici n'est pas automatiquement un engagement de livraison.

## 1. Vision et différenciation

**Promesse : AURA — Écouter. Comprendre. Évoluer.**

AURA ne doit pas chercher à battre les grandes plateformes uniquement par la taille du catalogue ou par l'accumulation de fonctions. Sa différenciation doit venir d'une expérience d'écoute fiable qui aide l'auditeur à retenir, retrouver et appliquer ce qu'il découvre.

**Boucle produit :** Découvrir → Écouter → Comprendre → Mémoriser → Appliquer → Revenir.

Trois piliers :
1. **Écoute premium et fiable** : lecteur agréable, reprise robuste, qualité audio maîtrisée, droits respectés.
2. **AURA Mind** : notes, idées, passages mémorisés et progression personnelle.
3. **Découverte pertinente** : sélection éditoriale et recommandations compréhensibles, fondées sur le catalogue et les préférences réelles.

L'IA, le social avancé, la gamification et les fonctions complexes ne doivent pas devenir des prérequis au lancement.

## 2. Légende de suivi

Le statut de ce catalogue est indépendant de l'état GitHub d'une issue.

| Statut | Signification |
|---|---|
| **À vérifier** | Une issue ou une documentation décrit le sujet, mais le code, les tests et l'intégration frontend n'ont pas été vérifiés. |
| **Planifié** | Le sujet est déjà suivi par une issue ou un lot identifié. |
| **Proposé** | Idée consolidée ici, sans issue dédiée confirmée. |
| **Conditionnel** | À décider après validation du besoin, des droits, du modèle économique ou d'un ADR. |
| **Différé** | Volontairement hors du périmètre initial. |

**Une issue GitHub fermée n'est pas une preuve suffisante de livraison.** L'audit du 23-12-2026 a constaté que les issues #650–#664 sont fermées alors que leurs cases d'acceptation sont restées décochées. Le frontend dédié existe, mais plusieurs flux sont encore mockés ou non intégrés. Voir [le rapport d'audit](15-ux-closure-audit.md) et [l'issue de suivi #685](https://github.com/digitaleflex/aura-storage/issues/685). Vérifier code, tests, déploiement et critères avant de déclarer une fonctionnalité livrée.

## 3. Feuille de route recommandée

### P0 — Expérience fondamentale
Objectif : rendre AURA agréable et utile dès la première session.
- Identité visuelle et design system adaptatifs.
- Onboarding court, facultatif et ignorable.
- Accueil éditorial, découverte et fiches de livres.
- Lecteur complet et mini-lecteur persistant.
- Reprise et progression fiables.
- Bibliothèque personnelle.
- États explicites : droits, réseau, chargement et erreur.
- Responsive, accessibilité et performance mobile.

Issues : [#650](https://github.com/digitaleflex/aura-storage/issues/650), [#651](https://github.com/digitaleflex/aura-storage/issues/651), [#652](https://github.com/digitaleflex/aura-storage/issues/652), [#653](https://github.com/digitaleflex/aura-storage/issues/653), [#655–#664](https://github.com/digitaleflex/aura-storage/issues/655).

### P1 — Signature AURA : transformer l'écoute en valeur
- AURA Mind : notes, idées et passages sauvegardés.
- Retrouver ses notes par livre, date et recherche.
- Parcours éditorialisés construits à partir du catalogue réel.
- Aurore : rituel de découverte facultatif.
- Objectifs personnels et bilan de progression non culpabilisants.
- Export et suppression des données.
- Avis sur l'histoire et la narration avec modération.

Issues : [#515](https://github.com/digitaleflex/aura-storage/issues/515), [#516–#519](https://github.com/digitaleflex/aura-storage/issues/516), [#511](https://github.com/digitaleflex/aura-storage/issues/511), [#576](https://github.com/digitaleflex/aura-storage/issues/576), [#484](https://github.com/digitaleflex/aura-storage/issues/484).

### P2 — Intelligence et croissance maîtrisées
- Recherche enrichie et recherche dans les transcriptions autorisées.
- Recommandations explicables et contrôlables.
- Assistant AURA contextuel, limité aux contenus autorisés.
- Quiz et révision espacée après validation de l'usage des notes.
- Partage de livres, collections et extraits sous contrôle des droits.
- Avis séparant histoire et narration.

Issues : [#509](https://github.com/digitaleflex/aura-storage/issues/509), [#510](https://github.com/digitaleflex/aura-storage/issues/510), [#512](https://github.com/digitaleflex/aura-storage/issues/512), [#522](https://github.com/digitaleflex/aura-storage/issues/522), [#575](https://github.com/digitaleflex/aura-storage/issues/575), [#578](https://github.com/digitaleflex/aura-storage/issues/578).

### P3 — Robustesse avancée et extensions
- Téléchargement hors ligne avec droits, quotas, expiration et révocation.
- Synchronisation multi-appareils avancée.
- Mode économie de données et variantes audio adaptées au réseau.
- Notifications configurables.
- Statistiques personnelles et tableaux de bord éditoriaux.
- Administration des catalogues, droits, offres et opérations.
- Paiement et abonnement après validations juridiques, fiscales et opérationnelles.

Issues : [#506](https://github.com/digitaleflex/aura-storage/issues/506), [#507](https://github.com/digitaleflex/aura-storage/issues/507), [#521](https://github.com/digitaleflex/aura-storage/issues/521), [#568](https://github.com/digitaleflex/aura-storage/issues/568), [#572](https://github.com/digitaleflex/aura-storage/issues/572).

## 4. Catalogue fonctionnel consolidé

Les identifiants AF sont des références stables de discussion, pas des identifiants de base de données.

### AF-01 — Identité visuelle et expérience adaptative

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Ambiances Discover, Learn, Relax et Night | Adapter l'atmosphère à l'intention | P0 | À vérifier — #650, #656 |
| Thème clair/sombre/système indépendant de l'ambiance | Garder le contrôle de l'affichage | P0 | À vérifier — #650, #655 |
| Tokens sémantiques et composants cohérents | Maintenabilité et cohérence | P0 | À vérifier — #655–#658 |
| Responsive mobile-first, clavier, WCAG AA | Utiliser AURA partout | P0 | À vérifier — #658 |
| Transitions sobres et reduced motion | Confort sans ralentissement | P0 | À vérifier — #650, #656 |
| Préférences d'affichage mémorisées | Retrouver son environnement | P1 | Proposé |

### AF-02 — Onboarding et activation

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Présentation de la promesse et accès à la découverte | Comprendre AURA immédiatement | P0 | À vérifier — #659 |
| Choix facultatif d'intention et d'intérêts | Personnaliser sans questionnaire lourd | P0 | À vérifier — #660 |
| Parcours ignorable et reprenable | Éviter les impasses | P0 | À vérifier — #651 |
| Trois recommandations réelles avec explication | Découvrir sans surcharge | P0 | À vérifier — #661 |
| Aperçu audio anonyme limité côté serveur | Tester avant le compte | P0 | À vérifier — #662 |
| Sauvegarde locale puis rattachement au compte | Créer un compte au bon moment | P0 | À vérifier — #663 |
| Mesure de l'activation sans PII inutile | Améliorer le parcours | P1 | À vérifier — #664 |

### AF-03 — Découverte et catalogue

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Accueil éditorial configurable | Mettre en avant le bon contenu | P0 | À vérifier — #652 |
| Reprise de l'écoute en priorité | Réduire la friction de retour | P0 | À vérifier — #653 |
| Fiches : résumé, auteurs, narrateurs, durée, chapitres | Choisir en connaissance de cause | P0 | À vérifier — catalogue |
| Parcours par thèmes, durée, auteur, série et ambiance | Explorer selon son besoin | P0 | Proposé |
| Collections et sélections éditoriales | Structurer le catalogue | P1 | Proposé |
| Nouveautés et tendances basées sur des données fiables | Repérer les nouveautés | P1 | Conditionnel |
| Recherche tolérante aux fautes et filtres | Retrouver un contenu | P1 | Proposé |
| Recherche dans les transcriptions | Retrouver une idée entendue | P2 | Planifié — #509 |
| Préférences « moins comme ceci » | Contrôler les suggestions | P1 | Proposé |
| Recommandations explicables filtrées par droits | Découvrir sans fausse promesse | P1 | À vérifier — #510, #661 |

### AF-04 — Lecteur immersif

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Lecteur complet avec couverture, titre, auteur et narrateur | Se concentrer sur l'écoute | P0 | À vérifier — #653 |
| Mini-lecteur persistant | Naviguer sans perdre l'écoute | P0 | À vérifier — #653 |
| Progression précise et reprise fiable | Retrouver le bon passage | P0 | À vérifier — #653 |
| Navigation par chapitre | Accéder à une partie du livre | P0 | À vérifier — #653 |
| Vitesse configurable | Adapter le rythme | P0 | Proposé |
| Minuterie de sommeil et arrêt en fin de chapitre | Écoute confortable le soir | P0 | À vérifier dans l'existant |
| Avance/recul configurables | Contrôler la lecture | P0 | À vérifier |
| File d'attente et lecture suivante | Organiser sa session | P1 | Proposé |
| États buffering, hors ligne, droits expirés et erreur | Comprendre les incidents | P0 | À vérifier — #653 |
| Contrôles clavier et assistance | Accessibilité du lecteur | P0 | À vérifier |
| Fondu enchaîné et égalisation | Confort audio | P2 | Conditionnel |
| Transcription synchronisée | Relier écoute et texte | P2 | Planifié — #509 |
| Signets de position et marqueurs personnels | Revenir à un passage | P1 | À vérifier — #516–#517 |

### AF-05 — Bibliothèque personnelle

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Livres sauvegardés et favoris | Conserver ses découvertes | P0 | À vérifier — #653 |
| En cours, à reprendre et terminés | Organiser sa bibliothèque | P0 | À vérifier |
| Historique d'écoute | Retrouver un contenu | P1 | À vérifier backend |
| Tri et filtres personnels | Gérer une bibliothèque croissante | P1 | Proposé |
| Synchronisation multi-appareils | Retrouver ses contenus partout | P1 | Conditionnel aux contrats |
| Import/export de bibliothèque et données | Maîtriser ses données | P1 | Planifié — #484 |
| État des téléchargements | Gérer l'écoute hors ligne | P3 | Planifié — #507 |

### AF-06 — AURA Mind : mémoire personnelle et apprentissage

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Sauvegarder une idée depuis le lecteur | Ne pas perdre une idée | P1 | À vérifier — #516 |
| Notes privées liées à un livre | Conserver sa réflexion | P1 | À vérifier — #517 |
| Passages sauvegardés avec chapitre/position | Retrouver la source | P1 | À vérifier — #516 |
| Carnet chronologique et vue par livre | Retrouver ses notes | P1 | Planifié |
| Recherche dans ses notes | Réutiliser sa mémoire | P1 | Proposé |
| Marquer une idée comme appliquée | Relier savoir et action | P1 | Proposé |
| Parcours d'apprentissage éditorialisés | Progresser par étapes | P1 | À vérifier — #519 |
| Objectifs personnels et bilan hebdomadaire | Visualiser sa progression | P1 | Planifié — #576 |
| Rituels Aurore et Nuit facultatifs | Installer des habitudes choisies | P1 | Planifié — #515 |
| Révision espacée et rappels | Mieux retenir | P2 | Conditionnel — #518 |
| Flashcards et quiz dérivés des notes | Tester sa compréhension | P2 | Conditionnel |
| Export et suppression des notes | Contrôler sa mémoire | P1 | Planifié — #484 |
| Cercles de partage de notes | Apprendre à plusieurs | Différé | Différé |

### AF-07 — Assistant IA et intelligence

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Questions/réponses sur un livre avec références | Comprendre sans réponse inventée | P2 | Conditionnel — #578 |
| Résumé d'un chapitre ou passage | Réviser plus vite | P2 | Conditionnel |
| Explication de concepts et vocabulaire | Clarifier les idées | P2 | Conditionnel |
| Transformer une note en plan d'action | Passer à l'exécution | P2 | Proposé |
| Suggestions de révision à partir des notes | Consolider la mémoire | P2 | Conditionnel |
| Recherche sémantique dans les contenus autorisés | Chercher par idée | P2 | Conditionnel |
| Recommandations adaptatives | Améliorer la pertinence | P2 | Conditionnel |
| Contrôle des coûts, quotas et latence IA | Protéger la viabilité | P2 | Obligatoire avant lancement |

**Garde-fous IA :** réponses ancrées dans des contenus autorisés, références vérifiables, incertitude explicite, aucune citation inventée, confidentialité des notes, consentement distinct pour tout usage secondaire, coûts mesurés. L'assistant ne contourne jamais les droits d'accès.

### AF-08 — Hors ligne, réseau et appareils

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Téléchargement autorisé avec quota et expiration | Écouter sans réseau | P3 | Planifié — #507 |
| Révocation des appareils hors ligne | Protéger les droits | P3 | Dépend des entitlements |
| Synchronisation de progression | Continuer sur un autre appareil | P1 | Planifié — #506 |
| Résolution explicite des conflits | Éviter de perdre sa position | P1 | Backend à vérifier |
| Mode économie de données | Écouter sur réseau limité | P2 | Proposé — #524 |
| Qualités audio adaptées au réseau | Réduire coupures et consommation | P2 | Planifié — #492–#497 |
| Téléchargement Wi-Fi uniquement | Maîtriser sa consommation | P3 | Proposé |
| PWA installable et reprise après interruption | Expérience proche d'une app | P2 | À vérifier |
| Synchronisation hors ligne des notes | Continuer à capturer ses idées | P3 | Conditionnel |

### AF-09 — Confiance, confidentialité et sécurité

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Décision d'accès serveur et contrôle des droits | Lire uniquement ce qui est autorisé | P0 | Socle backend |
| Sessions et appareils gérables | Contrôler son compte | P1 | À vérifier |
| Page « Mes données » | Comprendre les données conservées | P1 | Planifié — #521 |
| Export et suppression du compte/données | Contrôler ses données | P1 | Planifié — #484, #521 |
| Politique de conservation documentée | Limiter la conservation | P1 | À vérifier |
| Mesure d'audience sans pisteurs tiers | Préserver la confidentialité | P1 | Planifié — #521 |
| Audit des actions sensibles | Rendre les opérations explicables | P0 | Socle backend |
| Droits territoriaux et fenêtres de licence | Respecter les contrats éditeurs | P0 | Socle backend Lot 2 |
| Signalement de contenu ou d'avis | Traiter les abus et erreurs | P2 | Proposé |

### AF-10 — Éditorial, catalogue et administration

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Gestion œuvres, éditions, pistes, chapitres et contributeurs | Catalogue structuré | P0 | Socle backend à vérifier |
| Import de métadonnées avec provenance | Réduire les erreurs de saisie | P1 | À vérifier — document 12 |
| Validation éditoriale avant publication | Éviter les contenus incomplets | P1 | Proposé |
| Gestion des droits, territoires et périodes | Publier légalement | P0 | Socle backend Lot 2 |
| Vitrine configurable : étagères et visibilité | Piloter la découverte | P1 | Issue existante — #487 |
| Programmation éditoriale Aurore | Renouveler l'accueil | P1 | #515 |
| Modération des avis | Maintenir la qualité | P2 | #512 |
| Suivi imports, erreurs et jobs médias | Exploiter le catalogue | P1 | À vérifier |
| Historique et audit éditorial | Traçabilité | P0 | Socle backend |
| Tableau de bord éditorial et qualité | Décider avec des données fiables | P2 | Proposé |

### AF-11 — Abonnements, paiement et monétisation

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Présentation transparente des offres et droits | Comprendre ce qui est inclus | P1 | Planifié — #568, #572 |
| Checkout et confirmation serveur | Payer sans faux succès | P3 | Lot commercial — #579–#584 |
| Renouvellement, expiration et annulation | Maîtriser son abonnement | P3 | Lot commercial |
| Historique de facturation et reçus | Retrouver ses paiements | P3 | Conditionnel |
| Gestion des échecs de paiement | Comprendre une interruption | P3 | Conditionnel |
| Quotas et droits calculés côté serveur | Éviter les divergences | P0 | Socle métier |
| Promotions et parrainage | Acquisition | Différé | Différé |
| Offre familiale/collective | Élargir l'usage | Différé | Décision commerciale requise |

Ne pas annoncer une fonction comme incluse dans une offre tant que prix, quota, droit et confirmation de paiement ne sont pas configurés et testés côté serveur. L'ouverture commerciale reste soumise aux validations juridiques, fiscales et opérationnelles.

### AF-12 — Notifications, fidélisation et partage

| Fonctionnalité | Valeur | Priorité | Suivi |
|---|---|---:|---|
| Rappels configurables de reprise ou révision | Revenir au bon moment | P2 | Conditionnel |
| Notifications de nouveaux contenus pertinents | Découvrir sans bruit | P2 | Proposé |
| Résumé hebdomadaire personnel | Voir sa progression | P2 | Proposé |
| Partage de livres et collections | Faire découvrir AURA | P2 | Planifié — #575 |
| Extraits audio partageables sous limites | Partager une découverte | P2 | Planifié — #522 |
| Liens révocables et pages de destination | Partager sans exposer les médias | P2 | Planifié |
| Avis histoire/narration | Aider au choix | P2 | Planifié — #512 |
| Badges, séries et défis | Gamification | Différé | Différé |
| Réseau social et cercles publics | Social avancé | Différé | Différé |

## 5. Ce qui ne doit pas être construit maintenant

- Assistant IA généraliste avant la validation d'AURA Mind.
- Moteur de recommandations ML avant d'avoir assez de données fiables.
- Réseau social, messagerie et commentaires libres.
- Gamification complexe, classements et séries punitives.
- Applications natives multi-plateformes avant la stabilisation du parcours web.
- Effets audio décoratifs lourds sans bénéfice utilisateur démontré.
- Abonnement familial, parrainage et marketplace avant validation du modèle commercial.
- Tableaux de bord détaillés sans décision produit qu'ils permettent de prendre.

## 6. Principes non négociables

1. **Pas de duplication :** rechercher le code, les tests, les ADR et les issues avant de créer un chantier.
2. **Pas de fausse livraison :** issue fermée ≠ fonctionnalité validée.
3. **Pas de contournement des droits :** tout accès média est autorisé par le backend Audiobooks.
4. **Pas d'accès direct du navigateur au stockage objet :** utiliser les API métier et la frontière StoragePort.
5. **Pas de confusion Vault/Audiobooks :** ne pas modifier web/ (Vault) pour livrer Audiobooks.
6. **Pas d'architecture inventée :** respecter les ADR ; toute décision structurante passe par un ADR.
7. **Confidentialité par défaut :** notes, idées, historique et préférences sont privés.
8. **Pas de dark patterns :** aucune fausse urgence, inscription forcée ou notification culpabilisante.
9. **Accessibilité et performance :** mobile-first, WCAG AA, états d'erreur explicites et animations maîtrisées.
10. **Mesurer l'utilité :** suivre activation, reprise, sauvegarde et réutilisation de Mind sans confondre temps d'écoute et apprentissage.

## 7. Règle de création et de mise à jour des issues

Créer une issue dédiée seulement si :
- la fonctionnalité n'est pas déjà implémentée ou suivie ;
- le besoin utilisateur et le résultat attendu sont explicites ;
- dépendances, droits, données et critères d'acceptation sont définis ;
- le périmètre peut être livré et testé indépendamment.

Utiliser un EPIC pour un domaine produit cohérent, une issue fonctionnelle pour un résultat utilisateur vérifiable et des sous-tâches techniques uniquement lorsqu'elles permettent un travail parallèle réel.

Chaque issue doit mentionner l'identifiant AF, les dépendances et le statut de maturité. **Ne pas créer une issue par ligne du catalogue.**

## 8. Sources de vérité

- [Dossier de conception Audiobooks](README.md)
- [Guide d'implémentation des agents](12-agent-implementation-guide.md)
- [Modèle de domaine](02-domain-model.md)
- [Invariants](03-invariants.md)
- [Plan de livraison et risques](08-delivery-plan-and-risks.md)
- [Revue de conception et décisions](09-design-review-and-decisions.md)
- [Implémentation Lot 1](10-lot1-implementation.md)
- [Implémentation Lot 2](11-lot2-implementation.md)
- [Métadonnées et ingestion](12-metadata-and-ingestion.md)
- [Transcription, recherche et accessibilité](14-transcription-and-search.md)
- [EPIC UX-01 à UX-05](https://github.com/digitaleflex/aura-storage/issues/650)

**Règle de mise à jour :** réviser ce catalogue lorsqu'une issue est créée, qu'une décision change, qu'une fonctionnalité est réellement livrée ou qu'un écart code/documentation est découvert.
