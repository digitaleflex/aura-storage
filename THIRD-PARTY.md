# Third-party components

AURA Storage itself is proprietary (see `LICENSE`). It uses, runs or will use
the components below. Each remains under its own license; nothing in the AURA
license alters those terms.

Two integration modes matter for license obligations:

- **Separate service** — a container/process AURA talks to over HTTP, S3 or a
  Unix socket, unmodified. No copyleft obligation flows into AURA's own code.
- **In-tree dependency** — an imported library, bundled asset or copied source
  file. That component's license applies to the resulting work.

The rules and the intended use of each planned brick are in
[`docs/adr/ADR-0010-open-source-components.md`](docs/adr/ADR-0010-open-source-components.md).
`tests/test_third_party_manifest.py` fails when a dependency of
`api/requirements*.txt` or `web/package.json` is missing from this file.

## Runtime dependencies (in-tree, `api/requirements.txt`)

| Component | Version (pinned) | License | Obligation |
|---|---|---|---|
| FastAPI | 0.165.0 | MIT | Keep copyright notice |
| Uvicorn | 0.54.0 | BSD-3-Clause | Keep copyright notice |
| boto3 / botocore | 1.44.12 | Apache-2.0 | Keep notice; `NOTICE` if present |
| argon2-cffi | 25.1.0 | MIT | Keep copyright notice |
| psycopg | 3.3.9 | LGPL-3.0 | Dynamic use only; do not vendor or modify in-tree |
| psycopg-binary | 3.3.9 | LGPL-3.0 (+ libpq, PostgreSQL License) | Same as psycopg |
| psycopg-pool | 3.3.3 | LGPL-3.0 | Same as psycopg |
| python-multipart | 0.0.34 | Apache-2.0 | Keep notice |
| Pillow | 13.0.0 | MIT-CMU (HPND) | Keep copyright notice |

## Test/CI dependencies (in-tree, `api/requirements-dev.txt`)

| Component | Version (pinned) | License | Obligation |
|---|---|---|---|
| pytest | 9.2.0 | MIT | Test-only |
| httpx | 0.29.0 | BSD-3-Clause | Test-only |
| pytest-timeout | 2.4.0 | MIT | Test-only |
| PyYAML | 6.0.4 | MIT | Test-only |
| openapi-spec-validator | 0.9.0 | Apache-2.0 | Test-only |
| pytest-cov | 7.1.0 | MIT | Test-only |
| ruff | 0.17.6 | MIT | Test-only (lint) |
| mypy | 2.4.1 | MIT | Test-only (type checking) |

## Frontend dependencies (in-tree, `web/package.json`)

| Component | License | Obligation |
|---|---|---|
| react, react-dom | MIT | Keep copyright notice |
| @tanstack/react-query, @tanstack/react-router | MIT | Keep copyright notice |
| jszip | MIT (dual GPL-3.0/MIT; MIT chosen) | Keep copyright notice |
| vite, @vitejs/plugin-react | MIT | Keep copyright notice |
| typescript | Apache-2.0 | Keep notice |
| @typescript/native (npm alias of TypeScript 7) | Apache-2.0 | Keep notice |
| @types/node, @types/react, @types/react-dom | MIT | Keep copyright notice |
| playwright, @playwright/test | Apache-2.0 | Keep notice; test tooling only |
| @axe-core/playwright | MPL-2.0 | Keep notice; file-level copyleft |
| vitest, @vitest/browser-playwright, @vitest/coverage-v8 | MIT | Keep copyright notice |
| eslint, @eslint/js, eslint-plugin-react-hooks, typescript-eslint, globals | MIT | Keep copyright notice |
| storybook, @storybook/addon-a11y, @storybook/addon-docs, @storybook/addon-mcp, @storybook/addon-vitest, @storybook/tanstack-react, @chromatic-com/storybook | MIT | Keep copyright notice |

## Infrastructure (separate services, unmodified)

| Component | License | Mode | Obligation |
|---|---|---|---|
| SeaweedFS | Apache-2.0 | Container; S3 + filer API | Attribution in this file only |
| Traefik | MIT | Container; reverse proxy | Attribution only |
| PostgreSQL | PostgreSQL License | Container; catalogue | Attribution only |
| Swagger UI | Apache-2.0 | Container | Attribution only |

## Planned components (not integrated yet)

| Component | License | Intended mode | Constraint |
|---|---|---|---|
| ffmpeg-normalize | MIT | In-tree wrapper around the ffmpeg binary | ffmpeg stays a separate program |
| VMAF | BSD-2-Clause-Patent | Separate binary for video quality | None |
| hls.js | Apache-2.0 | In-tree, self-hosted | No CDN |
| Chromaprint (`fpcalc`) | LGPL-2.1 | Separate binary | Never link in-tree |
| faster-whisper / Whisper model | MIT | In-tree or separate process | Model license checked at integration |
| Silero VAD | MIT | In-tree | Keep notice |
| Workbox | MIT | In-tree modules | Keep notice |
| idb-keyval | Apache-2.0 | In-tree | Keep notice |
| py-fsrs / ts-fsrs | MIT | In-tree | Keep notice |
| pywebpush | MPL-2.0 | In-tree, unmodified | File-level copyleft |
| wavesurfer.js | BSD-3-Clause | In-tree | Keep notice |
| markdown-it-py / nh3 | MIT | In-tree | Keep notice |
| WeasyPrint | BSD-3-Clause | In-tree | Keep notice |
| sse-starlette | BSD-3-Clause | In-tree | Keep notice |
| Meilisearch | MIT | Separate service if PostgreSQL FTS is not enough | None |
| Umami | MIT | Self-hosted separate service | No third-party analytics |
| GrowthBook | MIT | Self-hosted separate service if needed | None |
| Ollama | MIT | Separate service for a local model | None |
| ClamAV | GPL-2.0 | Separate sidecar, scanned over `clamd` socket | Never link `libclamav` into `api/` |
| restic | BSD-2-Clause | Separate binary for backups | None |
| rclone | MIT | Separate binary for offsite copy | None |
| Authelia | Apache-2.0 | Separate container in front of Traefik | None |
| Casbin (pycasbin) | Apache-2.0 | In-tree library | Keep notice |

## Explicitly out of scope

AGPL-3.0 components (MinIO, Garage, SFTPGo, Nextcloud, Seafile, Pydio) must
never be copied, imported or modified inside this repository. They may only be
run as separate, unmodified services. If that ever changes, the license
decision in `docs/DECISIONS.md` (ADR-006) must be revisited first.
