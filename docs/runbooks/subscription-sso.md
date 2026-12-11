# Runbook — SSO unique et abonnement unique (portail ↔ audiobook)

**Périmètre :** portail public (`api/`, `PUBLIC_DOMAIN`) et service audiobook
(`audiobook/`, `AUDIOBOOK_DOMAIN`). Aucun cookie n'est partagé entre les deux
origines : la connexion passe par un code à usage unique échangé serveur à
serveur, et l'abonnement payé est livré au portail par l'outbox de l'audiobook.

**Références :** [ENVIRONMENT-CONFIGURATION.md](../ENVIRONMENT-CONFIGURATION.md),
[DECISION-PREMIUM-BILLING.md](../DECISION-PREMIUM-BILLING.md),
[PUBLIC-PORTAL.md](../PUBLIC-PORTAL.md), [audiobook/README.md](../audiobook/README.md).

Ce runbook décrit une procédure. Il ne prouve pas qu'elle a été exécutée : la
revue juridique et l'intégration fiscale restent ouvertes.

## 1. Générer les secrets

```bash
openssl rand -hex 32   # AURA_SSO_SECRET
openssl rand -hex 32   # AURA_SUBSCRIPTION_SYNC_SECRET
```

Deux valeurs **distinctes**, jamais réutilisées ailleurs. Les stocker dans le
`.env` local (mode 600) ou le gestionnaire de secrets du déploiement. Ne jamais
les committer ni les logger ; les codes SSO eux-mêmes ne doivent pas apparaître
dans les logs.

## 2. Variables à poser sur chaque service

Toutes les valeurs sensibles sont décrites dans
[ENVIRONMENT-CONFIGURATION.md](../ENVIRONMENT-CONFIGURATION.md).

### Portail API (`api`, `docker-compose.yml`)

| Variable | Valeur |
|---|---|
| `AURA_SSO_SECRET` | le secret SSO généré |
| `AURA_SSO_CLIENTS` | `audiobook=https://<AUDIOBOOK_DOMAIN>/api/v1/auth/sso/callback` |
| `AURA_SSO_SKEW` | optionnel, défaut `300` s |
| `AURA_SUBSCRIPTION_SYNC_SECRET` | le secret de synchronisation généré |
| `AURA_SUBSCRIPTION_SYNC_SKEW` | optionnel, défaut `300` s |
| `AUDIOBOOK_DOMAIN` | hôte du service audiobook |
| `AURA_PUBLIC_SUBSCRIPTION_URL` | optionnel ; vide ⇒ `https://<AUDIOBOOK_DOMAIN>/abonnement` |
| `PUBLIC_DOMAIN` | déjà requis par le portail |

### Service audiobook (`audiobook-api`, `docker-compose.audiobook.yml`)

