# AURA Experience — Conception produit et UX

**Version :** 0.1 — proposition de cadrage produit/UX
**Date :** 2026-12-18
**Statut :** **proposition**. Ce document traduit la vision « AURA Experience » en conception exploitable. Il ne valide aucune décision commerciale, juridique ou technique non déjà actée dans les documents de référence.
**Périmètre :** expérience auditeur (web/PWA), service Audiobook, intégration avec AURA Storage. Hors périmètre : refonte de l'infrastructure de stockage, DRM propriétaire, facturation à l'acte.

**Documents de référence :**
- [`README.md`](README.md) — séparation des contextes AURA Storage / Audiobook / portail public.
- [`commercial-plans.md`](commercial-plans.md) — grille tarifaire v1 (seule référence prix).
- [`../DECISION-PREMIUM-BILLING.md`](../DECISION-PREMIUM-BILLING.md) — décision historique Stripe/portail (périmètre distinct, incohérence à trancher).
- [`../ETAT-DES-FONCTIONNALITES.md`](../ETAT-DES-FONCTIONNALITES.md) — état réel implémenté/validé.
- [`../PUBLIC-PORTAL-ROADMAP.md`](../PUBLIC-PORTAL-ROADMAP.md) — dette et gates du portail.
- [`../API-SPECIFICATION.md`](../API-SPECIFICATION.md), [`05-permissions.md`](05-permissions.md), [`07-acceptance-tests.md`](07-acceptance-tests.md).

---

## 1. Décision stratégique

### 1.1 Public cible (à figer avant design détaillé)

| Option | Description | Recommandation |
|---|---|---|
| 1. Grand public | Divertissement, découverte, histoires. | Non retenue seule : trop générique face aux catalogues mondiaux. |
| 2. Apprentissage / développement personnel | Progression, compétences, habitudes. | Non retenue seule : rétrécit le catalogue et l'acquisition. |
| **3. Hybride (recommandé)** | Culture, divertissement, développement personnel, entrepreneuriat, apprentissage professionnel. | **Retenue comme hypothèse de travail.** |

**Positionnement recommandé :** AURA est une bibliothèque audio premium orientée progression. Elle sert autant la découverte plaisir que l'apprentissage, avec une promesse distinctive autour de la continuité d'écoute et de la valeur tirée des livres.

**Promesse produit :**

> **AURA — Votre bibliothèque. Votre rythme. Votre univers.**
> AURA ne se contente pas de donner accès à des livres audio. AURA accompagne l'auditeur dans la découverte, l'écoute et la progression.

**Implication UX :** le ton éditorial, les collections, les recommandations et les indicateurs de progression doivent servir les deux usages (plaisir/apprentissage) sans imposer un registre scolaire.

### 1.2 Objectifs produit

| Objectif | Question de succès | Signal principal |
|---|---|---|
| Attirer | Le visiteur comprend-il la valeur en moins de 30 s ? | Taux d'écoute d'extrait, création de compte. |
| Engager | L'auditeur revient-il naturellement ? | J7/J30, temps d'écoute, livres terminés. |
| Convertir | L'abonnement est-il proposé au bon moment ? | Conversion gratuit → payant, clics offre contextuelle. |
| Fidéliser | L'abonnement reste-t-il utile ? | Renouvellement, churn, téléchargements/écoutes par période. |

---

## 2. Principes de conception

1. **Le lecteur est le produit.** La fiche livre attire ; le lecteur retient.
2. **Valeur avant paywall.** L'utilisateur doit expérimenter la qualité avant de payer.
3. **Pas de fausse IA.** Une fonctionnalité « intelligente » doit utiliser des signaux réels (écoutes, favoris, progression, catalogue) et produire un résultat explicable.
4. **Droits côté serveur.** L'interface masque ou révèle ; l'API Audiobook décide. Aucune capacité premium ne repose sur le frontend ni sur une URL publique contournable.
5. **Continuité multi-appareils.** Reprise, favoris, signets, téléchargements et droits doivent rester cohérents entre web mobile, desktop et PWA.
6. **Calme premium.** Interface sombre élégante, couvertures mises en avant, animations discrètes, aucune publicité ni élément intrusif pendant l'écoute.
7. **Mesure avant expansion.** Chaque phase livre un parcours complet instrumenté avant d'ajouter une nouvelle surface.

