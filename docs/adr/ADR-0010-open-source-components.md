# ADR-0010 — Briques open source et règles d'intégration (#513)

- Statut: Accepté
- Date: 2026-12-07
- Issue: #513

## Contexte

AURA est propriétaire (ADR-006). Le portail et le moteur audio vont s'appuyer sur
des briques ouvertes (lecture HLS, empreinte audio, transcription, répétition
espacée…). Sans règle écrite, une intégration peut mettre en danger la licence
d'AURA ou dupliquer un outil déjà présent.

## Décision

### Règles

1. **Pas de GPL/AGPL importée dans le code.** Un outil GPL (ffmpeg, Chromaprint,
   VMAF) ne s'utilise que comme **programme séparé**, invoqué par sous-processus
   ou service, jamais lié dans `api/`.
2. **Aucun CDN tiers sur le portail** : tout script, police ou feuille de style
   est auto-hébergé (cohérent avec #521).
3. **Une dépendance = un responsable, une version épinglée, une alerte de
   sécurité** (Dependabot existant, `pip-audit`/`npm audit` en CI).
4. **Préférer l'existant** (ffmpeg, Pillow, PostgreSQL) avant d'ajouter un outil.
5. Toute dépendance runtime ou outillage listée dans `api/requirements*.txt` ou
   `web/package.json` doit figurer dans [`THIRD-PARTY.md`](../../THIRD-PARTY.md) :
   `tests/test_third_party_manifest.py` échoue sinon.
6. Une bibliothèque ajoutée en mode **in-tree** doit avoir sa licence compatible
   avec la distribution propriétaire d'AURA et son avis conservé.

### Briques envisagées

| Besoin | Outil retenu | Licence | Mode | Issue |
|---|---|---|---|---|
| Traitement audio/vidéo | ffmpeg (déjà là) + `ffmpeg-normalize` | LGPL/GPL (binaire) · MIT | programme séparé | #493 |
| Mesure qualité vidéo | VMAF | BSD-2-Clause-Patent | programme séparé | #498 |
| Lecture HLS | hls.js | Apache-2.0 | in-tree (auto-hébergé) | #499 |
| Empreinte audio | Chromaprint (`fpcalc`) | LGPL-2.1 | programme séparé | #508 |
| Transcription | faster-whisper (ou whisper.cpp) + modèle Whisper | MIT | in-tree / programme | #509 |
| Détection de voix / silences | Silero VAD | MIT | in-tree | #514, #522 |
| Service worker, file hors ligne | Workbox (modules choisis) | MIT | in-tree | #506, #507 |
| Stockage navigateur | idb-keyval | Apache-2.0 | in-tree | #517 |
| Répétition espacée | py-fsrs (serveur) / ts-fsrs (client) | MIT | in-tree | #518 |
| Notifications push | pywebpush | MPL-2.0 (fichier par fichier, compatible) | in-tree non modifié | #515, #518 |
| Forme d'onde (sélection d'extrait) | wavesurfer.js | BSD-3-Clause | in-tree | #522 |
| Markdown sûr | markdown-it-py + nh3 | MIT | in-tree | #516, #523 |
| Export PDF du carnet | WeasyPrint | BSD-3-Clause | in-tree | #517 |
| Temps réel léger (cercles) | sse-starlette | BSD-3-Clause | in-tree | #523 |
| Recherche plein texte | PostgreSQL FTS (`french` + `unaccent`) d'abord ; Meilisearch seulement si besoin | PostgreSQL · MIT | intégré / service séparé | #509 |
| Mesure d'audience sans pisteur | Umami auto-hébergé (ou rien) | MIT | service séparé | #521 |
| Drapeaux et tests A/B | table maison d'abord ; GrowthBook auto-hébergé si besoin | MIT | service séparé | #520 |
| Images de partage | Pillow (déjà là) | MIT-CMU | in-tree | #522, #511 |
| Génération assistée de textes | API Claude (dernier modèle) ou modèle ouvert local via Ollama (MIT) | — | service | #516 |

## Conséquences

- Toute PR qui ajoute une dépendance doit mettre à jour `THIRD-PARTY.md` et la
  version épinglée ; la CI le vérifie.
- Les outils GPL restent hors du processus Python : aucune obligation de
  copyleft ne remonte dans le code d'AURA.
- Le portail reste utilisable hors ligne et sans tiers, ce qui sert aussi la
  promesse « zéro pisteur » (#521).
