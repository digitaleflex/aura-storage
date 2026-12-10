# Plans commerciaux et droits d'abonnement (SUB-01 / #568)

**Version :** 0.2
**Date :** 2026-12-10
**Statut :** **grille tarifaire v1 validée et implémentée** (`audiobook/commercial.py`) ; matrice des droits encore ouverte.
**Décideur :** propriétaire du produit (validation du 2026-12-10).
**Issue de référence :** #568, parent #564.

---

## 1. Grille tarifaire officielle (v1)

La grille ci-dessous est la **seule référence tarifaire** du module Audiobook.
Les noms de plans restent provisoires ; les **montants et les périodes** sont la
référence.

| Plan | Période | Prix | Équivalent mensuel |
|---|---:|---:|---:|
| Découverte | gratuit | 0 FCFA | 0 FCFA |
| Essentiel | 1 mois | 1 500 FCFA | 1 500 FCFA |
| Plus | 6 mois | 8 000 FCFA | ≈ 1 333 FCFA |
| Premium | 12 mois | 15 000 FCFA | 1 250 FCFA |

- **Devise :** XOF (FCFA), sans décimale.
- **Stockage :** montants entiers en FCFA côté serveur ; aucun flottant.
- **Proposition écartée :** 7 500 FCFA pour 6 mois. Elle n'est plus une
  hypothèse active et ne doit réapparaître dans aucune issue, configuration,
  maquette ou test. La grille de référence est 1 500 / 8 000 / 15 000.

---

## 2. Source unique de vérité

1. **#568** porte la spécification des plans et de la matrice des droits.
2. L'implémentation charge **une configuration versionnée** (ex.
   `commercial_plans.v1`) côté serveur. Aucun prix n'est dupliqué dans le
   frontend, les tests, la documentation publique ou le tableau de bord du
   prestataire.
3. Chaque issue consomme cette configuration selon sa responsabilité :

| Issue | Responsabilité | Ne doit jamais |
|---|---|---|
| #572 | Afficher les offres et le parcours d'abonnement | Redéfinir un prix |
| #580 | Figer plan, période, montant et devise à la création de commande | Accepter un montant du navigateur |
| #581 | Fournir les paramètres publics au widget | Envoyer un prix modifiable |
| #582 | Rapprocher transaction, commande, montant et devise | Activer un droit sur un montant non conforme |
| #583 | Renouveler manuellement ou automatiquement | Recréer une grille parallèle |
| #584 | Ajouter les frais client au total affiché | Modifier le prix catalogue pour masquer les frais |
| #570 | Accorder et révoquer les droits d'abonnement | Décider seule du prix |
| #571 | Appliquer les quotas de téléchargement | Interpréter le quota comme un nombre de pistes |
| #486 / #483 | Administrer les accès et les changements de plan | Créer un accès payant sans transaction vérifiée |

4. Toute évolution tarifaire crée une **nouvelle version** avec journal de
   changement, date d'effet et communication. Une version publiée ne se modifie
   jamais en place : les commandes en cours restent attachées à la version
   qu'elles ont figée.

---

## 3. Matrice plan × capacité (à compléter)

Les colonnes sont celles demandées par #568. Les valeurs non décidées sont
marquées **À DÉCIDER** : elles ne doivent pas être inventées dans le code.

| Plan | Catalogue | Quota de livres complets / période | Téléchargement hors ligne | Période | Renouvellement | Sièges Famille/Équipe | Tableau de bord |
|---|---|---|---|---|---|---|---|
| Découverte | À DÉCIDER | À DÉCIDER | À DÉCIDER | Gratuit | Sans objet | À DÉCIDER | À DÉCIDER |
| Essentiel | À DÉCIDER | À DÉCIDER | À DÉCIDER | 1 mois | Manuel au lancement | À DÉCIDER | À DÉCIDER |
| Plus | À DÉCIDER | À DÉCIDER | À DÉCIDER | 6 mois | Manuel au lancement | À DÉCIDER | À DÉCIDER |
| Premium | À DÉCIDER | À DÉCIDER | À DÉCIDER | 12 mois | Manuel au lancement | À DÉCIDER | À DÉCIDER |

**Définitions déjà cadrées :**

- Le quota se compte en **livres complets distincts par période**, jamais en
  pistes ni en minutes.
- Les droits éditeur/territoire priment toujours sur les avantages du plan.
- Aucune règle métier ne dépend uniquement du frontend.

---

## 4. Décisions ouvertes (bloquantes pour clore #568)

- [ ] Contenu de chaque plan : catalogue Standard/Premium, extraits gratuits,
      nouveautés, droits de diffusion.
- [ ] Valeur exacte des quotas et avantages par plan.
- [ ] Remise à zéro des quotas : fuseau horaire, date anniversaire ou période
      glissante ; report recommandé : **aucun report au lancement**.
- [ ] Upgrade/downgrade : prorata, effet immédiat ou à la prochaine échéance.
- [ ] Téléchargements hors ligne après expiration : conservation, lecture,
      révocation.
- [ ] Tableau de bord standard vs avancé.
- [ ] Règles des sièges Famille/Équipe, séparées de l'abonnement individuel.
- [ ] Renouvellement automatique : **conditionné** à une confirmation écrite
      d'une capacité récurrente/tokenisée KKiaPay et au consentement explicite
      du client.
- [ ] Frais de transaction : supportés par le client, montant et mode
      d'application à confirmer selon l'offre marchande KKiaPay et le moyen de
      paiement. Ne jamais coder un taux fixe (#584).

---

## 5. Incohérence connue à trancher

`docs/DECISION-PREMIUM-BILLING.md` documente une grille **Stripe en EUR**
(9 € mensuel / 90 € annuel) pour l'ancien portail public. Ce n'est **pas** la
grille KKiaPay en XOF ci-dessus. Les deux documents ne doivent pas être fusionnés
tant que le périmètre de chacun n'a pas été explicitement tranché.

---

## 6. Plan de travail proposé (non implémenté)

| ID | Travail | Dépendances |
|---|---|---|
| SUB-05 | Console d'administration des abonnés et paiements (#607) | #568, #570, #579–#584 ; design system #483/#486 |
| SUB-06 | Codes promo et réductions (#606) | #568, #580, #582 |

**SUB-05 — Console abonnés (#607).** Lister et filtrer les abonnements/commandes, ouvrir
un tiroir de détail (commandes, événements, entitlement), prolonger, suspendre ou
révoquer avec motif et audit. Aucune clé de paiement, aucun numéro de téléphone,
aucun e-mail au-delà du strict nécessaire. L'UI existante #483 concerne l'ancien
portail public, pas les abonnements KKiaPay du module audiobook.

**SUB-06 — Codes promo (#606).** Un code est appliqué exclusivement côté serveur à la
création de commande : jamais de réduction acceptée depuis le navigateur. La
commande fige prix catalogue, réduction et montant final ; la vérification
KKiaPay se fait sur le montant final. Un seul code par commande au lancement, pas
de cumul. Chaque utilisation est traçable et limitée par code et par auditeur.
Un code à 100 % est un cas à décider séparément (droit sans transaction).

---

## 7. Journal des décisions

| Date | Version | Décision |
|---|---|---|
| 2026-12-10 | v1 | Grille officielle 1 500 / 8 000 / 15 000 FCFA ; proposition 7 500 écartée. |
| 2026-12-10 | v1 | Implémentation serveur : catalogue versionné, commandes figées, vérification KKiaPay, webhook idempotent, abonnement et entitlement `plan_catalog`. |
