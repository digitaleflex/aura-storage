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

## Vérification

Le portail a été contrôlé par captures Chromium, sur desktop et mobile, en
mode anonyme et connecté (accueil, fiche livre, profil), sans débordement
horizontal. Le test `test_stylesheet_follows_the_nuit_aurore_charter` empêche
le retour des anciennes polices et couleurs.
