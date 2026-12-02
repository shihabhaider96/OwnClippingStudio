# Reference Explanation

Task reports, newest first.

## Fix: Task 1 follow-ups  (2026-12-02)

### Summary
Replaced the `httpx2` test dependency with the official `httpx`, made yt-dlp a single
venv-package dependency, and re-verified the real tool check and `/api/health`.

### Changes
- **httpx2 removed.** `requirements-dev.txt` now pins `httpx==0.29.0`; `httpx2` and its
  `httpcore2` were uninstalled from the venv. Starlette's TestClient warns that `httpx` is
  deprecated in favour of `httpx2`; it is silenced by one narrow `filterwarnings` entry in
  `backend/pyproject.toml` (matches only that message and `StarletteDeprecationWarning`).
  Note: that warning comes from Starlette itself, so you may want to revisit this later.
- **yt-dlp.** `check-tools.ps1` checks the package inside `backend/.venv` (via the venv Python).
  Before the venv exists it prints `[pending]` (not an error). `start.ps1` runs the check a second
  time after installing dependencies, so the package is verified. The PATH `yt-dlp` requirement
  and the winget hint were removed (also in README).
- **Real results (fresh shell):** Python 3.12.10, Node v26.14.0, FFmpeg 9.1, ffprobe 9.1,
  yt-dlp 2026.11.23, all ok. `start.ps1` started both servers; `/api/health` returned
  `ffmpeg`, `ffprobe` and `yt-dlp` all `available: true` (also through the Vite proxy, HTTP 200).
- Backend ruff, mypy, pytest (10) and frontend lint, type-check, test (6), build all pass.

### Dependency audit (all official, names and project URLs checked in the package metadata)
| Package | Project URL |
|---|---|
| fastapi 0.165.0 | https://github.com/fastapi/fastapi |
| uvicorn 0.55.0 | https://github.com/encode/uvicorn (uvicorn.dev) |
| yt-dlp 2026.11.23 | https://github.com/yt-dlp/yt-dlp |
| pytest 9.2.0 | https://github.com/pytest-dev/pytest |
| httpx 0.29.0 | https://github.com/encode/httpx |
| ruff 0.17.6 | https://github.com/astral-sh/ruff |
| mypy 2.4.1 | https://github.com/python/mypy |
| pinia, vue, vue-router, vue-i18n | github.com/vuejs/pinia, vuejs/core, vuejs/router, intlify/vue-i18n |
| @vitejs/plugin-vue, @vue/test-utils, @vue/tsconfig, eslint-plugin-vue, vue-tsc | github.com/vitejs/vite-plugin-vue, vuejs/test-utils, vuejs/tsconfig, vuejs/eslint-plugin-vue, vuejs/language-tools |
| vite, vitest | github.com/vitejs/vite, vitest-dev/vitest |
| histoire, @histoire/plugin-vue | github.com/Akryum/histoire |
| eslint, @eslint/js, eslint-config-prettier, prettier | github.com/eslint/eslint, prettier/eslint-config-prettier, prettier/prettier |
| typescript, typescript-eslint, @types/node, jsdom | github.com/microsoft/TypeScript, typescript-eslint/typescript-eslint, DefinitelyTyped/DefinitelyTyped, jsdom/jsdom |

No other look-alike packages found in `requirements*.txt` or `package.json`.

### Files changed
`backend/requirements-dev.txt`, `backend/pyproject.toml`, `scripts/check-tools.ps1`,
`scripts/start.ps1`, `README.md`, `CLAUDE.md`, `REFERENCE_EXPLANATION.md`.

### Suggested commit message
`fix: use official httpx, check yt-dlp as venv package`

## Task 1: Project setup  (2026-12-02)

### Summary
Created the frontend and backend skeletons, the tool-check and one-command start scripts, the
SQLite migration setup, a health endpoint that reports ffmpeg/ffprobe/yt-dlp, four placeholder
screens with a step indicator, and the README. Frontend lint, type-check, tests, build and the
Histoire story build pass. Backend ruff, mypy and pytest pass. Backend and Vite proxy were also
started for real and `/api/health` answered through both.

### What was implemented
- **Frontend** (Vue 3, TS strict, Vite, Pinia, Vue Router, vue-i18n, Histoire, Vitest, ESLint,
  Prettier). Vite proxies `/api` to `127.0.0.1:8000`.
- **Design tokens** (`tokens.css`, light + dark) and the first reusable components: AppShell,
  PrimaryButton, SecondaryButton, StepIndicator, EmptyState, each with Histoire stories.
- **Four placeholder views** (Source, Clip Settings, Style, Results) with routes, texts from
  `en.json`, stories, and the "Only use videos you own..." note on Source. The step indicator,
  Back and the single primary button live in `App.vue`, so they sit in the same place on every screen.
