# Suivi de revue couvertures (#645 / #646) - Plan d'implémentation

> **Pour exécuter :** suivre les tâches dans l'ordre des phases, une tâche = un commit.

**Objectif :** corriger les points de la revue de code des PR #645 (studio navigateur) et #646 (affiches serveur + worker), des critiques aux nits.

**Architecture :** une branche par phase (`fix/covers-review-p0`, puis `-p1`, `-p2`), mergée après vérification. Les correctifs API touchent le socle repository (`api/db.py`, `api/db_pg.py`) et le pipeline couvertures (`api/cover_enrichment.py`, `api/cover_studio_worker.py`) ; les correctifs front restent dans `web/src/pages/admin/`.

**Stack :** FastAPI/Python 3.14, SQLite + PostgreSQL, Pillow/ffmpeg, React 19 + TypeScript + Vite, pytest, vitest, Playwright.

**État vérifié le 2026-12-17 :**
- La régression mypy signalée sur `api/cover_enrichment.py` **n'existe plus** sur `main` (`mypy api/cover_enrichment.py` = Success) : rien à faire.
- Toutes les PR sont mergées ; `main` = `32f89ef5`.

---

## Phase 0 - Critique

### Tâche 1 : polices du studio bloquées par la CSP en production

**Fichiers :**
- Modifier : `web/index.html:16-21`
- Créer : `web/public/fonts/*.woff2`, `web/public/fonts/fonts.css`
- Lire : `app/nginx.conf:61` (CSP `style-src 'self' 'unsafe-inline'`, `font-src 'self'`)

**Pourquoi :** la feuille Google Fonts est bloquée en prod ; les 16 modèles retombent sur Impact/Arial/Georgia, donc le rendu publié ne correspond plus au design.

**Étape 1 : télécharger les polices localement**

```bash
cd web
mkdir -p public/fonts
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
FAMILIES="Alex+Brush|Anton|Bebas+Neue|Cinzel:wght@600;700;900|Cormorant+Garamond:ital,wght@0,600;0,700;1,600|Montserrat:wght@500;600;700;800;900|Oswald:wght@500;600;700|Playfair+Display:ital,wght@0,700;0,900;1,700;1,900|Syne:wght@700;800"
curl -s -A "$UA" "https://fonts.googleapis.com/css2?family=${FAMILIES}&display=swap" -o /tmp/fonts.css
# Chaque bloc @font-face contient une URL woff2 ; les télécharger sous public/fonts/
```

Puis générer `web/public/fonts/fonts.css` : mêmes blocs `@font-face` que Google, avec
`src: url("/fonts/<fichier>.woff2") format("woff2");` et `font-display: swap`.

**Étape 2 : retirer le lien externe**

Dans `web/index.html`, supprimer les 3 `<link>` (preconnect ×2 + feuille Google) et ajouter :

```html
<link rel="stylesheet" href="/fonts/fonts.css" />
```

**Étape 3 : vérifier**

```bash
cd web && npm run build && npm run lint
npx playwright test e2e/admin-tabs.spec.ts -g "cover studio"
grep -r "fonts.googleapis\|fonts.gstatic" web/index.html web/src || echo "aucune référence externe"
```

Attendu : aucune référence externe, rendu identique (les familles sont les mêmes).

**Étape 4 : commit**

```bash
git add web/index.html web/public/fonts
git commit -m "fix(web): héberger localement les polices du studio (CSP)"
```