---

## 3. Architecture d'expérience (cibles)

### 3.1 Frontières système (à respecter)

| Composant | Responsabilité | Ne doit pas faire |
|---|---|---|
| **AURA Storage** | Objets binaires, checksums, presigned URLs, lifecycle, audit stockage, HLS/segments, quotas stockage. | Comptes auditeurs, catalogue éditorial, droits commerciaux, paiement, recommandations. |
| **Audiobook API** | Identité auditeur, catalogue éditorial, bibliothèque, progression, droits/entitlements, abonnements, paiements, recommandations, analytics produit. | Servir des binaires publics non contrôlés, exposer des secrets de paiement, déléguer la décision d'accès au frontend. |
| **Frontend AURA Experience** (web/PWA) | UX, lecture, découverte, compte, bibliothèque, abonnement. | Décider un droit, calculer un prix, stocker un secret de paiement, appeler directement un média premium sans grant. |
| **Portail public historique** | Prototype existant à migrer. | Recevoir de nouvelles fonctionnalités métier hors migration planifiée. |

### 3.2 Modèle de domaines UX

```text
AURA Experience
├── Discover      (catalogue, recherche, collections, extraits)
├── Player        (lecture, chapitres, vitesse, sommeil, reprise)
├── Library       (favoris, en cours, terminés, téléchargements, playlists)
├── Intelligence  (recommandations, Daily, raisons)
├── Moments       (signets, notes, citations, export)
├── Journey       (parcours d'apprentissage, progression)
├── Companion     (Q&R sur contenus autorisés)
├── Insights      (stats, habitudes, wrapped)
└── Plans         (offres, paiement, droits, renouvellement)
```

Les domaines P0/P1 sont Discover, Player, Library, Plans. Les autres sont incrémentaux et dépendants de signaux/données réels.

### 3.3 Flux d'accès média (cible)

```text
Client -> Audiobook API : demande d'écoute/téléchargement (session auditeur)
Audiobook API : vérifie identité + entitlement + droit titre + quota
Audiobook API -> AURA Storage : demande grant court / URL signée (identité de service)
AURA Storage -> Audiobook API : token/URL courte TTL court
Audiobook API -> Client : grant court (jamais de secret AURA)
Client -> AURA Storage (/a/{token} ou média signé) : lecture/téléchargement
AURA Storage : vérifie token, TTL, scope, révocation, débit
```

**Contraintes :**
- TTL grant ≤ 15 min (décision existante).
- Aucun contenu payant via `/m/{slug}` public non restreint.
- Téléchargement premium = capacité distincte de l'écoute en streaming (selon politique finale).
- Révocation/expiration : effet à la prochaine vérification, pas de cache long.

---

## 4. Navigation et architecture des écrans

### 4.1 Carte de navigation

| Surface | Route (cible) | Accès | Priorité |
|---|---|---|---|
| Accueil / Découverte | `/` | Public + connecté | P0 |
| Recherche / Catalogue | `/catalogue` | Public + connecté | P0 |
| Collection éditoriale | `/collections/{slug}` | Public + connecté | P1 |
| Fiche livre | `/livres/{slug}` | Public + connecté | P0 |
| Lecteur | `/ecoute/{slug}` + mini-player global | Connecté (extrait public possible) | P0 |
| Ma bibliothèque | `/bibliotheque` | Connecté | P0 |
| Favoris / Terminés / Téléchargés | `/bibliotheque?tab=...` | Connecté | P0/P1 |
| Playlists | `/bibliotheque/playlists` | Connecté | P2 |
| AURA Moments | `/moments` | Connecté | P1 |
| AURA Insights | `/activite` | Connecté | P1 |
| Abonnements | `/abonnement` | Public + connecté | P0 |
| Compte / Préférences | `/compte` | Connecté | P0 |
| Onboarding intérêts | `/bienvenue` | Nouveau connecté | P1 |
| AURA Journey | `/parcours` | Connecté | P2 |
| AURA Companion | panneau contextuel lecteur/fiche | Connecté, selon plan | P2 |

### 4.2 Navigation globale

