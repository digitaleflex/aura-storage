# Vulnérabilités connues des dépendances

Ce registre liste les vulnérabilités signalées par l'audit CI
(`pip-audit`, `.github/workflows/quality.yml`) qui **n'ont pas encore de version
corrigée publiée**. Chaque entrée est ignorée explicitement dans la CI avec son
identifiant : l'ignorance est visible dans le workflow et doit être retirée dès
qu'un correctif sort. Aucune autre vulnérabilité n'est tolérée.

## CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9 — Pillow

- **Paquet / version :** `pillow==13.0.0`
- **Fichier :** `api/requirements.txt` (le backend Audiobooks n'utilise pas Pillow)
- **Sévérité :** modérée (CVSS v4 `AV:L/AC:H/.../VA:H`, CWE-190)
- **Nature :** `ImageMath` divise/modulo entiers ne protègent pas contre
  `INT32_MIN / -1` ; une image mode `I` forgée (TIFF) peut provoquer un SIGFPE
  (déni de service), potentiellement lors d'un `ImageMath` sur un opérande `-1`.
- **Correctif disponible :** non. Au 2026-12-23, `13.0.0` est la dernière version
  publiée sur PyPI et l'avis la déclare `last_affected`. Le correctif amont
  existe (commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`, PR #10641) mais
  n'est pas encore livré dans une release.
- **Exposition dans AURA :** le dépôt n'appelle ni `ImageMath` ni
  `lambda_eval` ; Pillow n'est utilisé que pour dessiner/encoder des pochettes
  (`api/cover_jacket.py`, `api/cover_studio.py`). Le chemin vulnérable n'est pas
  atteignable par le code actuel.
- **Mitigation CI :** `pip-audit --ignore-vuln CVE-2026-137940` dans
  `.github/workflows/quality.yml`.
- **Condition de retrait :** monter Pillow dès qu'une version `> 13.0.0` est
  publiée, puis supprimer l'option `--ignore-vuln` et cette entrée.
