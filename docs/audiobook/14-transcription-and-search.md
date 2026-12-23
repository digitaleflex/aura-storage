# Transcription, recherche et accessibilité (#509)

**Statut :** implémenté côté backend Audiobooks (worker + API + persistance).
**Périmètre :** `audiobook/`, `tests/audiobook_service/`, migration `0022`.

## 1. Objectif

Rendre les livres audio interrogeables et accessibles :

- transcrire localement les assets audio avec Whisper ;
- stocker des segments horodatés et un fichier WebVTT par piste ;
- rechercher un passage dans le catalogue et renvoyer un lien
  `/livre/{edition_id}#t={secondes}` ;
- proposer des chapitres (titres « Chapitre n », longues pauses) sans jamais les
  appliquer automatiquement ;
- fournir un texte synchronisé et des sous-titres au lecteur, soumis à la même
  décision d'accès que l'audio.

## 2. Aucun service externe

`audiobook/transcription.py` charge le modèle avec
`local_files_only=True`. Un job ne peut donc pas télécharger de poids ni
envoyer l'audio à un tiers. L'audio est lu via `StoragePort`/AURA et le WebVTT
produit est réuploadé via le même contrat d'upload. Un test interdit toute
création de socket pendant la transcription.

Le modèle Whisper est une dépendance optionnelle (`faster-whisper`, MIT, voir
`THIRD-PARTY.md` et `audiobook/requirements-transcription.txt`). Les poids du
modèle ne sont pas versionnés.

## 3. Configuration

| Variable | Défaut | Rôle |
|---|---|---|
| `AURA_TRANSCRIBE` | `0` | Active le job de transcription |
| `AURA_TRANSCRIBE_MODEL` | `small` | Nom du modèle (`small`, `medium`…) ou dossier local |
| `AURA_TRANSCRIBE_DEVICE` | `cpu` | Périphérique faster-whisper |
| `AURA_TRANSCRIBE_COMPUTE_TYPE` | `int8` | Type de calcul |
| `AURA_TRANSCRIBE_CPU_THREADS` | `1` | Plafond CPU d'un processus |
| `AURA_TRANSCRIBE_REALTIME_FACTOR` | `0.5` | Facteur du devis (heures audio × facteur) |
| `AURA_TRANSCRIBE_WINDOW_START` / `_END` | vide | Fenêtre hors écoute (`HH:MM`, chevauchement de minuit accepté) |
| `AURA_TRANSCRIBE_MAX_ATTEMPTS` | `3` | Tentatives avant lettre morte |

Le worker tourne hors du service HTTP :

```bash
PYTHONPATH=$PWD .venv/bin/python -m audiobook.transcription_worker
```

Il est inactif tant que `AURA_TRANSCRIBE` vaut `0`.

## 4. Modèle de données (migration `0022_transcription.sql`)

- `transcripts` : un par asset (`UNIQUE(asset_id)`), statut
  `queued|processing|ready|failed`, langue détectée, durée, objet WebVTT,
  brouillon de résumé et résumé relu.
- `transcript_segments` : `object_id`, `start_ms`, `end_ms`, `text`, index GIN
  sur `to_tsvector('french', text)`.
- `chapter_proposals` : proposition en attente, approuvée ou rejetée ;
  `decided_by`/`decided_at` tracent la validation humaine.

Aucune migration destructive n'est introduite.

## 5. Flux worker

1. L'outbox reçoit `audio.transcription.requested` (à l'ingestion quand le job
   est activé, ou depuis l'admin).
2. Le worker vérifie `AURA_TRANSCRIBE`, la fenêtre hors écoute, puis réserve un
   événement (`FOR UPDATE SKIP LOCKED`) limité à son type.
3. Il télécharge la source via `StoragePort`, transcrit localement, écrit les
   segments, produit le WebVTT et l'uploade.
4. Il enregistre la langue, la durée, le brouillon de résumé et les propositions
   de chapitres **en attente**.
5. En cas d'échec : transcript `failed`, erreur bornée, backoff puis lettre
   morte.

## 6. API

Public :

- `GET /api/v1/search?q=…&edition_id=…` : passages et éditions publiées.
  Chaque passage porte `start_ms`, `edition_id`, `track_id` et
  `href=/livre/{edition_id}#t={secondes}`.

Auditeur (session auditeur, même décision d'accès que l'audio) :

- `GET /api/v1/playback/editions/{edition_id}/tracks/{track_id}/transcript`
- `GET /api/v1/playback/editions/{edition_id}/tracks/{track_id}/subtitles.vtt`

Admin :

- `POST /api/v1/admin/transcriptions` (`asset_id` ou `edition_id`)
- `GET /api/v1/admin/transcriptions`
- `GET /api/v1/admin/transcriptions/{transcript_id}`
- `GET /api/v1/admin/transcription-estimate` (et variante par édition)
- `GET /api/v1/admin/editions/{edition_id}/chapter-proposals`
- `POST /api/v1/admin/chapter-proposals/{proposal_id}/review`
- `PUT /api/v1/admin/transcripts/{transcript_id}/summary`

## 7. Sécurité et limites

- Un sous-titre ou un texte ne contourne jamais les droits, territoires,
  fenêtres, suspensions ou révocations : la décision d'accès est réévaluée.
- Seules les éditions publiées et les transcripts `ready` sont cherchables.
- Les propositions de chapitres ne sont jamais appliquées seules ; approuver
  crée un chapitre réel, rejeter n'en crée aucun.
- Le résumé automatique est extractif et doit être relu ; il ne remplace pas la
  fiche éditoriale.
- La qualité de la transcription dépend du modèle local et de l'audio fourni ;
  aucun score de confiance par segment n'est exposé pour l'instant.

## 8. Tests exécutés

```bash
PYTHONPATH=$PWD .venv/bin/python -m pytest tests/audiobook_service/test_transcription.py -q
```

Les tests PostgreSQL (`test_transcription_api.py`, comparaison
`information_schema`) nécessitent `AUDIOBOOK_TEST_DSN` et sont ignorés sans lui.