- **Mobile (prioritaire)** : barre basse 5 entrées — Accueil, Catalogue, Lecture (état actif), Bibliothèque, Profil/Activité.
- **Desktop** : barre latérale légère + mini-player persistant en bas.
- **Mini-player global** : visible sur toutes les pages sauf lecteur plein écran ; reprend en 1 geste.
- **Accès rapide** : recherche toujours accessible (`/` clavier ou icône).

### 4.3 Spécifications par écran

#### Accueil (Discover)
- **But :** donner envie en < 30 s.
- **Blocs :** hero éditorial, « Reprendre l'écoute », collections, nouveautés, recommandations (si connecté), catégories.
- **CTA principal visiteur :** écouter un extrait.
- **CTA principal connecté :** reprendre / continuer une collection.
- **États :** non connecté, connecté sans historique, connecté avec historique, hors ligne.
- **Critère :** LCP rapide, couvertures visibles, aucun bloc vide sans alternative.

#### Catalogue / Recherche
- **But :** trouver ou découvrir un livre.
- **Blocs :** recherche, filtres (catégorie, durée, langue, auteur, narrateur, niveau), tri, pagination/chargement progressif.
- **P1 :** filtres « déjà commencé », « non écouté », « inclus dans mon abonnement ».
- **Critère :** recherche utilisable sur mobile, résultats paginés côté serveur.

#### Fiche livre
- **But :** convaincre et lancer l'écoute.
- **Blocs :** couverture, titre, auteur/narrateur, durée, catégorie, description, extrait, chapitres, avis/notes (si activés), livres similaires, droits/accès.
- **CTA :** écouter l'extrait (public), écouter le livre (selon droit), ajouter à la bibliothèque, télécharger (selon droit/quota).
- **Microcopy d'accès :** expliquer clairement pourquoi une action est verrouillée (« Inclus avec Essentiel », « Quota de téléchargements atteint », « Disponible en extrait »).
- **Critère :** aucune ambiguïté entre extrait, streaming complet, téléchargement.

#### Lecteur immersif (Player)
- **But :** expérience d'écoute sans friction.
- **Blocs :** couverture, titre/chapitre, barre de progression, -15/+15, play/pause, vitesse 0,5–3x, chapitres, minuteur sommeil, signet, note (P1), mode focus/sommeil.
- **Comportements :** reprise automatique, sauvegarde progression idempotente, Media Session, écran verrouillé, AirPlay/Bluetooth si supportés.
- **États :** chargement, hors ligne, droit refusé, erreur réseau, fin de chapitre/livre.
- **Critère :** accessible clavier/lecteur d'écran, aucune perte de position sur changement d'appareil.

#### Bibliothèque (Library)
- **But :** retrouver et organiser ses écoutes.
- **Blocs :** En cours, Favoris, Téléchargés, Terminés, Playlists (P2).
- **Actions :** reprendre, retirer favori, marquer terminé, gérer téléchargements.
- **Critère :** chaque item montre progression, durée restante, statut hors ligne.

#### AURA Moments
- **But :** conserver la valeur d'écoute.
- **Blocs :** liste de signets/notes, filtre par livre, recherche dans ses notes, export.
- **Donnée minimale :** livre, chapitre, horodatage, texte note, date création.
- **Critère :** création en 2 gestes depuis le lecteur.

#### AURA Insights
- **But :** rendre la progression visible.
- **Métriques :** temps d'écoute, jours d'écoute, livres terminés, catégories dominantes, série en cours.
- **Règle :** valoriser les progrès réels ; pas de dark patterns de streak culpabilisants.
- **Critère :** métriques calculées depuis événements réels, exportables/supprimables avec le compte.

#### Abonnements (Plans)
- **But :** convertir sans confusion.
- **Blocs :** rappel de la valeur, grille plans, avantages concrets, FAQ, CTA paiement, état abonnement actuel.
- **Règle :** prix issus uniquement de la config serveur versionnée (`commercial_plans.v1`).
- **Critère :** avant paiement, l'utilisateur voit prix, période, devise, renouvellement, accès inclus, limites.

#### Compte
- **But :** gérer session, préférences, confidentialité.
- **Blocs :** profil, appareils/sessions, préférences d'écoute, notifications, données personnelles (export/suppression selon politique), gestion abonnement.

---

## 5. Parcours utilisateurs

### 5.1 Visiteur (anonyme)