| Variable | Valeur |
|---|---|
| `AUDIOBOOK_PUBLIC_BASE_URL` | `https://<AUDIOBOOK_DOMAIN>` (indispensable : l'URI de retour SSO en est dérivée) |
| `AURA_PUBLIC_URL` | `https://<PUBLIC_DOMAIN>` |
| `AURA_SSO_SECRET` | **la même valeur** que sur le portail |
| `AURA_SUBSCRIPTION_SYNC_SECRET` | **la même valeur** que sur le portail |
| `AURA_API_BASE_URL` | URL interne de l'API (défaut Compose `http://api:8000`) |
| `KKIAPAY_*` | clés du prestataire, `KKIAPAY_SANDBOX=1` tant que le compte marchand n'est pas validé |

Points d'attention :

- l'URI `redirect_uri` envoyée par l'audiobook est
  `<AUDIOBOOK_PUBLIC_BASE_URL>/api/v1/auth/sso/callback` ; elle doit être
  **identique octet pour octet** à l'entrée de `AURA_SSO_CLIENTS`, sinon
  `/connexion/sso` répond `400 unknown client` ;
- `AURA_SSO_SECRET` et `AURA_SUBSCRIPTION_SYNC_SECRET` doivent chacun être
  identiques des deux côtés, et différents l'un de l'autre ;
- les fichiers Compose du dépôt transmettent déjà `AURA_SSO_*` au portail et
  `AURA_PUBLIC_URL` / `AURA_SSO_SECRET` à l'audiobook. À ce jour ils **ne
  transmettent pas `AURA_SUBSCRIPTION_SYNC_SECRET`** : l'ajouter à l'environnement
  des deux conteneurs (ou à une surcharge locale) avant de compter sur le worker ;
- les deux hôtes doivent être synchronisés (NTP) : au-delà de la fenêtre de skew,
  toute signature est refusée (`401`).

## 3. Ordre de déploiement

1. **Sauvegarder la base** (les migrations sont additives, mais une sauvegarde
   reste requise avant tout déploiement).
2. **API du portail d'abord** : elle applique ses migrations au démarrage et
   expose `/connexion/sso`, `POST /api/v1/internal/sso/token` et le miroir
   d'abonnement clé par `user_id`. Démarrer avec toutes les variables du §2.
3. **Service audiobook ensuite** : migration `0011_listener_aura_user.sql`,
   routes SSO et worker outbox. Le worker ne démarre que si `AURA_API_BASE_URL`
   et `AURA_SUBSCRIPTION_SYNC_SECRET` sont non vides.
4. Ne pas inverser l'ordre : l'audiobook appelle des endpoints qui n'existent
   qu'après le déploiement de l'API.

## 4. Backfill des abonnements existants

Depuis la racine du dépôt, avec l'environnement du service audiobook chargé
(`AUDIOBOOK_DSN`, `AUDIOBOOK_SCHEMA`) et ses dépendances Python installées :

```bash
python scripts/reconcile_subscriptions.py            # dry-run (défaut)
python scripts/reconcile_subscriptions.py --apply    # enfile les événements
```

Le script affiche `{total, enqueued, skipped, without_account}` :

- `skipped` : un événement vivant existe déjà (`event_id` =
  `{subscription_id}:{epoch(period_end)}` ou même couple
  `subscription_id`/`period_end`) ; le relancer est sans effet de bord ;
- `without_account` : l'auditeur n'a pas d'`aura_user_id`. L'événement n'est
  **pas** enfilé et aucun rapprochement par e-mail n'est fait : l'utilisateur
  doit se connecter une fois via SSO, puis relancer le backfill.

## 5. Vérifications de bout en bout

Les schémas indiqués sont ceux par défaut (`public` pour le portail,
`audiobook` pour le service). Adapter au déploiement réel.

### 5.1 Connexion SSO

1. Ouvrir `https://<AUDIOBOOK_DOMAIN>/abonnement`.
2. Cliquer sur « Se connecter avec AURA » → redirection vers le portail.
3. Si le visiteur n'est pas déjà connecté, s'identifier via Google, puis revenir
   à l'audiobook : la session locale est créée.
4. Vérifier le rattachement du compte :

   ```sql
   SELECT id, email, aura_user_id, updated_at
   FROM audiobook.listeners
   WHERE aura_user_id IS NOT NULL
   ORDER BY updated_at DESC LIMIT 5;
   ```

5. Vérifier qu'un code est à usage unique : rouvrir l'URL de retour déjà
   consommée doit répondre `401 invalid code`, jamais créer une session.

### 5.2 Paiement sandbox

Avec `KKIAPAY_SANDBOX=1`, finaliser un paiement sur `/abonnement` :

```sql
SELECT id, status, plan_code, current_period_end
FROM audiobook.subscriptions ORDER BY created_at DESC LIMIT 3;

SELECT id, event_type, status, attempts, last_error
FROM audiobook.outbox_events ORDER BY id DESC LIMIT 5;
```

L'événement `subscription.activated` doit passer de `pending` à `processed`
(intervalle du worker : 15 s).

### 5.3 Portail `/profil#abonnement`

Se connecter sur le portail avec **le même compte Google**, puis ouvrir
`https://<PUBLIC_DOMAIN>/profil#abonnement`. Le plan affiché doit correspondre à
l'abonnement actif. Côté base :

```sql
SELECT user_id, email, plan_code, status, period_end, event_id, updated_at
FROM subscription_entitlements ORDER BY updated_at DESC LIMIT 5;
```

### 5.4 Coupure réseau du worker et rejeu

1. Couper l'accès au portail, par exemple `docker compose stop api` (ou bloquer
   le réseau du conteneur audiobook vers l'API).
2. Provoquer un événement (paiement sandbox ou backfill `--apply`).
3. Observer la rétention :

   ```sql
   SELECT id, status, attempts, available_at, last_error
   FROM audiobook.outbox_events ORDER BY id DESC LIMIT 5;
   ```

   L'événement reste `pending` avec un `attempts` croissant et un
   `last_error` non nul.
4. Redémarrer le portail (`docker compose start api`).
5. Après l'intervalle et le backoff, l'événement passe `processed` : rien n'a été
   perdu.

### 5.5 Dead-letter

Le worker plafonne à 8 tentatives puis met l'événement en `dead_letter`. Pour
l'obtenir, laisser le portail injoignable assez longtemps (backoff
`10 s × 2^attempts`) :

