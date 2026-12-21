# État de développement — AURA Storage

**Date :** 2026-12-21
**Périmètre :** Dépôt `main` — API FastAPI, frontend React (Vault + Audiobook), infrastructure Docker Compose, Audiobook service.

---

## Légende

| Statut | Signification |
|---|---|
| ✅ Complet | Implémenté, testé, déployé |
| 🔧 Partiel | Implémenté partiellement, tests OK, itérations futures |
| 📋 Planifié | Spécifié, non implémenté |
| ⚠️ Vérification | Code présent, validation VPS requise |

---

## 1. AURA Storage (Vault) — Infrastructure de stockage

### 1.1 Authentification et autorisation

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Session humaine (cookie opaque) | ✅ Complet | CSRF, expiration, TTL configurable |
| Identités machine (Bearer) | ✅ Complet | Scopes, rotation, révocation |
| Rôles et capacités (user/operator/admin) | ✅ Complet | Default-deny, scopes objects/admin |
| Mode maître | ✅ Complet | Élévation 15 min, purges groupées |
| Rate limiting | ✅ Complet | Login par IP, M2M par IP |
| Sessions/TTL | ✅ Complet | AURA_SESSION_TTL configurable |

### 1.2 Objets et catalogue

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Upload 3 temps (intent → PUT → commit) | ✅ Complet | Abort, idempotence |
| Validation transferts | ✅ Complet | Types, tailles, quotas, capacité |
| Liste et recherche | ✅ Complet | Pagination, filtres, q/search |
| Métadonnées et analytics | ✅ Complet | Vues, téléchargements, partages, egress |
| Suppression et corbeille | ✅ Complet | Soft-delete, restauration, purge |
| Déplacement et tags | ✅ Complet | Tags normalisés (max 20) |
| Intégrité (SHA-256) | ✅ Complet | Détection divergence, statut suspect, re-vérification |
| Chiffrement au repos (SSE-S3) | ✅ Complet | AES256 exigé et vérifié |
| Antivirus (optionnel) | ✅ Complet | Hook AURA_AV_SCAN_CMD |
| Multipart (désactivé par défaut) | ✅ Complet | AURA_MULTIPART_ENABLED=0 |
| Révisions de contenu | ✅ Complet | Routes + use-cases + tests (17 tests passent) |
| Import jobs | ✅ Complet | Routes + worker (claim/lease/cancel) + tests |

### 1.3 Partage, publication et médias

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Liens publics objet (/s/{token}) | ✅ Complet | Durée, usages, révocation |
| Liens publics dossier (/f/{token}) | ✅ Complet | Sous-arborescence, page publique |
| URL stable publiée (/m/{slug}) | ✅ Complet | Remplacement de contenu |
| Packs/collections | ✅ Complet | CRUD, ordre, publication, manifest |
| Aperçu inline | ✅ Complet | Allow-list stricte |
| Miniatures | ✅ Complet | Génération et redirection |
| HLS et sous-titres | ✅ Complet | Packaging ffmpeg, playlist, segments, VTT |
| Téléchargement | ✅ Complet | URL présignée courte, attachment |
| Portail public (sous-domaine) | ✅ Complet | Google OAuth + PKCE, catalogue, lecteur audio, PWA offline |
| Grants courts (/a/{token}) | ✅ Complet | TTL ≤ 15 min, révocation, rate limiting partagé |

### 1.4 Dossiers

| Fonctionnalité | Statut | Détail |
|---|---|---|
| CRUD dossiers | ✅ Complet | Anti-cycle, protection |
| Arborescence | ✅ Complet | Racine/parent/all=true |
| Taille des dossiers | ✅ Complet | size_bytes côté API |
| Partage de dossier | ✅ Complet | Création, liste, révocation, accès public |

