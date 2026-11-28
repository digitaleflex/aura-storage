# Garde-fou d'imports d'architecture (#331, ADR-0004)

## Règle exécutée

`python3 scripts/check_architecture_imports.py` parcourt `api/` et refuse tout
import **au niveau module** de `api.main` (ou `.main`) en dehors de `main.py`.

Un import différé dans une fonction est autorisé : c'est le mécanisme utilisé
par les routeurs extraits (`_main()`) pour rester importables avant la fin de
l'initialisation du composition root, tout en résolvant les helpers historiques
à l'appel.

Le contrôle est une étape bloquante de `.github/workflows/quality.yml`.
`tests/test_architecture_guard.py` prouve qu'il échoue sur un fixture invalide
et qu'il passe sur un import différé légitime.

## Exceptions

Aucune exception permanente. Si un module doit légitimement réutiliser un
helper de `main`, l'importer dans la fonction concernée et documenter pourquoi
dans le commentaire du helper. Une exception temporaire doit être datée et
portée par une issue de retrait.

## Diagnostic

```bash
python3 scripts/check_architecture_imports.py
# Architecture import violations:
#   api/routes_x.py:12: top-level import from main
```

Corriger en déplaçant l'import dans la fonction ou en extrayant le helper vers
un module neutre (`api/normalizers.py`, `api/object_query.py`, ...).