| Étape | Action | Système | Résultat |
|---|---|---|---|
| Découverte | Ouvre l'accueil | Catalogue public + collections | Comprend l'offre. |
| Évaluation | Lance un extrait | Extrait autorisé (limité) | Évalue la qualité audio/UX. |
| Intention | Ajoute un favori / veut continuer | Invite création de compte | Compte créé. |
| Conversion | Tente un contenu premium | Paywall contextuel clair | Voit l'offre adaptée. |

### 5.2 Gratuit (connecté, sans abonnement payant actif)

- Peut : créer compte, personnaliser intérêts, écouter extraits, accéder au contenu autorisé par droits/plan Découverte, garder favoris/progression/signets selon matrice validée.
- Voit : CTA d'abonnement contextuels (fin d'extrait, livre premium, quota atteint, reprise multi-appareils avancée si limitée).
- Ne doit pas : accéder au streaming/téléchargement complet quand le droit l'exige.

### 5.3 Premium (abonnement actif)

- Peut : accéder aux contenus inclus, reprendre multi-appareils, télécharger selon quota, utiliser Moments/Insights selon plan.
- Reçoit : rappels de renouvellement, état de quota, fin de période, perte d'accès claire après expiration.
- À l'expiration : droits révoqués côté serveur ; téléchargements hors ligne traités selon politique validée (voir section 6).

### 5.4 Parcours de conversion (règles)

| Déclencheur | Message | Action |
|---|---|---|
| Fin d'extrait | « Continuer avec ce livre » | Ouvrir page plan / checkout. |
| Favori sur livre premium | « Enregistrez et écoutez avec votre abonnement » | Proposer plan minimal éligible. |
| Quota téléchargement atteint | « Vous avez utilisé vos téléchargements ce mois-ci » | Proposer upgrade ou attente reset. |
| Retour J+1/J+7 | « Reprenez votre livre » | Deep link lecteur ; pas de paywall si déjà autorisé. |
| Série terminée | « La suite / un livre similaire » | Recommandation ; paywall seulement si nécessaire. |

Pas de popup bloquant pendant la lecture active.

---

## 6. Matrice des abonnements

### 6.1 Prix (actés — v1)

Source unique : `audiobook/commercial.py` (`commercial-plans.md` v1). Ne pas dupliquer.

| Plan | Prix | Période | Équivalent |
|---|---:|---:|---:|
| Découverte | 0 FCFA | Sans période payante | 0 FCFA |
| Essentiel | 1 500 FCFA | 1 mois | 1 500 FCFA/mois |
| Plus | 8 000 FCFA | 6 mois | ≈ 1 333 FCFA/mois |
| Premium | 15 000 FCFA | 12 mois | 1 250 FCFA/mois |

### 6.2 Matrice des droits v1 (proposition à valider produit)

> **Statut : PROPOSITION.** Les lignes marquées « À VALIDER » doivent être tranchées avant implémentation. Aucun code ne doit interpréter cette table comme un droit actif sans décision enregistrée dans `commercial-plans.md` / config versionnée.

| Capacité | Découverte | Essentiel | Plus | Premium | Note |
|---|---|---|---|---|---|
| Catalogue découverte | Oui | Oui | Oui | Oui | Métadonnées publiques. |
| Extraits audio | Oui | Oui | Oui | Oui | Limite durée serveur. |
| Streaming complet (titres inclus) | Non (À VALIDER) | Oui | Oui | Oui | Soumis aux droits titre/territoire. |
| Téléchargement hors ligne | Non | Oui (quota À VALIDER) | Oui (quota À VALIDER) | Oui (quota À VALIDER) | Quota en **livres complets distincts/période**. |
| Reprise multi-appareils | Oui (À VALIDER) | Oui | Oui | Oui | Signal d'engagement clé. |
| Favoris / bibliothèque | Oui | Oui | Oui | Oui | Faible coût, forte rétention. |
| Signets | Oui (limité À VALIDER) | Oui | Oui | Oui | |
| AURA Moments (notes/export) | Limité (À VALIDER) | Oui | Oui | Oui | |
| Statistiques avancées / Insights | Basique | Basique | Complet | Complet | |
| AURA Daily | Oui | Oui | Oui | Oui | Fonction d'habitude, pas un paywall. |
| Playlists privées | À VALIDER | À VALIDER | Oui | Oui | |
| AURA Companion | Non | Limité (À VALIDER) | Étendu (À VALIDER) | Étendu (À VALIDER) | Coût IA à mesurer. |
| Accès anticipé / collections premium | Non | Selon sélection | Oui (À VALIDER) | Oui (À VALIDER) | Marketing, pas droit structurel. |