```sql
SELECT id, event_type, attempts, last_error
FROM audiobook.outbox_events WHERE status = 'dead_letter';
```

Après correction de la cause, rejouer :

```sql
UPDATE audiobook.outbox_events
SET status = 'pending', attempts = 0, available_at = now()
WHERE id = <id>;
```

Le worker reprend l'événement au prochain passage. Un abonnement dont
l'auditeur n'a pas d'`aura_user_id` échoue en `400` (le portail exige
`aura_user_id`) et finit en dead-letter : corriger en faisant une connexion SSO,
puis relancer le backfill.

## 6. Rollback

- **Arrêter le worker :** retirer `AURA_SUBSCRIPTION_SYNC_SECRET` de
  l'environnement de l'audiobook et redémarrer `audiobook-api` (le worker n'est
  démarré que si ce secret est présent), ou arrêter le service.
- **Aucune perte :** les événements restent dans `outbox_events` ; redémarrer le
  worker les reprend (éventuellement après rejeu des dead-letters, §5.5).
- **Portail :** il conserve le dernier droit connu. `_effective_public_plan`
  ne l'applique que tant que `period_end > now()` : le compte repasse donc en
  gratuit **naturellement à `period_end`**, sans événement supplémentaire. Une
  promotion manuelle `premium` n'est jamais rétrogradée.
- **SSO :** peut être désactivé indépendamment en vidant `AURA_SSO_SECRET` sur
  les deux services (`503`) ; les sessions déjà ouvertes restent valides
  jusqu'à leur expiration.
- Les migrations sont additives : aucun rollback de schéma n'est nécessaire.

## 7. Surveillance

- **Dead-letter (alerte si > 0) :**

  ```sql
  SELECT count(*) FROM audiobook.outbox_events WHERE status = 'dead_letter';
  ```

- **Vue d'ensemble de la file :**

  ```sql
  SELECT status, count(*) FROM audiobook.outbox_events GROUP BY status;
  ```

- **Retard de livraison :**

  ```sql
  SELECT min(available_at) AS plus_ancien, max(attempts) AS tentatives_max
  FROM audiobook.outbox_events WHERE status = 'pending';
  ```

- **Logs à surveiller :** `outbox event <id> delivery failed`,
  `outbox event <id> has no AURA user id`, `subscription sync batch failed`
  côté audiobook ; `401` sur les routes `/api/v1/internal/*` (signature ou
  horloge), `400 unknown client` sur `/connexion/sso` côté portail.

## 8. Dépannage rapide

| Symptôme | Cause probable | Action |
|---|---|---|
| `400 unknown client` sur `/connexion/sso` | `AURA_SSO_CLIENTS` ≠ `AUDIOBOOK_PUBLIC_BASE_URL + /api/v1/auth/sso/callback` | aligner les deux valeurs |
| `401 invalid signature` | secrets différents entre services, ou horloges décalées | vérifier les secrets et NTP |
| `503 sso disabled` | `AURA_SSO_SECRET` vide (portail), ou `AURA_PUBLIC_URL`/`AURA_SSO_SECRET` vides (audiobook) | renseigner les variables |
| Le worker ne démarre pas | `AURA_API_BASE_URL` ou `AURA_SUBSCRIPTION_SYNC_SECRET` vide | compléter l'environnement |
| Événement bloqué en `pending` | portail injoignable, signature invalide, backoff en cours | consulter `last_error`, §5.4 |
| `/profil` affiche gratuit alors que payé | événement non livré, mauvais compte (`user_id`), ou `period_end` dépassé | vérifier outbox puis entitlement |
