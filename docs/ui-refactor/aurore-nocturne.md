# Aurore nocturne — refonte du portail (12/12/2026)

Évolution de la direction « Dark Editorial SaaS » (S01) vers une ambiance
**bleu nuit + lueurs orange et violettes**. Les noms de jetons ne changent pas.

| Jeton | S01 | Aurore nocturne |
|---|---|---|
| `--nuit` | `#0B0B0D` | `#0A0D1C` |
| `--nuit-2` | `#0B0B0D` | `#080B18` |
| `--encre` | `#17171B` | `#121729` |
| `--encre-2` / `--graphite` | `#25252B` | `#1A2036` |
| `--graphite-2` / `--line` | `#303036` | `#262D47` |
| `--graphite-3` | `#3D3D45` | `#343C5C` |
| `--violet` (lumière seulement) | — | `#8B5CF6` |

Contrastes : Craie 18,9:1, Brume 7,4:1, Aurore 7,0:1 sur Nuit ; Brume 6,9:1
sur Encre. L'orange reste la seule couleur d'action, le violet ne sert qu'aux
lueurs de fond.

## Ce qui change

- **Navigation** : trois destinations, identiques sur desktop et mobile :
  Accueil, Bibliothèque, Mon écoute (`public_ui._nav_links`). « Découvrir » et
  « En cours » disparaissent (les livres en cours sont dans Mon écoute). La page
  active est juste sur la bibliothèque (connectée et visiteur).
- **Jaquettes** : carrées, dégradé de nuit dans la teinte du livre, lueur orange
  en haut, violette en bas. Le titre est toujours **complet** : la taille baisse
  selon la longueur (`data-len` s/m/l/xl), aucun mot coupé, aucune ellipse,
  espace insécable avant « : ; ! ? ». Même règle pour les jaquettes JPEG
  (`cover_jacket._fit_title`) et pour celle du lecteur (`player.js`).
- **Lecteur** : sur mobile, mini-lecteur compact (jaquette, titre, lecture,
  fine barre de progression) ; un appui ouvre le plein écran, qui montre la
  grande jaquette et ne déborde plus. Bouton de lecture orange partout.
- **Bibliothèque** : en-tête court (titre + nombre de titres), carte « Reprendre
  l'écoute » avant les rayons, carrousels masqués sur mobile.
- **Fiche livre** : un titre plus court que l'extrait est annoncé « Écoute libre »
  et ne demande plus de se connecter pour l'écouter en entier.
- **Accueil** : styles des blocs qui n'en avaient pas (accueil visiteur, livre du
  mois, auteurs, « Explorer toute la bibliothèque »).

Captures avant / après : [`evidence/aurore-nocturne/`](evidence/aurore-nocturne/).
