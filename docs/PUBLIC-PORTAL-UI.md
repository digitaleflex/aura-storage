# Portail public — direction visuelle

Le portail applique la charte **« Nuit & Aurore »**
([référence](design/charte-nuit-aurore/README.md)). Les maquettes cibles sont
[`Portail-Accueil`](design/charte-nuit-aurore/maquettes/Portail-Accueil.html),
[`Portail-Livre`](design/charte-nuit-aurore/maquettes/Portail-Livre.html),
[`Mobile-Accueil`](design/charte-nuit-aurore/maquettes/Mobile-Accueil.html) et
[`Mobile-Lecteur`](design/charte-nuit-aurore/maquettes/Mobile-Lecteur.html).

## Étoile polaire

Une application d'écoute sombre et chaleureuse, dans la lignée des grands
services audio. Les jaquettes portent la couleur, et l'interface reste en
retrait. Il n'y a qu'une couleur d'action : Aurore.

## Périmètre

- Les pages sont rendues par l'API (`api/public_ui.py`, `api/public_book.py`), avec une feuille unique `api/portal_assets/portal.css`.
- Polices et icônes sont servies par le portail lui-même : aucune ressource externe, ce qui respecte la CSP (`font-src 'self'`).

## Décisions

| Élément | Choix |
| --- | --- |
| Fond | Nuit `#0E0D12`, cartes Encre `#17161D` et rayon 16 px |
| Texte | Craie `#F4F1EA` (17,2:1) et Brume `#A9A6B4` (8,1:1) |
| Action | Pilule Aurore `#FF7A45` avec texte Nuit (7,5:1) |
| Connexion Google | Pilule Craie avec logo Google 4 couleurs |
| Titrage | Bricolage Grotesque 800, interlettrage serré |
| Jaquettes | Carrées, aplat `hsl(h 42% 22%)`, auteur en capitales en haut, titre en bas à gauche |
| Fiche livre | Le bandeau reprend la teinte de la jaquette (`--cover-h`) |
| Lecteur | Barre `#0A090D`, bouton lecture Craie, états actifs Aurore |
| Motion | Micro-transitions, désactivées sous `prefers-reduced-motion` |

## Accueil éditorial (refonte)

L'accueil (`home_page` dans `api/public_ui.py`) est une page de découverte,
pas un catalogue : la grille, les filtres et la pagination restent sur
`/bibliotheque`.

### Architecture de la page

| Ordre | Bloc | Rôle | Condition |
| --- | --- | --- | --- |
| 1 | Hero | Reprise d'écoute si elle existe, sinon accroche « Des histoires qui vous suivent » + livre du mois | toujours |
| 2 | Recherche | Formulaire compact vers `/bibliotheque`, lien vers les filtres avancés | toujours |
| 3 | Écoutes rapides (ou Sélection du moment) | 8 contenus courts, puis les plus écoutés et les plus récents | ≥ 4 livres |
| 4 | Catégories | Tuiles : 3 mini-jaquettes, libellé, nombre de titres | catégories publiées |
| 5 | Pour vous | Recommandations réelles (favoris, reprise, préférences, co-écoute) | connecté **et** signaux réels |
| 6 | Collections éditoriales | Tuiles Brian Tracy, Napoleon Hill, Robert Greene… vers la recherche du nom | séries publiées |
| 7 | Nouveautés | 8 derniers ajouts (tri `created_at`) | ≥ 4 livres restants |
| 8 | Catalogue | Panneau final vers `/bibliotheque` et le tri récent | toujours |

`_home_rail_rows` attribue chaque livre à **un seul** rail (ensemble `seen`
partagé) et masque un rail de moins de 4 livres. Un rail masqué ne réserve pas
ses livres : ils restent disponibles pour le suivant. « Pour vous » n'est
jamais affiché pour un nouvel auditeur sans signal, et les collections
d'auteurs ne sont plus des carrousels permanents en doublon.

### AudiobookCard

`_home_card` est la carte unique de l'accueil, rendue via le paramètre
`card_renderer` de `carousel_shelf` (même coquille de rail, mêmes contrôles) :

- couverture (vraie jaquette si `emblematic_cover`, sinon jaquette
  typographique AURA), badge de durée et pourcentage ;
- titre, auteur, durée et première catégorie ;
- barre de progression réelle si le livre est commencé ;
- actions : « Écouter » / « Reprendre » (vers `/?lecture=<id>`) et favori pour
  un auditeur connecté, « Découvrir » vers la fiche livre sinon.

