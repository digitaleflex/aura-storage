# Empreinte audio et détection de doublons de contenu (#508)

Un même livre réencodé (MP3 → AAC, autre débit, silence ajouté) possède un
SHA-256 et souvent une taille différents : les contrôles de doublons exacts ou
« taille + durée » (#455–#459) ne le reconnaissent pas. Chromaprint (`fpcalc`)
produit une empreinte perceptuelle du contenu audio qui, elle, résiste au
réencodage.

## Dépendance

`fpcalc` (paquet Debian `libchromaprint-tools`, LGPL-2.1) est un **programme
séparé** invoqué par sous-processus, comme ffmpeg : il n'est jamais lié au
processus Python (ADR-0010). L'image `audiobook/Dockerfile` l'installe avec
ffmpeg. Si le binaire est absent, la fonction se désactive proprement :
l'ingestion, la lecture et les renditions continuent de fonctionner, et
`GET /api/v1/admin/control-tower` (écran Diagnostic) expose
`features.audio_fingerprint.available = false`.

Configuration :

| Variable | Défaut | Rôle |
|---|---|---|
| `AUDIOBOOK_FPCALC_CMD` | `fpcalc` | Binaire (ou chemin) de Chromaprint |
| `AUDIOBOOK_FINGERPRINT_WINDOW_SECONDS` | `120` | Durée de chaque fenêtre analysée |

## Calcul

Trois fenêtres de 120 s sont analysées : début, milieu et fin (`fpcalc -raw`).
Chaque fenêtre est stockée dans `audio_fingerprints` :

```
audio_fingerprints(asset_id, window, fp BYTEA, value_count, duration_ms, created_at)
```

`fp` contient la suite de sous-empreintes de 32 bits en big-endian. Conserver
la suite complète (et non un simple hash) permet d'absorber un décalage.

Le calcul est fait à l'import (`IngestService`) sur le fichier staged et, en
secours, par le worker média (`_fingerprint_asset`) après téléchargement de la
source. Il est idempotent : un asset déjà empreinté n'est pas recalculé.

## Comparaison

- **Présélection** : seuls les assets dont la durée est à ±5 % sont comparés ;
  il n'y a jamais de comparaison tous-contre-tous.
- **Alignement** : recherche du décalage (±10 s) qui minimise la distance de
  Hamming entre les suites de mots de 32 bits.
- **Score** : proportion de sous-empreintes alignées dont la distance de
  Hamming est ≤ 10 bits. Deux enregistrements sans rapport donnent ~0,5 de
  similarité binaire brute (hasard), soit un score ≈ 0 ; un même contenu
  réencodé reste ≥ 0,9.
- **Agrégation** : sur trois fenêtres, le score retenu est la deuxième
  meilleure ; deux fenêtres sur trois ≥ 0,9 donnent le niveau
  **« certain (contenu) »**. La preuve affichable est du type
  « 94 % de son identique, décalage 2,4 s ».

Deux chapitres différents d'un même livre restent sous 0,3 et ne sont pas
confondus.

## Points d'intégration

- `IngestService.import_item` : calcule, stocke et renvoie
  `content_duplicates` (avertissement d'envoi, #457) sans bloquer l'import.
- `CatalogService.publish_edition` : refuse une publication dont le contenu
  correspond à une édition déjà publiée (`PUBLICATION_DUPLICATE_CONTENT`) sauf
  confirmation explicite, comme pour les quasi-doublons.
- Worker média : calcule l'empreinte manquante lors du traitement de l'asset.

## Limites

- Le calcul est fait par sous-processus sur des fenêtres de 120 s : compter
  quelques secondes par livre.
- L'absence de `fpcalc` n'est pas une erreur ; elle est signalée au Diagnostic.
- Le score reste une aide à la décision : une confirmation éditoriale est
  toujours demandée avant de refuser définitivement.
