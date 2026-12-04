# OwnClipping Studio

The PC version of the OwnClipping Android app. It runs **locally on your Windows PC**, opens in your
browser, and turns a video link or a video file into short clips. The backend only listens on
`127.0.0.1`; nothing is hosted, nothing is uploaded, and there are no accounts.

> Only use videos you own or have permission to use.

## Install

Windows 10 or 11. Install these once:

| Tool | Command |
|---|---|
| Python 3.12 | `winget install -e --id Python.Python.3.12` |
| Node.js (LTS) | `winget install -e --id OpenJS.NodeJS.LTS` |
| FFmpeg + ffprobe | `winget install -e --id Gyan.FFmpeg` |
| Deno (YouTube needs it) | `winget install -e --id DenoLand.Deno` |

Then open a **new** PowerShell window (so `PATH` is refreshed) and check:

```powershell
.\scripts\check-tools.ps1
```

It prints the exact install command for anything that is missing. yt-dlp and all other libraries are
installed by the start script into `backend\.venv` and `frontend\node_modules`.

## Start

```powershell
.\scripts\start.ps1
```

The first start takes a few minutes (it installs the libraries). It then starts both servers and opens
<http://localhost:5173>. Press `Ctrl+C` in that window to stop. If PowerShell blocks the script:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

## How it works

1. **Source.** Paste a link (YouTube or another site that yt-dlp supports) or choose a video file on
   this PC. Only the title, length and picture are read; nothing is downloaded yet. A file is used where
   it is and never copied.
2. **Clips.** Auto Split (a clip length and a number of clips) or Manual (your own start and end times).
   Pick the picture: Original, Fit with blur, Follow the person or Center crop. A vertical video keeps
   its own picture.
3. **Style** (optional). An intro and an outro, and captions: written by the app (speech to text on
   this PC), typed by you, or none; five looks; editable lines; an `.srt` file if you want one.
   "Preview" renders a few seconds exactly as the clip will look.
4. **Results.** Progress for every clip, then play, download, delete, retry and "Open folder". Earlier
   jobs are listed under "Your jobs".

Finished clips are saved in `Videos\OwnClipping`.

### Downloads

For a link, only the chosen parts are downloaded (3 seconds of margin on each side), up to 1080p. When
the clips cover more than about 40% of the video, or there are more than 15, the whole video is
downloaded once instead. "Keep downloaded videos" keeps that download, so more clips from the same video
need no second download. A job that will not fit on the drive is refused before it starts.

You can close the app during a job: it continues the next time you start it.

### Captions

"Caption quality" chooses the speech model. It is downloaded once, checked, and then works offline.

| Choice | Model | Download | Use it for |
|---|---|---|---|
| Fast (base), the default | Whisper `base` | about 150 MB | clear speech, mostly English |
| Better for Urdu and Hindi (small) | Whisper `small` | about 490 MB | Urdu, Hindi, harder audio; about three times slower |

### Settings (top bar)

- **Video reader (yt-dlp):** shows the version and updates it. Also shows whether Deno was found.
- **Temporary files:** shows how much space they use and frees it. Kept downloads are only deleted when
  you tick that box. Finished clips are never touched. Leftovers are also cleaned at every start.

## Limits

- One heavy job at a time (making clips, writing captions or rendering a preview). The others wait.
- At most 100 clips per job. A video must be at least 1 second long.
- A live stream can be clipped after it has ended.
- No sign-in: private, members-only and age-restricted videos cannot be read, and the app never asks
  for cookies or passwords.
- Made for a PC without a strong graphics card: everything runs on the processor, at low priority so
  the PC stays usable. Long clips, 4K sources, "Follow the person" and captions take time.

## Troubleshooting

### A link does not work

| The app says | What to do |
|---|---|
| This video is private or was removed | Check that it plays in your browser without signing in. |
| This video needs a login | The app does not sign in. Download the video yourself if you may, and use the file. |
| This site is not supported | Try another link, or use a file from your PC. |
| yt-dlp may be out of date, or a link that used to work suddenly fails | Open **Settings** → **Update yt-dlp**, then try again. |
| No internet connection | Connect, then press retry. Finished clips are kept. |
| The download ended before the clip did | The connection dropped. Press retry. |

