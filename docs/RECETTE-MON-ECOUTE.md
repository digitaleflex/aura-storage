# Recette « Mon écoute » (lot 1)

Checklist de validation de la page `/profil` telle que livrée par le lot 1
(#436 à #448). Les éléments automatisables sont listés avec leur commande ; les
points visuels et lecteur d'écran restent une revue humaine.

## 1. Pré-requis navigateur

```bash
cd web
npm ci
npx playwright install --with-deps chromium
```

Sans dépendances système (ex. conteneur sans droits root), Playwright échoue sur
`libatk-1.0.so.0` : lancer la recette sur un poste ou une CI avec navigateur.

## 2. Automatisé (CI / poste navigateur)

```bash
# Tabs accessibles, flèches/Home/End, mémorisation dans l'URL, tendances repliées en mobile
npx playwright test e2e/mon-ecoute-tabs.spec.ts --reporter=line

# Sidebar de sections : colonne collante desktop, ruban mobile, liens profonds
# vers les onglets, état courant (aria-current) et scan axe
npx playwright test e2e/profile-sidebar.spec.ts --reporter=line

# Calendrier : ouverture sur la semaine en cours, infobulle au clic
npx playwright test e2e/mon-ecoute-calendar.spec.ts --reporter=line
# Accessibilité (axe) Mon écoute — 1440 px / 390 px
npx playwright test e2e/mon-ecoute-a11y.spec.ts --reporter=line

# Non-régression portail + dashboard (SQLite)
cd ..
AURA_API_ADMIN_PASSWORD=x AURA_DATABASE_URL=sqlite:////tmp/recette.db \
AURA_S3_ACCESS_KEY=x AURA_S3_SECRET_KEY=x AURA_S3_ENDPOINT=http://localhost:9000 \
.venv/bin/python -m pytest tests/test_public_portal.py tests/test_listen_dashboard.py -q

# Qualité (ruff/mypy/complexité)
.venv/bin/python scripts/check_quality_ratchet.py
```

## 3. Axe / accessibilité

1. Se connecter au portail (compte de test) puis ouvrir `/profil`.
2. Lancer axe (extension navigateur ou `@axe-core/playwright`) aux largeurs
   **1440 px** et **390 px** : aucune violation.
3. Parcours clavier seul :
   - sidebar « Sections » (desktop) ou bottom bar + « Plus » (mobile) puis
     onglets de la bibliothèque : `Tab`, flèches gauche/droite, `Début`/`Fin` ;
     un seul `aria-current` par groupe ;
   - puces d'objectif : flèches dans le `radiogroup`, puis « Enregistrer » ;
   - listes : boutons ↑/↓, renommage, suppression ;
   - calendrier : la région défilante est focusable et défile au clavier ;
   - `Échap` ferme les `<details>` ouverts si nécessaire.
4. Lecteur d'écran (NVDA ou VoiceOver) : vérifier le nom et l'état des onglets
   (« En cours, 3 livres »), le compteur, l'anneau
   (« 1 h 24 écoutées sur un objectif de 2 h, 70 % ») et l'annonce de position
   dans les listes.

## 4. Mobile (360, 390, 430 px, tactile)

- [ ] Aucune barre de défilement horizontale de la page.
- [ ] Une seule barre de navigation, **fixe en bas** (elle remplace la barre
      globale du portail sur cette page) : 5 sections à portée de pouce + « Plus ».
- [ ] La section courante est surlignée dans la barre du bas.
- [ ] « Plus » ouvre une feuille au-dessus de la barre : 5 raccourcis
      `#panel-*`, liens Accueil / Bibliothèque ; fermeture par un raccourci, le
      fond assombri ou `Échap`.
- [ ] Un raccourci de la feuille ouvre bien l'onglet correspondant.
- [ ] Les 5 onglets de « Ma bibliothèque » sont visibles sans défilement, sans
      onglet coupé.
- [ ] Calendrier ouvert sur la semaine en cours ; défilement horizontal **dans**
      son conteneur uniquement ; indice « ← Faites glisser pour remonter le temps. ».
- [ ] « Voir mes tendances » replié par défaut.
- [ ] Carte « Reprendre l'écoute » : jaquette à gauche / texte à droite sur
      desktop et tablette, empilée sous 640 px, boutons pleine largeur.
- [ ] Barre de navigation du bas ne masquant aucun contenu (safe-area).
- [ ] Test sur téléphone réel : iOS Safari + Android Chrome.

## 5. Visuels de référence

Captures à produire et archiver (plein / vide) :

| État | Écran |
|---|---|
| Compte neuf | `/profil` : aucun livre, objectif absent, calendrier vide |
| Compte actif | reprise, En cours (3+), objectif 2 h, série, tendances ouvertes |
| Terminés | onglet Terminés avec un livre |
| Favoris | grille 2 colonnes mobile / 4 desktop |
| Marque-pages | note longue, note avec `<script>` affiché en texte |
| Listes | carte dépliée avec ↑/↓ |
| Mobile | 390 px : onglets, objectif, calendrier, tendances repliées |
| Sidebar | 1440 px : colonne collante, section + onglet courants surlignés |

## 6. Performance

Avec un an d'événements (≈ 52 000), l'agrégat lit les événements groupés par
heure UTC en une requête et rend la page en ~300 ms sur la machine de
développement (11 requêtes SQL bornées, pas de N+1). Reproductible en insérant
52 000 lignes dans `listen_events` puis en appelant
`listen_dashboard(repo, user_id=..., now=...)`.

## 7. Écarts assumés avec la maquette

- Le menu « ⋯ » des lignes En cours est remplacé par des boutons texte
  visibles (Terminer / Recommencer / Retirer) : mêmes actions, sans JavaScript.
- La sous-navigation horizontale est remplacée par une sidebar de sections sur
  desktop (colonne collante, raccourcis vers les 5 onglets) et par une bottom
  bar dédiée sur mobile/tablette (5 sections + feuille « Plus »), qui prend la
  place de la barre globale du portail sur cette page. Sans JavaScript, tous
  les liens restent de simples ancres et la feuille est un `<details>` natif :
  `#panel-en-cours` et les liens profonds fonctionnent quand même (les
  panneaux sont alors empilés).
- La « file du lecteur » de « Tout écouter » est ordonnée à l'ouverture du
  catalogue (`/?liste=`) ; l'enchaînement automatique de livre en livre reste
  à valider.
- Les captures et le test lecteur d'écran de #448 restent à cocher sur un hôte
  avec navigateur.
- Le hero « Reprendre » (accueil / catalogue) et la carte du profil partageaient
  les classes `.resume-*`, donc leurs grilles se surchargeaient dans les deux
  sens. Les règles sont maintenant scopées (`.home-resume` / `.profile-resume`),
  avec une mise en page empilée du hero sous 640 px.