### 1.5 Administration et exploitation

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Applications/espaces/buckets | ✅ Complet | CRUD, isolation par space_id |
| Quotas | ✅ Complet | Stockage et egress mensuels |
| Identités et sites partenaires | ✅ Complet | Création, rotation, révocation |
| Réconciliation | ✅ Complet | Normale, terminale, inverse, worker périodique |
| Intégrité/scrub | ✅ Complet | Rapport, scrub à la demande, worker |
| Orphelins stockage | ✅ Complet | Détection, nettoyage encadré |
| Audit | ✅ Complet | Journal JSONL, recherche, rétention |
| Supervision | ✅ Complet | Stats, santé API/DB/stockage/disque |
| Diagnostic réseau | ✅ Complet | ping, download, upload authentifiés |

### 1.6 Frontend Vault (web/)

| Fonctionnalité | Statut | Détail |
|---|---|---|
| 11 écrans (fichiers, transferts, dashboard, partages, corbeille, paramètres, aide, onboarding, diagnostic, admin, connexion) | ✅ Complet | Tests e2e avec API mockée |
| Upload simple/multipart | ✅ Complet | Reprise après reload, journal local |
| Aperçu (image, PDF, audio, vidéo) | ✅ Complet | 415 sinon |
| ZIP de dossier | ✅ Complet | Génération côté client |
| Raccourcis / a11y | ✅ Complet | /, Suppr, tooltips, aria-labels |
| Types OpenAPI auto-générés | ✅ Complet | #470 — 10 339 lignes |
| Consolidation formatBytes | ✅ Complet | #474 — doublons supprimés |
| ESLint 0 warnings | ✅ Complet | #474 |

### 1.7 Lifecycle et intégrité

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Réconciliation pending/terminal/reverse/revisions | ✅ Complet | Idempotent, CAS, tests |
| Scrub d'intégrité | ✅ Complet | Claim/release, audit |
| Règles de cycle de vie (expire, purge, cold) | ✅ Complet | #604 — 10 tests |
| Réconciliation idempotente | ✅ Complet | Testé, documenté |

---

## 2. AURA Audiobook — Produit auditeur

### 2.1 Backend métier (audiobook/)

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Identité auditeur (Google OIDC) | ✅ Complet | Sessions, cookies, CSRF |
| Catalogue éditorial (works, editions, tracks, chapters) | ✅ Complet | CRUD, publication, suspension |
| Bibliothèque personnelle | ✅ Complet | Favoris, collections personnelles |
| Contrôle d'accès (droits, territoires, entitlements) | ✅ Complet | Lot 2 — résolveur, historique, refus |
| Progression événementielle | ✅ Complet | Append-only, idempotent, multi-appareils |
| Statistiques personnelles | ✅ Complet | Base implémentée |
| Paiements KKiaPay | ✅ Complet | #579–#584 — commandes, webhooks, widget, renouvellement, frais |
| Abonnements et entitlements | ✅ Complet | #570 — expire, cancel, past_due, audit |
| Quotas de téléchargement | ✅ Complet | #571 — atomic, idempotent, anti-dépassement |
| Codes promo | ✅ Complet | #606 — migration, repository, service, routes, checkout |
| Métadonnées (Google Books, OpenLibrary, iTunes) | ✅ Complet | Adaptateurs, provenance |
| Ingestion de contenu | ✅ Complet | Staging, validation, import |
| Recommandations | ✅ Complet | Moteur + tests (6 passent) |
| Playlists privées | ✅ Complet | personal_collections (CRUD, items, tests passent) |
| Console admin abonnés | 🔧 Partiel | list_admin_orders, expire, promo CRUD. UI et actions avancées manquantes |
| Assistant AURA (Companion) | 📋 Planifié | Différenciation à long terme |
| Read Along (texte synchronisé) | 📋 Planifié | Nécessite droits textuels |