If the update button fails, update by hand while the app is closed:

```powershell
backend\.venv\Scripts\python.exe -m pip install -U "yt-dlp[default]"
```

Starting the app never puts an older yt-dlp back.

### Deno

YouTube needs a JavaScript runtime, and yt-dlp uses Deno. Without it some or all YouTube formats are
missing. Install it with `winget install -e --id DenoLand.Deno`, then close the app and open a **new**
PowerShell window before starting it again.

### The speech model will not download

- It needs internet once and enough free space (150 MB or 490 MB). The app says which one is missing;
  press "Write captions" again afterwards.
- A broken or interrupted download is thrown away and started again; it is checked against a known size
  and SHA-256 before it is used.
- To force a fresh download, close the app and delete the folder `data\models\faster-whisper-base` (or
  `faster-whisper-small`).
- The small face model for "Follow the person" also needs internet once. Without it those clips are
  center cropped.

### Ports in use

The app uses 5173 (the page) and 8000 (the backend). `start.ps1` stops and names the program when one of
them is taken, most often because the app is already running in another window: close that window.

To see who holds a port:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,5173 | Select-Object LocalPort, OwningProcess
Get-Process -Id <OwningProcess>
```

To run the backend on another port, set the variable before starting; the page follows it:

```powershell
$env:OWNCLIPPING_PORT = '8010'
.\scripts\start.ps1
```

### Other

- **"FFmpeg is missing"**: install it (table above) and open a new PowerShell window.
- **Not enough space**: free space on the drive shown, use "Clear temporary files", or choose fewer clips.
- **A clip failed**: "Retry" makes only the failed ones again. Details are in the window that runs the app.

## Limitations

- Urdu is drawn in a Naskh style, not Nastaliq.
- In intro and outro titles, a line that starts with an English word is laid out left to right, even if
  the rest is Urdu; start it with an Urdu word.
- One title that mixes Urdu and Hindi uses only one of the two fonts, so the other script shows boxes.
- The bundled fonts cover Latin, Urdu (Arabic) and Hindi (Devanagari); emoji and other scripts show boxes.
- Moving a caption line does not push its neighbours; where two overlap, the later one takes over.
- The caption editor shows start times in whole seconds (a time you do not change stays exact).
- Previews and new jobs wait while captions are being written.
- A custom "Part 2" teaser headline is the same on every clip except the last; only the default one counts up.
- With "Follow the person" the still and styled previews show a center crop; the real clips follow the speaker.
- Section downloads report no progress, so "Downloading" jumps when a part is done.
- A link that points straight at a video file has no known length and cannot be clipped; download it and
  use the file.
- Preview pictures of a link need internet and can take a few seconds the first time.
- Some sites only show a thumbnail instead of a player, and videos whose owner forbids embedding do not
  play on the Source screen (clips can still be made).
- `.mkv` and `.avi` source files may not play in the browser preview (clips can still be made).
- A link that stops answering is given up after about 30 seconds per attempt; a full download retries
  several times first.
- The "yt-dlp is out of date" hint relies on yt-dlp's wording; a new kind of error may only say that
  something went wrong.
- "Make more clips" with unchanged settings makes the same clips again, saved with " (2)" in the name.
- A local file's picture may show a placeholder for a moment the first time.
- `npm audit` reports issues inside the Histoire preview tool (development only; none in the app itself),
  and its build prints one note about its own code.

## Development

Frontend (`frontend\`):

```powershell
npm run lint
npm run type-check
npm run test
npm run build
npm run story:dev     # component previews (Histoire), light and dark
```

Backend (`backend\`):

```powershell
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy
.venv\Scripts\pytest
```

Environment variables: `OWNCLIPPING_PORT` (backend port), `OWNCLIPPING_DATA_DIR` (database, models,
temporary files; default `data\`), `OWNCLIPPING_OUTPUT_DIR` (finished clips; default `Videos\OwnClipping`).

```
frontend/   Vue 3 + TypeScript + Vite (design system, features, API client)
backend/    FastAPI (domain / application / infrastructure / api)
scripts/    start.ps1, check-tools.ps1
```

See `CLAUDE.md` for the architecture and rules, and `REFERENCE_EXPLANATION.md` for the task reports.