> Variante de repli (si l'hébergement local est refusé) : ajouter `https://fonts.googleapis.com`
> à `style-src` et `https://fonts.gstatic.com` à `font-src` dans `app/nginx.conf:61`, mettre à jour
> `tests/test_app_csp.py` et accepter la requête tierce (RGPD) sur toutes les pages.

---

### Tâche 2 : le worker peut écraser une vraie couverture (course SELECT → UPDATE)

**Fichiers :**
- Modifier : `api/db.py:1493-1497` (ajouter `set_object_cover_if_empty`)
- Modifier : `api/db_pg.py:1413-1414` (idem)
- Modifier : `api/cover_enrichment.py:270-291` (`publish_cover(..., only_if_empty=False)`)
- Modifier : `api/cover_studio_worker.py:60-68`
- Test : `tests/test_cover_studio_worker.py`

**Pourquoi :** `set_object_cover` fait un `UPDATE ... WHERE id = ?` inconditionnel : une couverture validée publiée entre le SELECT et l'UPDATE est écrasée par le `.studio.jpg`.

**Étape 1 : test qui échoue (worker)**

```python
def test_sweep_never_overwrites_a_cover_published_meanwhile(monkeypatch):
    obj = {"id": "o1", "object_key": "k", "bucket": "b", "cover_key": None}
    monkeypatch.setattr(ce, "published_without_cover", lambda limit: [obj])
    monkeypatch.setattr(ce, "render_studio_cover", lambda o: b"\xff\xd8" + b"x" * 2048)
    monkeypatch.setattr(ce, "s3_client", lambda: object())
    # le worker doit utiliser la mise à jour conditionnelle
    seen = {}
    def fake_publish(o, jpeg, client, apply, *, suffix=None, only_if_empty=False):
        seen["only_if_empty"] = only_if_empty
        return "k.studio.jpg"
    monkeypatch.setattr(ce, "publish_cover", fake_publish)
    cover_studio_worker.sweep_once()
    assert seen["only_if_empty"] is True
```

Et un test repository (SQLite) : `set_object_cover_if_empty` retourne `False` si `cover_key` est déjà posé, `True` sinon.

**Étape 2 : implémenter**

```python
# api/db.py
def set_object_cover_if_empty(self, oid: str, cover_key: str) -> bool:
    cur = self.conn.execute(
        "UPDATE objects SET cover_key = ? WHERE id = ? AND cover_key IS NULL",
        (cover_key, oid),
    )
    self.conn.commit()
    return cur.rowcount == 1

# api/db_pg.py
def set_object_cover_if_empty(self, oid: str, cover_key: str) -> bool:
    return self._run(
        "UPDATE objects SET cover_key = %s WHERE id = %s AND cover_key IS NULL",
        (cover_key, oid),
    ) == 1
```

```python
# api/cover_enrichment.py - publish_cover
def publish_cover(obj, jpeg, client, apply, *, generated=False, suffix=None,
                  only_if_empty=False) -> str:
    ...
    if apply:
        client.put_object(...)
        if only_if_empty:
            if not repo.set_object_cover_if_empty(obj["id"], key):
                # une vraie couverture a été publiée entre-temps : ne pas l'écraser
                return key
        else:
            repo.set_object_cover(obj["id"], key)
        repo.mark_media_probe(obj["id"], "cover", int(time.time()))
    return key
```

Le worker passe `only_if_empty=True`.

**Étape 3 : vérifier**

```bash
/home/aura-admin/aura-storage/.venv/bin/python -m pytest tests/test_cover_studio_worker.py tests/test_cover_enrichment.py -q
```

**Étape 4 : commit** `fix(api): ne jamais écraser une couverture existante dans le worker studio`

---

### Tâche 3 : `mark_miss` exclut définitivement un livre après une erreur transitoire

**Fichiers :**
- Modifier : `api/cover_studio_worker.py:48-68`
- Modifier : `api/cover_enrichment.py:76-87` (option : faire expirer la probe)
- Test : `tests/test_cover_studio_worker.py`

**Pourquoi :** `cover_probe_at` est définitif (`published_without_cover` filtre `cover_probe_at IS NULL`) : une panne S3/DB de quelques minutes ou un `ImportError` Pillow exclut tout le lot courant, puis tout le catalogue.

**Correctif minimal (recommandé) :**
- échec de publication (S3/DB) → log warning, **pas** de `mark_miss` (retry au passage suivant) ;
- exception de rendu → log, **pas** de `mark_miss` (peut être un déploiement incomplet) ;
- rendu vide (`jpeg` falsy) → `mark_miss` (déterministe : ce livre n'a pas d'artwork).

Option de robustesse en plus (si voulu) : dans `published_without_cover`, remplacer
`cover_probe_at IS NULL` par `(cover_probe_at IS NULL OR cover_probe_at < <now - 7 jours>)`
pour donner une seconde chance aux vrais négatifs.

**Tests :**
- publication qui lève → `mark_miss` non appelé, `counts["missed"]` non incrémenté (ou `errors` séparé) ;
- rendu vide → `mark_miss` appelé ;
- rendu qui lève → pas de marque.

**Commit** : `fix(api): ne pas exclure un livre pour toujours sur une erreur transitoire du sweep`

---

## Phase 1 - Fiabilité

### Tâche 4 : flag d'activation / observabilité du worker

**Fichiers :** `api/config.py`, `api/app_lifecycle.py:114-117`, `api/cover_studio_worker.py`

- Ajouter `cover_studio_enabled` (défaut `True`) et `cover_studio_interval_s` (défaut 60) dans `config.py`, sur le modèle des `*_enabled` existants.
- `app_lifecycle.py` : ne démarrer que si `settings.cover_studio_enabled` ; exposer `status()` (compteurs du dernier passage) comme `listen_retention`.
- Logger un résumé par passage : `studio cover sweep: published=%d missed=%d errors=%d`.
- Test : worker non démarré quand le flag est faux.

### Tâche 5 : tests manquants du worker et du rendu

**Fichiers :** `tests/test_cover_studio_worker.py`, `tests/test_cover_studio.py`

- worker : course SELECT→UPDATE (Tâche 2), échec transitoire (Tâche 3), marquage réel en base SQLite.
- `cover_studio` : `render_cover(template_id inconnu) == b""`, titre emoji/CJK, déterminisme inter-processus.
- `_draw_fitted_plain` : titre « La nuit : tome 2 » → vérifier que la couleur accentuée reste sur le bon mot (voir Tâche 8).

---

## Phase 2 - Qualité / perf / UX

### Tâche 6 : bornes avant ffmpeg (decompression bomb)

`api/usecases/covers.py:138` : après la signature PNG, lire l'IHDR (`struct.unpack(">II", data[16:24])`) et refuser > 4096 px ou > 16 M pixels → `CoverValidationError`. Test : PNG 1×1 valide accepté, PNG déclaré énorme refusé.

### Tâche 7 : mapping d'erreur et atomicité de la publication générée

`api/usecases/covers.py:170-180` : ne mapper en 400 que les erreurs S3 attendues (`ClientError`), laisser le reste en 500 ; logger l'exception. Écrire la revue après la publication et, si `write_review` échoue, logger un état incohérent + test du retry idempotent.

### Tâche 8 : couleur accentuée alignée sur la ponctuation

`api/cover_studio.py:318-319, 378-384` : les tokens dessinés (`_typeset`) diffèrent de `prepared` (`title.split()`), donc les couleurs par mot glissent. Tokeniser une seule fois et porter la couleur sur le token de rendu.

### Tâche 9 : bornes du verrou de revue

`api/usecases/covers.py:154-180` : sortir `resize_image`/S3 du `review_lock` ; ne garder le verrou que pour relire-écrire le fichier de revue.

### Tâche 10 : perf du studio front

`web/src/pages/admin/CoverEditor.tsx:73-88` : debounce (~100 ms) ou `requestAnimationFrame` annulable pour les 16 vignettes, aperçu immédiat. Test vitest : les vignettes ne sont pas redessinées plus d'une fois par frame.

### Tâche 11 : mot plus long que la boîte

`web/src/pages/admin/coverCanvas.ts:70-92, 116-131` : césure forcée quand `minCqw` ne suffit pas. Test : « Anticonstitutionnellement » tient dans `box.w`.

### Tâche 12 : nits groupés

- `CoverEditor.tsx:97-116` : `finally { setBusy(false) }`.
- `usecases/covers.py:174-177` : réinitialiser `chosen_url` / `chosen_candidate`.
- `schemas/maintenance.py:29` vs `usecases/covers.py:15` : dériver le plafond de caractères du cap d'octets (ou commenter l'écart).
- `usecases/covers.py:130-133` : exiger `image/png` dans le data URL.
- `coverCanvas.ts:341` : utiliser `palette.text` pour l'auteur.
- `coverStudio.ts:136` : brancher ou supprimer `nextPaletteIndex`.
- `lib/api/admin.ts:135-148` : aligner `GeneratedCoverResult.book` sur la réponse réelle.
- `cover_jacket.py:136` : garde `if not lines`.
- `cover_studio.py:634-640` : logger l'exception au lieu de `return b""` muet.
- `scripts/generate_audiobook_covers.py:80-94` : repli jaquette avant `mark_miss`.

---

## Ordre d'exécution proposé

1. Phase 0 (Tâches 1-3) → branche `fix/covers-review-p0`, tests, PR.
2. Phase 1 (4-5) → `-p1`.
3. Phase 2 (6-12) → `-p2`, par ordre de risque : 6, 7, 8, 9, 10, 11, puis les nits.

Après chaque phase : `tsc --noEmit`, `npm run lint`, pytest du périmètre couvertures, puis revue avant merge.