Les états proviennent des données réelles (`progress_seconds`, `favorite`,
`cover_url`) : aucun état fictif n'est fabriqué. La carte est utilisée dans
tous les rails de l'accueil et l'ensemble des rails partage la même
présentation.

### Carrousels et accessibilité

- `carousel.js` ne démarre plus de défilement automatique (WCAG 2.2.2) :
  flèches explicites, défilement natif tactile, `aria-controls` vers la piste,
  états `disabled` en début et fin de piste.
- Chaque carte a un lien de couverture non focalisable (`aria-hidden`,
  `tabindex="-1"`) et un lien de titre accessible ; aucun bouton n'est imbriqué
  dans un lien.
- Le cœur favori utilise `favorites.js` et le jeton CSRF exposé par
  `<meta name="csrf-token">` sur l'accueil connecté.

### Responsive

- Desktop : hero en deux colonnes, jaquette du livre du mois limitée à 320 px,
  rails de cartes de 200 px.
- ≤ 900 px : hero sur une colonne, livre du mois en ligne.
- ≤ 640 px : recherche sur toute la largeur, cartes de 160 px, tuiles sur une
  colonne, hero compact. Aucun débordement horizontal de page à 360, 390, 768,
  1024 et 1440 px.

Captures avant/après : `docs/ui-refactor/evidence/home-redesign/`.

## Bibliothèque (refonte)

`/bibliotheque` reste la page catalogue : grille, filtres, tri et pagination.
La refonte rend le **contenu prioritaire** et les outils secondaires.

### Hero et navigation
- Hero plus court : titre plafonné, texte réduit, deux jaquettes au lieu de
  trois, et « Reprendre l'écoute » seulement lorsqu'une écoute existe.
- L'onglet actif est « Bibliothèque » dans l'en-tête et la navigation mobile.

### Catégories et recherche
- La rangée permanente ne garde que les **catégories** (chips horizontales sur
  mobile). Les thèmes passent dans le panneau de filtres.
- La recherche existante est conservée (titre, auteur, suggestions, effacement)
  et pointe vers `/bibliotheque`.

### Filtres et tri
- Barre compacte : bouton **Filtres** avec badge du nombre de filtres actifs,
  sélecteur de vue (Liste / Grille / Immersif) et menu **Trier**.
- Le panneau avancé est replié par défaut, y compris quand des filtres sont
  actifs ; il ne s'ouvre que sur action explicite (`?filtres=1` ou clic).
- Les filtres actifs sont visibles **hors du panneau** sous forme d'étiquettes
  supprimables (`Retirer le filtre …`) avec une action « Tout effacer ».
- Le panneau garde les champs réels : auteur, collection, catégorie, thème,
  langue, format, durée min/max. Actions « Afficher les résultats » et
  « Réinitialiser ».
- Mobile : le même `<details>` devient une feuille basse (`filters-fold`),
  avec champs tactiles et bouton d'application fixe en bas. L'application
  automatique au changement de champ a été retirée : l'utilisateur valide.

### Cartes et grille
- Jaquettes au ratio **2:3** sur la grille du catalogue, coins arrondis,
  survol discret, métadonnées sobre.
- Grille fluide : jusqu'à 5 colonnes en grand écran, 4 en desktop standard,
  2 colonnes sur téléphone.
- Les actions existantes des cartes sont conservées : lecture, favori, liste,
  progression, disponibilité, durée.

### États vides
Trois messages distincts remplacent le message générique :
1. recherche sans résultat : terme affiché, conseil, accès aux catégories et
   effacement de la recherche ;
2. filtres sans résultat : liste des filtres actifs et réinitialisation ;
3. bibliothèque réellement vide : présentation accueillante et accès au
   catalogue.

### Reste à traiter
- Les skeletons de chargement ne s'appliquent pas à cette page rendue côté
  serveur ; ils deviendraient utiles si une pagination ou un chargement
  progressif client est ajouté.
- L'état « erreur réseau » n'est pas rendu par la page : une erreur serveur
  reste une réponse HTTP d'erreur, jamais une bibliothèque vide. Un message
  « réessayer » côté client reste à ajouter.

Captures : `docs/ui-refactor/evidence/library-redesign/`.

## Vérification

Le portail a été contrôlé par captures Chromium, sur desktop et mobile, en
mode anonyme et connecté (accueil, fiche livre, profil), sans débordement
horizontal. Le test `test_stylesheet_follows_the_nuit_aurore_charter` empêche
le retour des anciennes polices et couleurs.