### 6.3 Politiques à trancher (bloquantes)

| Politique | Options | Recommandation initiale |
|---|---|---|
| Quota téléchargement | N livres/période | Démarrer petit (ex. 3/10/20) puis mesurer coût egress. **À valider.** |
| Remise à zéro quota | Anniversaire / calendrier / glissant | Anniversaire de période ; **pas de report** au lancement. |
| Téléchargement après expiration | Conserver / bloquer / supprimer | Bloquer la lecture hors ligne à expiration ; supprimer au prochain contrôle de droit. **À valider juridiquement.** |
| Renouvellement | Manuel / auto | Manuel au lancement (déjà acté) ; auto seulement avec capacité KKiaPay confirmée + consentement explicite. |
| Upgrade | Immédiat / prochaine échéance | Immédiat avec prorata simple ou crédit période restante. **À valider.** |
| Downgrade | Immédiat / fin de période | Fin de période (évite retrait brutal). |
| Frais transaction | Inclus / ajoutés | Ne jamais coder de taux fixe ; appliquer la politique KKiaPay confirmée (#584). |
| Définition « catalogue premium » | Tous titres / sélection | Sélection par droits éditeur ; le plan n'override jamais un droit. |

---

## 7. Interactions frontend / Audiobook API / AURA Storage

### 7.1 Contrats d'interaction

| Cas d'usage | Frontend | Audiobook API | AURA Storage |
|---|---|---|---|
| Parcourir catalogue | GET catalogue/collections | Lit catalogue éditorial, applique visibilité | Aucun (sauf couvertures publiques autorisées) |
| Écouter extrait | Demande extrait | Vérifie titre publié + politique extrait | Délivre média/extrait autorisé |
| Écouter livre complet | Demande session lecture | Vérifie session + entitlement + droit titre | Émet grant court / URL signée |
| Télécharger | Demande téléchargement | Vérifie droit + quota + fenêtre | Émet grant court téléchargement |
| Sauver progression | POST événement lecture | Valide idempotence, ordre session, projection | Aucun |
| Payer abonnement | Ouvre checkout | Crée commande figée (prix serveur) | Aucun |
| Confirmer paiement | N/A (callback/webhook) | Vérifie signature/montant/devise, idempotence, active droit | Aucun |
| Révoquer accès | Admin/support action | Révoque entitlement, audit | Révocation grants / refus futur |

### 7.2 Événements produit (analytics)

Événements minimum à instrumenter (sans PII de paiement) :

- `catalog_view`, `book_view`, `preview_started`, `preview_completed`
- `playback_started`, `playback_progress`, `playback_completed`, `chapter_completed`
- `favorite_added`, `bookmark_created`, `note_created`
- `paywall_viewed`, `plan_selected`, `checkout_started`, `checkout_verified`
- `download_requested`, `download_granted`, `download_quota_blocked`
- `recommendation_shown`, `recommendation_clicked`

Règles : identifiant auditeur pseudonymisé côté analytics, rétention documentée, pas d'identifiant publicitaire.

### 7.3 API Audiobook (surfaces à prévoir)

> Noms indicatifs ; les contrats finaux doivent suivre `API-SPECIFICATION.md` et le style du repo.

| Surface | Usage |
|---|---|
| `GET /api/audiobook/catalog` | Liste/recherche paginée. |
| `GET /api/audiobook/books/{slug}` | Fiche livre. |
| `POST /api/audiobook/library/favorites` | Favori. |
| `POST /api/audiobook/playback/events` | Événements append-only. |
| `GET /api/audiobook/me/continue` | Reprise. |
| `POST /api/audiobook/downloads/request` | Demande téléchargement (contrôle quota). |
| `GET /api/audiobook/plans` | Plans depuis config versionnée. |
| `POST /api/audiobook/orders` | Création commande figée. |
| `POST /api/audiobook/payments/kkiapay/verify` | Vérification serveur. |
| `POST /api/audiobook/webhooks/kkiapay` | Webhook idempotent signé/vérifié. |
| `GET /api/audiobook/me/entitlements` | Droits actifs. |

---

## 8. Exigences non fonctionnelles et critères d'acceptation

### 8.1 Sécurité / droits

- [ ] Aucun prix accepté depuis le client pour créer une commande.
- [ ] Aucun droit premium accordé sans transaction vérifiée ou décision admin auditée.
- [ ] Toute décision d'accès média est faite côté Audiobook API.
- [ ] Aucun contenu payant accessible via `/m/{slug}` non autorisé (gate D-08 respecté).
- [ ] Grants courts, vérifiés à chaque usage, non loggés en clair.
- [ ] Webhooks/paiements idempotents, signés/vérifiés, sans PII carte.

### 8.2 Performance / UX

- [ ] Accueil et fiche livre rendent un premier contenu utile sur connexion mobile moyenne.
- [ ] Catalogue paginé côté serveur.
- [ ] Lecteur reprend en un geste depuis la dernière position connue.
- [ ] Sauvegarde progression tolérante au offline (rejeu idempotent).
- [ ] Aucune régression d'accessibilité clavier/lecteur d'écran sur le lecteur.

### 8.3 Observabilité

- [ ] Événements produit tracés avec schéma versionné.
- [ ] Tableau de bord admin : abonnements actifs, conversions, échecs paiement, quota, erreurs lecture.
- [ ] Alertes sur taux d'échec vérification paiement, erreurs grants, 401/403 média anormaux.

### 8.4 Critères d'acceptation globaux (MVP Experience)

1. Un visiteur peut découvrir un livre, écouter un extrait et comprendre l'offre.
2. Un utilisateur connecté peut reprendre un livre sur un autre appareil sans perte de position.
3. Un abonnement payé vérifié débloque uniquement les capacités prévues par la matrice validée.
4. Une expiration/revocation retire l'accès aux capacités payantes sans intervention manuelle dans le frontend.
5. Les métriques de conversion et d'écoute sont disponibles pour la phase suivante.

---

## 9. Roadmap d'implémentation (issues GitHub)

> Estimation indicative : S (< 2 j), M (2-5 j), L (1-2 sem). Dépendances à valider en planning.

### Phase 0 — Cadrage (bloquant)

| ID | Issue proposée | Livrable | Taille | Dépendance |
|---|---|---|---:|---|
| P0-01 | Valider le public cible hybride et la promesse AURA | Décision enregistrée dans ce doc | S | — |
| P0-02 | Finaliser la matrice droits/quotas v1 dans `commercial-plans.md` | Config versionnée + doc | M | P0-01 |
| P0-03 | Trancher incohérence Stripe doc vs KKiaPay implémentation | ADR de périmètre | S | — |
| P0-04 | Définir politique offline post-expiration et renouvellement | Décision juridique/produit | S | P0-02 |

### Phase 1 — Expérience fondamentale (MVP)

| ID | Issue proposée | Critère d'acceptation | Taille | Dépendance |
|---|---|---|---:|---|
| P1-01 | Unifier la navigation portail/Audiobook (shell + routes) | Navigation unique, mini-player global | L | P0-01 |
| P1-02 | Refonte accueil découverte (hero, collections, reprendre) | Accueil mobile/desktop, états vide/hors ligne | M | P1-01 |
| P1-03 | Refonte fiche livre (accès clair, extrait, chapitres) | CTA extrait/écoute/abonnement cohérents | M | P1-01 |
| P1-04 | Lecteur immersif v2 (chapitres, vitesse, sommeil, a11y) | Audit a11y lecteur sans blocage | L | P1-01 |
| P1-05 | Progression multi-appareils fiable (événements idempotents) | Test 2 appareils, pas de régression position | L | Audiobook API |
| P1-06 | Bibliothèque v1 (en cours, favoris, terminés) | Actions persistées et visibles | M | P1-05 |
| P1-07 | Contrôle d'accès média par grants courts | Aucun média premium sans grant valide | L | D-08, P0-02 |
| P1-08 | Instrumentation analytics MVP | Événements catalogue/lecture/paywall émis | M | P1-02..06 |

### Phase 2 — Conversion commerciale

| ID | Issue proposée | Critère d'acceptation | Taille | Dépendance |
|---|---|---|---:|---|
| P2-01 | Page abonnement depuis config serveur | Prix/périodes affichés depuis API | M | P0-02 |
| P2-02 | Checkout KKiaPay avec commande figée | Montant/devise figés serveur, reçu | M | #580/#581 |
| P2-03 | Vérification paiement + activation entitlement | Droit actif après vérification seule | M | #582 |
| P2-04 | Paywalls contextuels (extrait, quota, premium) | Message clair, pas de blocage lecture active | M | P1-03,P2-01 |
| P2-05 | Gestion expiration/renouvellement manuel | État expiré visible, accès retiré | M | P2-03 |
| P2-06 | Tableau admin abonnements/paiements | Filtre, détail, action auditée | L | #607 |

### Phase 3 — Intelligence et habitude

| ID | Issue proposée | Critère d'acceptation | Taille | Dépendance |
|---|---|---|---:|---|
| P3-01 | Recommandations « Pour vous » explicables | Raisons affichées, feature flag | M | P1-08 |
| P3-02 | Collections éditoriales administrables | CRUD collection + ordre + publication | M | P1-02 |
| P3-03 | AURA Daily (objectif + rappel opt-in) | Objectif configurable, notifications opt-in | M | P1-08 |
| P3-04 | AURA Moments v1 (signets + notes) | Création depuis lecteur, liste filtrable | M | P1-04 |
| P3-05 | Insights v1 (temps, séries, terminés) | Métriques depuis événements réels | M | P1-08 |

### Phase 4 — Différenciation

| ID | Issue proposée | Critère d'acceptation | Taille | Dépendance |
|---|---|---|---:|---|
| P4-01 | Playlists privées | CRUD, réordonnancement, lecture | M | P1-06 |
| P4-02 | AURA Journey (parcours) | Parcours éditorial + progression | L | P3-02 |
| P4-03 | AURA Companion (Q&R sourcé) | Réponses limitées aux contenus autorisés, citations | L | P3-04, politique IA |
| P4-04 | Read Along (texte synchronisé) | Uniquement titres avec droits texte | XL | droits/licence |
| P4-05 | Wrapped partageable | Carte récap exportable, sans données sensibles | M | P3-05 |

### Séquencement (vue courte)

```text
Phase 0 (cadrage)
  -> Phase 1 (MVP expérience) -> Phase 2 (conversion)
                        \-> Phase 3 (habitude/intelligence) -> Phase 4 (différenciation)
```

Règle de passage : une phase n'est « terminée » qu'avec tests/preuves exécutées et métriques minimales actives (cf. `PUBLIC-PORTAL-ROADMAP.md`).

---

## 10. Risques et garde-fous

| Risque | Impact | Garde-fou |
|---|---|---|
| Mélange portail/Audiobook/Storage | Dette, failles d'accès | Frontières section 3.1, revues de PR. |
| Paywall mal placé | Frustration/churn | Valeur avant paiement, paywall contextuel. |
| Quotas trop généreux | Coût egress élevé | Démarrer bas, mesurer coût/abonné. |
| IA non sourcée | Confiance détruite | Companion limité aux contenus autorisés, citations, refus hors périmètre. |
| Features avant fondations | Produit instable | Phase 1/2 avant 3/4. |
| Incohérence commerciale | Bugs de facturation | Source prix unique versionnée. |
| Métriques vanité | Mauvaises décisions | Prioriser rétention, complétion, conversion, renouvellement. |

---

## 11. Décisions à enregistrer

- [ ] D-UX-01 : public cible hybride confirmé.
- [ ] D-UX-02 : matrice droits/quotas v1 validée.
- [ ] D-UX-03 : politique offline après expiration.
- [ ] D-UX-04 : politique upgrade/downgrade.
- [ ] D-UX-05 : périmètre KKiaPay vs Stripe acté (un seul actif).
- [ ] D-UX-06 : seuils quotas téléchargement par plan.
- [ ] D-UX-07 : politique Companion (sources autorisées, journalisation, opt-in).
- [ ] D-UX-08 : événements analytics et rétention.

Ce document doit être mis à jour quand une décision passe de « À VALIDER » à « Actée ».
