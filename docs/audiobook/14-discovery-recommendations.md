# Découverte et recommandations explicables

**Statut :** implémenté (issue #510), sans moteur ML.
**Périmètre :** `audiobook/services/recommendations.py`,
`audiobook/repository/recommendations.py`, API auditeur, portail public
(`api/portal_recommendations.py`, `api/public_ui.py`) et interface
`audiobook-web`.

## Principe

Le classement reste un ensemble de règles lisibles. Chaque suggestion porte :

- `reasons` : codes stables (API, historique, co-écoute, nouveauté) ;
- `reason_details` : `{code, label}` avec une raison courte et honnête ;
- `primary_reason` et `explanation` : la raison affichée en premier ;
- `section` : `continue_listening`, `for_you` ou `explore`.

Aucune personnalisation n'est inventée. Un auditeur sans historique ni
préférence reçoit la section « À explorer » et le drapeau
`meta.personalized=false`.

## Sections

| Clé | Titre | Contenu |
|---|---|---|
| `continue_listening` | Dans la continuité de votre écoute | auteurs/thèmes d'une écoute en cours, co-écoute |
| `for_you` | Pour vous | préférences déclarées et signaux d'historique |
| `explore` | À explorer | repli catalogue, hors des habitudes |

Un livre n'apparaît que dans une section. Les doublons, les éditions non
publiées et, par défaut, les livres déjà terminés ou déjà dans la bibliothèque
sont exclus.

## Signaux d'historique

`preferences_from_history()` agrège l'historique d'écoute (écoutes terminées
pesant double) en auteurs, catégories, narrateurs et langues. Il produit aussi
les ensembles `continue_*` limités aux écoutes en cours. Ces valeurs sont des
agrégats : aucun identifiant d'œuvre ou d'auditeur n'est exposé.

## Co-écoute et confidentialité

`co_listening_affinity()` ne conserve une paire de livres qu'à partir de
`min_shared` auditeurs communs (2 par défaut). La requête SQL transmet des
identifiants hachés (`md5`) et jamais un identifiant de compte réel. En dessous
du seuil, rien n'est exposé.

## « Moins de ce type » et préférences

- Côté audiobook : table `listener_recommendation_dismissals`
  (`author`, `category`, `reason`) et routes
  `GET/POST/DELETE /api/v1/me/recommendations/dismissals`.
- Côté portail : colonne additive `users.pref_reco_hidden` (JSON borné). Le
  formulaire de profil permet de réafficher chaque suggestion masquée.
- Les préférences déclarées restent modifiables via
  `PUT /api/v1/me/preferences` (audiobook) et la section « Vos goûts et
  habitudes » du profil public.

Une entrée masquée filtre la recommandation ; elle ne réduit jamais
silencieusement un score.

## Mesure affichage → clic → démarrage

La table `recommendation_events` enregistre `impression`, `click` et `play`
avec l'édition, la section et la raison. La route
`POST /api/v1/me/recommendations/events` accepte un lot borné (20). Aucun
contenu écouté ni secret n'y est stocké. L'interface émet les impressions une
fois par édition et le clic au choix d'une carte ; le lecteur émet `play` au
démarrage réel.

## Repli

Si le service est indisponible ou si les données sont insuffisantes,
l'interface audiobook affiche une sélection explicitement éditoriale, jamais
une fausse section personnalisée. Le portail conserve son moteur local
historique en cas d'échec du scoring partagé.
