# Bornes FFmpeg/ffprobe — preuves #345

> État: inventaire statique du worktree 2026-12-02. Preuves par lecture de code + tests statiques `tests/test_ffmpeg_bounds_345.py`. Aucune exécution ffmpeg dans cette session.

## Périmètre

| Fichier | Usage | Bornes observées | Notes |
|---|---|---|---|
| `api/media_worker.py` | Packaging HLS VOD (`ffmpeg`) | `-threads 1`, `os.nice(10)` via `preexec_fn=low_priority`, `timeout=7200`, commande fixe sans `shell=True`, sortie 720p `scale=-2:720`, preset `veryfast`, HLS `hls_time 6`, `vod` | Worker borné à un job à la fois (`claim_media_job`), stockage via S3 adaptateur existant. |
| `api/thumbnail_service.py` | Poster/thumbnail image+vidéo (`ffmpeg`, `ffprobe`) | `ffmpeg` timeout 45s, `ffprobe` timeout 20s, `check=False`, pas de shell, arguments fixes, `scale=480:-2`, frame unique `-frames:v 1` | Génération best-effort; ne doit pas faire échouer un commit. |
| `api/cover_enrichment.py` | Extraction/redimensionnement couvertures (`ffmpeg`, `ffprobe`) | `TIMEOUT_S=60`, `MAX_SOURCE_BYTES=12*1024*1024`, `COVER_WIDTH=480`, `timeout=TIMEOUT_S`, pas de shell | Utilisé par scripts/opérateurs; limites locales explicites. |
| `api/audio_ai.py` | Probe qualité et extraction échantillon audio (`ffprobe`, `ffmpeg`) | `ffprobe` timeout 45s, extraction timeout 180s, échantillon borné (`max_seconds`, mono 22kHz 64k), pas de shell | Analyse AI best-effort; pas de route publique directe de traitement binaire arbitraire. |
| `api/routes_hls.py` | Routes HLS/subtitles | Aucun subprocess ffmpeg/ffprobe | Délègue aux usecases/stockage; réécriture playlist contrôlée. |

## Ce que les tests prouvent

- Les bornes temps/ressources/arguments critiques sont présentes dans le code actuel.
- Aucun `shell=True` n'est utilisé dans ces chemins ffmpeg/ffprobe.
- Les commandes sont construites comme listes d'arguments, avec paramètres bornés.

## Limites / blocants

- Preuve statique, pas un test d'intégration ffmpeg réel.
- Les lancements ffmpeg ne sont pas encore centralisés dans un unique helper partagé; les bornes sont réparties par module. C'est acceptable comme preuve de garde-fou, mais une centralisation peut réduire le risque de dérive.
- Les bornes CPU/mémoire cgroup/container dépendent du déploiement; le code borne surtout temps, threads, nice et forme des arguments.