- **Health**: `/api/health` returns `{status, tools: {ffmpeg, ffprobe, yt-dlp}}` with
  availability, version and path. The frontend `healthStore` and `BackendStatus` show connection
  state and missing tools in the top bar.
- **Backend** layers: `domain/tools.py` (pure version parsing), `application/check_tools.py`
  (use case with injected probe), `infrastructure/tool_probe.py` and `database.py`, `api/health.py`.
- **SQLite**: forward-only numbered `.sql` migrations, version kept in `PRAGMA user_version`, each
  migration atomic. `0001_create_jobs.sql` creates empty `jobs` and `clips` tables.
- **Scripts**: `check-tools.ps1` (Python 3.12, Node, FFmpeg, ffprobe, yt-dlp with winget
  commands), `start.ps1` (venv + dependency install when changed, starts both servers, opens browser,
  stops both on exit).
- `.gitignore`, `README.md`.

### Files created
- `.gitignore`, `README.md`, `REFERENCE_EXPLANATION.md`
- `scripts/start.ps1`, `scripts/check-tools.ps1`
- `backend/`: `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `app/` (`main.py`,
  `__main__.py`, `config.py`, `domain/tools.py`, `application/check_tools.py`,
  `infrastructure/tool_probe.py`, `infrastructure/database.py`,
  `infrastructure/migrations/0001_create_jobs.sql`, `api/health.py`, `api/schemas.py`),
  `tests/` (`test_tools.py`, `test_database.py`, `test_health.py`)
- `frontend/`: config files (`package.json`, lock file, `vite.config.ts`, `histoire.config.ts`,
  `histoire.setup.ts`, tsconfigs, `eslint.config.js`, `.prettierrc.json`), `index.html`, and
  `src/` (`main.ts`, `App.vue`, `i18n.ts`, `locales/en.json`, `router/`, `core/api/client.ts`,
  `core/design-system/` tokens, base styles and 5 components with stories, `features/health/`,
  and four view folders with stories) plus tests.

### Files changed
- None besides the new files above. `CLAUDE.md` Project Status and roadmap were updated.

### Design decisions
- **Dev port 5173.** The app opens at `http://localhost:5173` (Vite default) instead of plain
  `http://localhost`, because port 80 needs elevated rights on Windows.
- **yt-dlp is a Python package** used as a library, so `/api/health` reports the installed package
  version (path is null). `check-tools.ps1` checks that package in the venv (changed in the follow-up fix).
- **Migrations via `PRAGMA user_version`**: no extra table, atomic per file, trivially testable.
- **Step flow in `App.vue`**: navigation is derived from the route, so no store is needed yet.
- **`httpx2`** is used for FastAPI's test client because `httpx` triggers a deprecation warning.
- **Dependency versions are pinned** exactly (`npm --save-exact` plus lock file; `==` in requirements).
- Task 1 adds only the five components the shell needs; the rest of the Section 5 set comes in Task 2.
- Dark theme: `.dark` class (Histoire toggle) or the OS setting; `.light` forces light.

### How to test (step by step on the PC)
1. Open a new PowerShell in the project folder and run `.\scripts\check-tools.ps1`. Install anything
   marked missing with the printed winget command, then open a new PowerShell.
2. Run `.\scripts\start.ps1`. The browser opens `http://localhost:5173` on the Source screen.
3. Click Continue through Clips, Style and Results; Back works; on Results the button says "Start over".
4. The top bar says "Backend connected", or lists missing tools in red.
5. Open `http://127.0.0.1:8000/api/health` to see the tool versions.
6. Stop with Ctrl+C. In `frontend\` run `npm run story:dev` to see the components in light and dark.
7. Run the checks: frontend `npm run lint`, `npm run type-check`, `npm run test`, `npm run build`;
   backend (venv active) `ruff check .`, `mypy`, `pytest`.

### Known issues / limitations
- On this machine ffmpeg, ffprobe and the yt-dlp command are not installed, so `/api/health` showed
  them as unavailable and `check-tools.ps1` correctly exited with code 1. Because `start.ps1` runs that
  check first, it will refuse to start until they are installed. `start.ps1` itself was only syntax-checked
  here; the same steps were run by hand (backend, Vite proxy, health call).
- Python 3.12 was installed with winget during this task. It is not on PATH until a new shell is opened.
- After `npm audit fix`, `npm audit` still lists 12 issues, all inside Histoire's dependency tree (dev tooling only, never in
  the built app). The only fix is `--force`, which downgrades Histoire to 0.17, so it was not applied.
- Histoire's story build prints a bundler note about its own setup code; the build succeeds.
- Stories contain sample text strings (demo data only); all app UI text is in `en.json`.

### Suggested commit message
```
feat: project setup with Vue frontend, FastAPI backend and start scripts
```