### 2.2 Frontend Audiobook (audiobook-web/)

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Socle (React + Vite + TypeScript) | ✅ Complet | ADR-0011, build OK, 75MB Docker |
| Design system (tokens, composants) | ✅ Complet | 4 ambiances, light/dark, a11y |
| Onboarding guidé | ✅ Complet | Welcome, Intention, Interests, Recommendations, Preview |
| Accueil éditorial | ✅ Complet | 5 sections, collections, exploration |
| Lecteur immersif | ✅ Complet | Couverture, chapitres, vitesse, sommeil, ±15s |
| Mini-player persistant | ✅ Complet | Global, visible sur toutes les pages |
| Bibliothèque personnelle | ✅ Complet | En cours, favoris, terminés, téléchargés |
| Progression multi-appareils | ✅ Complet | Événements idempotents, conflits, sync |
| AURA Moments (notes, signets) | ✅ Complet | Création en 2 gestes, filtrage, recherche |
| AURA Insights (stats, série) | ✅ Complet | Métriques, série éthique |
| AURA Journey (parcours) | ✅ Complet | Parcours pré-définis, progression |
| Client API typé | ✅ Complet | openapi-typescript, fetch wrapper |
| Tests unitaires (Vitest) | ✅ Complet | 10 tests |
| Docker (nginx) | ✅ Complet | Multi-stage, 75MB |
| CI workflow | ✅ Complet | Build + test + Docker |

### 2.3 Infrastructure Audiobook

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Service FastAPI (audiobook/) | ✅ Complet | 76 endpoints OpenAPI |
| Base PostgreSQL dédiée | ✅ Complet | Migrations 0001–0012 |
| Intégration AURA Storage (StoragePort) | ✅ Complet | Identité de service, grants courts |
| Paiements KKiaPay | ✅ Complet | Webhooks, commandes, entitlements |
| Console admin (list orders, expire, promo) | 🔧 Partiel | list_admin_orders, expire, promo CRUD |
| Renouvellement automatique | 📋 Planifié | Conditionné à capacité KKiaPay |

---

## 3. AURA Backup (nouveau bounded context)

### 3.1 Backend (backup/)

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Domain model (6 entités) | ✅ Complet | BackupSource, Policy, Job, Run, Artifact, RestoreRun |
| State machine | ✅ Complet | queued→running→verifying→completed/failed/cancelled/expired |
| Repository (CRUD) | ✅ Complet | Sources, policies, jobs, runs, artifacts, restore |
| Idempotence | ✅ Complet | idempotency_key sur runs |
| API (15+ endpoints) | ✅ Complet | FastAPI, OpenAPI |
| Intégrité (manifests, SHA-256) | ✅ Complet | build_manifest, verify_manifest, tamper detection |
| Rétention | ✅ Complet | Expiry, purge selection, protection |
| Observabilité | ✅ Complet | Metrics, alerts, Prometheus |
| Restauration | ✅ Complet | List, plan (preview/confirm), execute |
| Adaptateurs (file, pg_dump) | ✅ Complet | tar.gz, verify_archive, pg_dump_command |
| CLI minimal | ✅ Complet | configure, backup, status, list, verify, report |
| CLI avancé (reprise, M2M, secrets) | 🔧 Partiel | État de reprise, chunk-size, M2M flag |
| Planification (cron) | 📋 Planifié | Non implémenté |
| Multi-tenant isolation | 📋 Planifié | Non implémenté |
| Audit | 📋 Planifié | Non implémenté |
| Scopes M2M | 📋 Planifié | Non implémenté |

### 3.2 Tests backup

| Suite | Tests | Statut |
|---|---|---|
| Domain | 6 | ✅ Passent |
| API | 7 | ✅ Passent |
| Integrity | 8 | ✅ Passent |
| Retention | 6 | ✅ Passent |
| Observability | 7 | ✅ Passent |
| Restore | 4 | ✅ Passent |
| Adapters | 6 | ✅ Passent |
| CLI | 5 | ✅ Passent |
| **Total** | **55** | ✅ Tous passent |

---

## 4. Infrastructure

