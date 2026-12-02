# OwnClipping Studio

PC version of the OwnClipping Android app. It runs **locally on your Windows PC** and turns a
video link or file into short clips. The backend only listens on `127.0.0.1`; nothing is hosted
or uploaded.

> Only use videos you own or have permission to use.

## Requirements (Windows 10/11)

| Tool | Install |
|---|---|
| Python 3.12 | `winget install -e --id Python.Python.3.12` |
| Node.js (LTS) | `winget install -e --id OpenJS.NodeJS.LTS` |
| FFmpeg + ffprobe | `winget install -e --id Gyan.FFmpeg` |
| yt-dlp | installed automatically into `backend/.venv` (Python package) |

After installing, open a **new** PowerShell window so `PATH` is refreshed. Check everything with:

```powershell
.\scripts\check-tools.ps1
```

It prints the exact install command for anything that is missing.

## Run

```powershell
.\scripts\start.ps1
```

This creates `backend\.venv`, installs backend and frontend dependencies when needed, starts both
servers and opens <http://localhost:5173>. Press `Ctrl+C` to stop. If PowerShell blocks the script,
run it once as `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1`.

- Frontend (Vite): <http://localhost:5173>, proxies `/api` to the backend
- Backend (FastAPI): <http://127.0.0.1:8000>, health check at `/api/health`
- Local data (jobs database, temp files, clips, models): `data\` (git-ignored)

## Development

Frontend (`frontend\`):

```powershell
npm run lint
npm run type-check
npm run test
npm run build
npm run story:dev     # Histoire component previews (light + dark toggle)
```

Backend (`backend\`, with the venv active: `.venv\Scripts\Activate.ps1`):

```powershell
ruff check .
ruff format --check .
mypy
pytest
```

## Project layout

```
frontend/   Vue 3 + TypeScript + Vite (design system, features, API client)
backend/    FastAPI (domain / application / infrastructure / api)
scripts/    start.ps1, check-tools.ps1
```

See `CLAUDE.md` for the architecture and rules, and `REFERENCE_EXPLANATION.md` for task reports.