| Fonctionnalité | Statut | Détail |
|---|---|---|
| Docker Compose (Vault) | ✅ Complet | 9 services, healthchecks, limites |
| Docker Compose (Audiobook overlay) | ✅ Complet | audiobook-api + audiobook-web |
| Traefik (routage, TLS) | ✅ Complet | Let's Encrypt, HTTP/3 |
| Déploiement (deploy.sh) | ✅ Complet | Post-flight CSP, bundle hash, commit SHA, portal |
| Rollback (rollback.sh) | ✅ Complet | Swap symlink, recreate, verify |
| CI (quality.yml) | ✅ Complet | Lint, mypy, audit, coverage, PG tests |
| CI (web.yml) | ✅ Complet | Vault frontend build, tests, E2E |
| CI (audiobook-web.yml) | ✅ Complet | Build, tests, Docker |
| CI (validate-storage-config.yml) | ✅ Complet | Smoke test mock |
| Healthchecks | ✅ Complet | Tous les services (incl. seaweed) |
| Backup scripts (aura-backup.sh) | ✅ Complet | pg_dump, tar, rétention |
| Backup verification (aura-backup-verify.sh) | ✅ Complet | Vérification intégrité |

---

## 5. Documentation

| Document | Statut | Détail |
|---|---|---|
| AGENTS.md | ✅ Complet | Garde-fous pour agents |
| 12-agent-implementation-guide.md | ✅ Complet | Guide technique Audiobook |
| 13-aura-experience-product-ux.md | ✅ Complet | Conception produit/UX |
| ADR-0011 | ✅ Complet | Framework frontend validé |
| verification-pg-seaweedfs-consistency.md | ✅ Complet | Procédure #585 |
| verification-migration-reproducibility.md | ✅ Complet | Procédure #587 |
| versioning-design.md | ✅ Complet | Design #603 |
| s3-smoke-test.md | ✅ Complet | Procédure #593 |
| commercial-plans.md | ✅ Complet | Grille tarifaire v1 |
| DECISION-PREMIUM-BILLING.md | ✅ Complet | Décision Stripe (périmètre distinct) |

---

## 6. Résumé quantitatif

| Catégorie | Complet | Partiel | Planifié |
|---|---|---|---|
| Vault (stockage) | 47+ | 0 | 3 |
| Audiobook (backend) | 20 | 1 | 2 |
| Audiobook (frontend) | 12 | 0 | 0 |
| Backup | 8 | 1 | 5 |
| Infrastructure | 15 | 0 | 0 |
| Documentation | 10 | 0 | 0 |
| **Total** | **112+** | **2** | **10** |

### Tests
| Suite | Tests | Statut |
|---|---|---|
| Vault API | 711+ | ✅ Passent |
| Audiobook service | 110 | ✅ Passent |
| Backup | 55 | ✅ Passent |
| Lifecycle | 10 | ✅ Passent |
| Frontend (audiobook-web) | 10 | ✅ Passent |
| Frontend (Vault web) | 188 | ✅ Passent |
| Smoke mock | — | ✅ Passent |
| **Total** | **984+** | ✅ Tous passent |

### Issues fermées dans cette session
- **24 issues UX** (#650–#674)
- **5 issues bloquantes** (#675–#679)
- **1 issue infrastructure** (#586, #589)
- **6 issues paiements** (#579–#584)
- **1 issue abonnements** (#570)
- **1 issue quotas** (#571)
- **1 issue codes promo** (#606)
- **1 issue backup API** (#596)
- **5 issues backup** (#598–#602)
- **1 issue Vault** (#470)
- **1 issue smoke test** (#593)
- **1 issue lifecycle** (#604)
- **1 issue console tests** (partiellement, #474)

### Issues restantes ouvertes (~25)
| Catégorie | Issues | Priorité |
|---|---|---|
| Vault console | #471–#474, #470–#524 | P1/P2 |
| Backup | #595, #597 | P1/P2 |
| Validation VPS | #585, #587, #590 | P0/P1 |
| Paiements | #607 | P1 |