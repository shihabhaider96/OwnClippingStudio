# CLAUDE.md: OwnClipping Studio (PC web app)

> Read this file fully at the start of EVERY task. It explains what this project is, how it
> must be built, and what is done so far. After EVERY task, update the "Project Status" section.

---

## 1. Your Role

Act as a **senior full-stack engineer with ~20 years of experience** (Vue + Python + FFmpeg).
- Plan first, then implement cleanly. Production quality, no hacks, no leftover TODOs.
- Keep it simple. No over-engineering, no unnecessary libraries.
- Never break existing features. Verify that everything builds, lints and passes tests.
- If a requirement is unclear or conflicts with another rule, stop and ask.

---

## 2. What the App Does

**OwnClipping Studio** is the PC version of the OwnClipping Android app. It runs **locally on
the developer's own Windows PC** and is opened in the browser at `http://localhost`.

The user gives a **video link** (YouTube or other sites supported by yt-dlp, including long
videos of 1-3 hours and finished live streams) **or** a video file from the PC. The app turns
it into short clips, exactly like the Android app:

1. **Source**: paste a link (or pick a file). The app reads title, duration and thumbnail first,
   WITHOUT downloading the whole video.
2. **Clip Settings**: Auto Split (clip length chips 15/30/45/60/90s + Custom, clip count chips
   2/5/10/15/20 + stepper + "Use all") or Manual (start/end on a timeline). Output format:
   Original, Fit with blur (default vertical), Follow the person, Center crop, plus crop position.
3. **Style** (optional): intro templates (Hook text, Title card, Zoom punch-in, Fade in), outro
   templates (Follow for more, Part 2 teaser, Fade out), captions (auto with Whisper, editable,
   style templates Classic / Bold pop / Word highlight / Boxed), optional .srt.
4. **Processing + Results**: progress per clip, cancel, retry failed, play, download, delete,
   "Open folder".

### Download rule (speed first, storage is not a concern on this PC)
**Sections are the default** because they are fastest: download only each clip range (yt-dlp
`--download-sections`, 3 s of padding for clean cuts) and delete the temp file when the clip is done.
If the chosen clips cover **more than about 40% of the video, or there are more than about 15 clips**,
download the full video **once** and cut all clips from it. The setting **"Keep downloaded videos"**
(default off) keeps that full download in `data/cache`, so later clips from the same video need no new
download. Still check free disk space before a job and refuse to start one that will not fit.

### Reference implementation
The Android app's source is on this PC at `C:\Users\Lenovo\StudioProjects\OwnClipping`
(**read only, never change it**). Domain rules (crop path, smoothing, naming, caption segmentation,
template timing) are ported from there with the same test cases. Style and captions (Tasks 7-8) must
read the matching Android files first.

### Hard limits
- **Local only.** The backend listens on `127.0.0.1` only. No public hosting, no deployment,
  no user accounts, no cloud services, no paid APIs.
- **Free and open-source tools only** (FFmpeg, yt-dlp, faster-whisper, MediaPipe/OpenCV, etc.).
- **No YouTube cookies or login.** Never ask for or store the user's account credentials.
- Show a short, calm note on the Source screen: "Only use videos you own or have permission to
  use." (YouTube's Terms of Service do not allow downloading in general.)

---

## 3. Tech Stack

| Area | Choice |
|---|---|
| Frontend | Vue 3 (Composition API, `<script setup>`) + TypeScript + Vite |
| State | Pinia (one store per feature = single source of truth) |
| Routing | Vue Router |
| UI texts | vue-i18n (`src/locales/en.json`), no hardcoded text |
| Styling | Own design system: CSS variables for tokens + own components (no UI kit) |
| Component previews | Histoire (every component has stories, light + dark) |
| Frontend tests | Vitest + Vue Test Utils |
| Backend | Python 3.12 + FastAPI + Uvicorn |
| Live progress | Server-Sent Events (SSE) |
| Jobs | One in-process job runner, jobs stored in SQLite (survive restart) |
| Download | yt-dlp (Python package, kept up to date) |
| Video processing | FFmpeg (filters for crop, blur, overlays; libass for captions) |
| Face tracking | MediaPipe Face Detection (or OpenCV DNN), CPU |
| Speech to text | faster-whisper (MIT), `base` or `small`, on the graphics card or int8 on CPU, downloaded once |
| Backend tests | pytest |
| Lint/format | ESLint + Prettier (frontend), Ruff + mypy (backend) |
| IDE | VS Code (Android Studio does not support Vue well) |

The PC: Intel i5-4570 (4 cores, 4 threads, AVX2), 16 GB RAM, NVIDIA Quadro P1000 4 GB (Pascal, compute
capability 6.1, about 3.4 GB free while Windows runs), driver 582.67 (CUDA 13.0). Windows 10.
Everything must still work on the processor alone.

| Area | Rule |
|---|---|
| Folders | Clips `F:\OwnClipping\Clips`, work folder (models, cache, temp, thumbnails) `F:\OwnClipping\Data`; both changeable in Settings; without drive F `Videos\OwnClipping` and `data/`. `jobs.db` stays in `data/`. |
| GPU | Every use has an automatic CPU fallback. One GPU-heavy thing at a time through the shared `HeavySlot` (also for any later AI model). CTranslate2 uses `int8_float32` or `int8`, never `float16`. CUDA libraries are pip packages in the venv, never installed system-wide. |
| NVENC | Decided 2026-12-04: export stays on the processor (libx264). FFmpeg 9.1 needs driver 610+ and R580 appears to be the last branch for this card. Keep the NVENC code and its fallback; add nothing for it. |

Use the latest stable versions, pinned (`package.json` lock file, `requirements.txt` / `uv.lock`).

---

## 4. Architecture

### Folders
```
frontend/
  src/
    core/design-system/   tokens.css, components/ (all reusable UI), stories
    core/api/             typed API client + SSE helper (the ONLY place that calls the backend)
    core/utils/           time formatting, etc.
    features/source/      store, view, components
    features/clip-settings/
    features/style/
    features/results/
    locales/en.json
    router/
backend/
  app/
    domain/               pure Python: models, rules, split math, validation, crop path,
                          caption segmentation, template timing (NO FFmpeg/HTTP imports)
    application/          use cases (one action each)
    infrastructure/       yt-dlp, FFmpeg, whisper, face detection, SQLite, file storage
    api/                  FastAPI routers + request/response schemas
  tests/
scripts/                  start.ps1 (one command to run everything), check-tools.ps1
```
Dependency direction: `api → application → domain ← infrastructure`. Domain stays pure and
fully unit-tested. Port the domain rules from the Android app's ideas (split math, validation,
smoothing, safe area, part numbering, caption segmentation), do not invent new behaviour.

### Single Source of Truth
- Backend: the job table in SQLite is the truth for every job and clip state.
- Frontend: each feature has one Pinia store. Components only read state and emit events.
  Views connect stores to presentational components (props in, events out).
- Progress comes only from the SSE stream, throttled to max ~2 updates/second.

---

## 5. Code Rules (Non-Negotiable)

1. **No hardcoded UI text.** Every text in `locales/en.json`, with pluralization for counts.
2. **No hardcoded colors, spacing, radius, font sizes.** Only CSS variables from `tokens.css`
   (light + dark theme). Components never use raw hex values or px font sizes.
3. **Every component has Histoire stories** with its states (default, disabled, loading, error),
   in light and dark.
4. **Every function has a comment**: JSDoc/TSDoc in TypeScript, docstrings in Python. Explain
   *why* when the logic is not obvious.
5. **Reusable components only.** Screens never style buttons/cards/inputs inline. Required base
   set: PrimaryButton, SecondaryButton, TextButton, IconButton, AppCard, SectionHeader,
   TextField, TimeInput (h:mm:ss), ChipSelector, SegmentedSelector, OptionCard, NumberStepper,
   ProgressCard, EmptyState, ErrorState, LoadingState, InfoHint, ConfirmDialog, VideoThumbnail,
   ClipListItem, TimelineRange, AppShell (top bar + content + bottom action bar).
6. **One primary button per screen**, in the same place on every screen.
7. Small focused files. Typed everything (TypeScript strict, Python type hints + mypy).
8. Errors are handled, never swallowed. Friendly messages that say what went wrong and how to fix it.
9. No warnings, no unused code, no commented-out code.
10. Accessibility: keyboard navigation, visible focus, labels, WCAG AA contrast.

## 6. UX Rules
Same as the Android app: the user understands each screen in 5 seconds; smart defaults so the
main button works at once; one-line helper under every option; Hick's, Fitts's, Jakob's,
Von Restorff, Goal-Gradient and Peak-End laws. Desktop layout: settings on the left, a large
live preview on the right; a step indicator (Source → Clips → Style → Results) at the top.

## 7. Performance Rules
- All heavy work (yt-dlp, FFmpeg, whisper, face detection) runs in the job runner, never in a
  request handler. One heavy job at a time; FFmpeg and whisper limited to (CPU cores - 1) threads
  and started at below-normal priority so the PC stays usable.
- Throttle progress events (max ~2/s). The UI only re-renders the changed parts.
- Temporary files in one temp folder, cleaned up after each clip and on startup.

---

## 8. Workflow Rules for Every Task

1. Read this CLAUDE.md and `REFERENCE_EXPLANATION.md` first.
2. Work only on the git branch **`shihabb`**. Do not commit or push; the developer does that.
3. Do only the task you were given.
4. Before finishing: frontend `npm run lint`, `npm run type-check`, `npm run test`,
   `npm run build`; backend `ruff`, `mypy`, `pytest`. All must pass.
5. Self-review against Sections 5, 6 and 7.
6. Write the task report at the TOP of `REFERENCE_EXPLANATION.md` (format below).
7. Update "Project Status" and the roadmap in this file.
8. In chat, give only a short summary.

### Safety rule for real tests (non-negotiable)
When you run the real backend or real jobs (yt-dlp, FFmpeg) for testing, **NEVER use the developer's
running app.** Port 8000 in use means it is the developer's app: leave it alone, never send requests to
it. Instead start a test backend on another port (for example 8765) with a separate temporary data folder
(`OWNCLIPPING_DATA_DIR`) and a temporary output folder (`OWNCLIPPING_OUTPUT_DIR`), and delete both and stop
that server afterwards. Never write to the real `Videos\OwnClipping` folder or to the real `jobs.db`.
Automated tests use fakes and temporary folders only.

All test downloads and scratch files go on drive F, in `F:\OwnClipping\TestScratch` (never on C), and are
deleted at the end of the task. Never write to the real `F:\OwnClipping\Clips` or `F:\OwnClipping\Data`.

### Report format
```
## Task <n>: <title>  (<date>)
### Summary
### What was implemented
### Files created
### Files changed
### Design decisions
### How to test (step by step on the PC)
### Known issues / limitations
### Suggested commit message
```

---

## 9. Roadmap

| # | Task | Status |
|---|---|---|
| 1 | Project setup: frontend + backend skeleton, tool checks, one-command start | ✅ |
| 2 | Design system: tokens, all reusable components, Histoire stories | ✅ |
| 3 | Source step: link + file, metadata without download, preview | ✅ |
| 4 | Clip Settings: auto split, manual timeline, output formats, crop preview | ✅ |
| 5 | Processing engine: section download, FFmpeg framing, face tracking, jobs, progress | ✅ |
| 6 | Results: progress, play, download, delete, retry, open folder, cleanup | ✅ |
| 7 | Style: intro/outro templates with preview | ✅ |
| 8 | Captions: faster-whisper, editor, caption styles, .srt | ✅ |
| 9 | Polish + testing: edge cases, long videos, live streams, README | ✅ |
| 10 | Storage on drive F, graphics card speed-up for captions (export stays on the processor) | ✅ |
| 11 | Find moments: local transcript + local model pick self-contained clips; AI hook and cold open | ✅ |
| 12 | Shorts thumbnails: best frame per clip, big text, four looks, editor on Results | ✅ |

Status: ⬜ Not started · 🟡 In progress · ✅ Done

---

## 10. Project Status (update after every task)

**Current task:** none; Shorts thumbnails (Task 12) is done. Open: short or calm Urdu videos may still give only
one moment.
**Last completed work:** Task 12 Shorts thumbnails (2026-12-12). Before that: Find moments fixes (2026-12-12): never-empty list with "Possible moments" and "Show more",
fair review scoring (change on the first score), repeatable results (`moment_results`, seed 0), `my_language` and
`hide_bad_words` app settings, bad word masking, `length_seconds`. Before that: Task 11 Find moments, real run finished after a power cut (2026-12-12): English link and
Urdu files searched, clips made with AI hook, cold open and captions; models are in `F:\OwnClipping\Data\models`.
**Overall state:** The app is complete and runs. Frontend and backend lint, type-check, tests, build and
`story:build` pass. Export still uses the processor. Open limitations are listed in README.md.

### What works now
- `scripts/check-tools.ps1` (Python 3.12, Node, FFmpeg, ffprobe on PATH; yt-dlp is checked as a package in `backend/.venv`; winget hints) and
  `scripts/start.ps1` (venv + deps, starts both servers, opens http://localhost:5173).
- Frontend: Vue 3 + TS strict + Vite + Pinia + Vue Router + vue-i18n + Histoire + Vitest, ESLint/Prettier.
  Vite proxies `/api` to 127.0.0.1:8000. `tokens.css` (light/dark via `light-dark()`, spacing, radius,
  shadows, type scale, focus ring). All Section 5 components plus StepIndicator and ThemeToggle in
  `core/design-system/components`, each with light+dark stories (via `story/ThemePair.vue`).
  Theme: follows the OS, toggle in the top bar (`core/theme/themeStore.ts`, saved in localStorage).
  Each view renders `features/shell/StepScreen.vue` (AppShell + step indicator + Back + the one
  primary button) and fills its `settings` / `preview` slots. Health store + BackendStatus in the top bar.
  Helpers: `core/utils/time.ts` (formatTime/parseTime), `core/utils/range.ts` (clamp/moveHandle).
- Backend: FastAPI on 127.0.0.1:8000, `GET /api/health` (ffmpeg/ffprobe/yt-dlp status), SQLite with
  numbered migrations (`PRAGMA user_version`; `0001_create_jobs.sql` creates empty jobs and clips tables).
- Source step (Task 3): `POST /api/source/link` (yt-dlp metadata, nothing downloaded), `POST /api/source/file/pick`
  (native Windows file dialog via tkinter; file is used in place, never copied), `POST /api/source/file` (by path),
  `GET /api/source` (session, survives reload), `DELETE /api/source`, `GET /api/source/file` (range streaming of the chosen
  file only), `POST /api/tools/yt-dlp/update`. Errors are `{error: {code, detail}}`; the frontend maps each code to text.
  Backend: `domain/source.py`, `application/source_use_cases.py` + `source_ports.py`, infrastructure `ytdlp_reader.py`,
  `media_probe.py` (ffprobe), `ytdlp_update.py`, `file_picker.py`, `source_repository.py` (migration `0002`).
  Frontend: `core/api/sourceClient.ts`, `features/source/` (store, view, LinkInput, SourceCard, SourcePreview,
  SourceErrorState). YouTube preview = official `youtube-nocookie.com` iframe; local files play from the backend.
  `StepScreen` takes `primaryLabel` / `primaryDisabled`. Live streams (live now) block "Next: Choose clips".
- Clip Settings step (Task 4): `GET/PUT /api/clip-settings` (saved per video in SQLite, migration `0003`),
  `GET /api/preview/frame` (ONE ffmpeg frame from the stream URL, framed by `domain/framing.py`). Rules live in
  `domain/clip_settings.py` and are mirrored in `features/clip-settings/splitMath.ts`; both are tested with
  `shared/clip-split-cases.json`. Frontend: `clipSettingsStore.ts`, `ClipSettingsView` + panels, `PositionSlider`.
  `Source` has `width/height/is_vertical`; vertical videos only offer "Original".
- Processing engine (Task 5): `POST /api/jobs` (needs a chosen video + saved clip settings), `GET /api/jobs/latest`,
  `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, `GET /api/jobs/{id}/events` (SSE), `GET/PUT /api/app-settings`
  (`keep_downloads`). One job at a time; jobs and clips live in SQLite (migration `0004`) and resume after a restart.
  Pipeline = list of steps in `app/runtime.py` (`AcquireMedia` -> `FindSpeaker` -> `RenderClip`); Style is drawn inside
  `RenderClip`. Output: `Videos\OwnClipping\<title>_clip<n>.mp4` (env `OWNCLIPPING_OUTPUT_DIR` overrides it, tests
  use `data/output`). Face detection: MediaPipe Tasks, model downloaded once to `data/models`. Domain ports of the Android
  CropPath/PlanCropPath/SubjectTracking/VerticalFraming/ClipFileNamer rules are in `domain/crop_path.py`,
  `vertical_framing.py`, `clip_naming.py`. Frontend: `core/api/jobClient.ts`, `features/results/jobStore.ts` + `ResultsView`
  (simple progress view), `features/app-settings`, `SwitchField`.
- Results (Task 6): `GET /api/jobs/{id}/clips/{n}/file[?download=true]` (range streaming, output folder only),
  `.../thumbnail` (cached in `data/thumbnails`), `DELETE /api/jobs/{id}/clips/{n}` (clip row stays as `deleted`),
  `POST .../clips/{n}/retry` and `POST /api/jobs/{id}/retry`, `POST /api/jobs/{id}/open-folder[?position=n]`,
  `GET /api/storage`. Clips report `size_bytes` / `file_missing`. Use cases in `application/result_use_cases.py`.
  Frontend: `ResultsView` (processing + done states), `jobStore` actions, `SuccessBanner`, `ClipCard`,
  `VideoPlayerDialog`; `StepScreen` has `stay` and a `secondary` slot. Results' ONE primary button is "Open folder",
  secondary "Make more clips". `ClipStatus.is_made` (done or deleted) is what the runner skips and counts.
- Style step (Task 7): Clips ("Next: Add a style") -> Style (the "Create N clips" button) -> Results.
  `GET/PUT /api/style` (saved per video, migration `0005`, copied into `jobs.style`), `POST/DELETE /api/style/preview`,
  `GET /api/style/preview/{id}/events` (SSE) and `/file`. Rules ported from Android in `domain/{clip_style,
  template_catalog,style_timeline,safe_area,text_fit,part_numbering,style_animation,style_layout}.py`.
  `infrastructure/ffmpeg_style.py` builds one filter graph (zoom, hook text layer, cards, fades), so a styled clip is
  encoded once inside `RenderClip`. Fonts + OFL texts in `app/assets/fonts` (`LICENSES.md`), measured with Pillow.
  `application/style_preview.py` renders 540x960 previews on its own thread; `HeavySlot` is shared with the job worker
  (one heavy job at a time) and starting or retrying a job cancels the preview. Frontend: `core/api/styleClient.ts`,
  `features/style` (`styleStore` with the 800 ms preview debounce, `TemplateSection`, `StylePreviewPanel`).
- Captions (Task 8): `GET /api/captions`, `POST .../generate`, `/cancel`, `/own`, `/clips/{n}/lines`, `GET .../events`
  (SSE). Choices are `ClipStyle.captions`; lines are one `caption_session` record (migration `0006`) and are copied
  into `clips.captions` when a job starts, so exports never transcribe. Android rules in `domain/{captions,
  caption_segmenter,caption_editing,caption_layout,srt}.py`; `caption_pictures.py` decides what is on screen,
  `infrastructure/ass_subtitles.py` writes the ASS file that `ffmpeg_style.py` burns in (`ass`, `shaping=complex`).
  `application/caption_service.py` runs the job (own thread, shared `HeavySlot`, resumes after a restart).
  Speech to text: `whisper_worker.py` in its own process; it reads the WAV itself (faster-whisper's decoder breaks
  with current PyAV). Model in `data/models/faster-whisper-base`, downloaded by `whisper_model.py`. Frontend:
  `core/api/captionClient.ts`, `features/captions` (`captionStore`, section, status panel, editor dialog).
- Text fields are `dir="auto"` (`TextField`), so Urdu is typed right to left.
- Thumbnails: `FfmpegThumbnailMaker.thumbnail(key, video, duration, first_fraction)` tries the preferred moment
  (clips: middle, local source files: 10%) and skips almost-black frames (tiny gray frame, mean < 20/255), then
  tries 50/25/75/10/90%. A local file source reports `file_name`, `file_size_bytes`, `folder`, `file_path` and its
  `thumbnail_url` is `/api/source/file/thumbnail?v=<source id>`. On the Source step only one source looks chosen:
  choosing a file empties the link field, reading a link drops a file chosen before.
- Stopping: `CancelToken.cancel()` is only the Cancel button; `interrupt()` is the app closing, which leaves the job
  `queued` so `ResumeJobs` continues it (`main.run` closes open SSE streams after 2 s). `process.kill_tree` also
  stops yt-dlp's FFmpeg. Only exactly `<key>.<ext>` is a finished download (`download_plan.is_finished_download`).
- Urdu / Hindi text: `domain/text_script.py` picks Noto Naskh Arabic or Noto Sans Devanagari by script (Latin keeps
  Anton/Poppins/Bebas); `font_metrics.BundledFontMetrics` measures them with HarfBuzz (`uharfbuzz`). `drawtext`
  orders lines left to right (right-to-left lines get a Unicode embedding), shapes a line by its first letter (a
  Hindi line with a Latin start is drawn in two pieces) and cannot draw Nastaliq fonts.
- Automated WCAG AA check: `tokens.contrast.test.ts` reads `tokens.css` (light + dark) and asserts 4.5:1 text, 3:1 UI.
- Task 9: caption quality (`CaptionQuality` fast/better, migration `0007`, `ready_models`; one `Transcriber.open`
  session per caption job). `GET /api/temporary-files`, `POST .../clear`, `POST /api/tools/yt-dlp/update` in
  `api/maintenance.py` / `application/maintenance.py` (refused as `busy` while jobs or captions run; startup removes
  leftovers). `GET /api/jobs` = history (50). `POST /api/jobs` takes `source_id`. Frontend: `features/settings`,
  `JobHistoryList`, `useModalDialog` / `ModalDialog`, `useOnTabVisible`, `focusMainContent`, skip link and hidden h1.
- Children cannot outlive the app (`infrastructure/process_group.py`, Windows job object). FFmpeg inside yt-dlp has
  `-rw_timeout`. `OWNCLIPPING_PORT` moves backend and Vite proxy; `start.ps1` refuses a taken port.
- The database lives in `data/` (git-ignored); the work folder is `data/` only without drive F.
- Task 10, folders: `domain/storage.py`, `application/folders.py` (`FolderService`: startup choice, change, move with
  rollback), `infrastructure/{folder_system,folder_picker,storage_settings}.py`, routes in `api/storage.py`
  (`GET /api/folders`, `.../events` SSE, `POST .../pick`, `PUT .../clips`, `POST .../work`). `JobFolders(work, output,
  earlier_outputs)` is mutable; components get `lambda: folders.x`, never a copied path. A work folder is only used
  when empty or marked (`.ownclipping-work`). Clips are served from any folder used before.
- Task 10, graphics card: `GET/PUT /api/graphics`, `application/graphics.py`, `infrastructure/{gpu_probe,
  cuda_libraries,cuda_check}.py`. `FfmpegClipRenderer(scratch, use_gpu=...)` tries `h264_nvenc` (`NVENC_ARGUMENTS`,
  quality untested) and falls back to libx264; `ProcessTranscriber(gpu_compute)` runs whisper on CUDA with a CPU
  fallback. Frontend: `core/api/storageClient.ts`, `features/settings/{storageStore,FoldersSection,GraphicsSection}`.
- Task 11, Find moments: third mode on Clip Settings. `GET /api/moments?language&quality`, `POST .../find` (needs
  `allow_download` while models are missing), `/cancel`, `/select`, `PATCH .../{id}`, `GET .../sentences`,
  `.../events` (SSE). Domain: `sentences.py`, `moments.py` (limits, merge, ranking), `moment_prompt.py` (prompts,
  strict JSON schema and parsing), `moment_signals.py` (loudness, speech rate, reactions, "Most replayed", language
  vote), `cold_open.py`, `moment_job.py`. `application/{moment_service,moment_listening,moment_judging,
  moment_use_cases}.py`: one resumable search per video on its own thread, shared `HeavySlot`, saved after every
  10-minute transcript piece and every model window. Transcripts are kept per video, language and quality
  (migration `0008`) and captions of found moments are cut from them.
  Infrastructure: `moment_models.py` (pinned llama.cpp Vulkan, Qwen3.5-4B Q4_K_S and YAMNet with size and SHA-256,
  in `<work>/models/find-moments`), `llama_server.py` (loopback, random port and key, card with CPU fallback, starts
  only after speech to text has exited), `recordings.py`, `moment_repository.py`.
  Hooks: `ClipStyle.ai_hook` / `cold_open`; a clip carries `hook_text` and `cold_open`; `ffmpeg_style.py` joins the
  cold open in front. Frontend: `core/api/momentClient.ts`, `features/moments` (`momentsStore`, `MomentsSetup`,
  components), `CheckField`, `--color-category-*` tokens; `TimelineRange` takes `describe`, `SourcePreview`
  seeks with `endSeconds`.

- Fix, Find moments: `domain/bad_words.py` masks at output only (job start copy, style preview); captions keep real
  text and per-clip `unmasked`. Bump `PROMPT_VERSION` in `moment_prompt.py` when prompts change, or old results are reused.

- Task 12, Shorts thumbnails: `domain/thumbnail.py` (frame scoring, 2-5 word default text, key word, face-avoiding
  layout, four templates). `JobRunner` calls `ThumbnailService.make` after each clip while the source is still there
  (never fails the clip); older clips are done on the service's thread from the finished file.
  `infrastructure/thumbnail_frames.py` (FFmpeg sampling, face detector on square tiles, Face Landmarker for
  expression), `thumbnail_render.py` (libass, one JPG under 2 MB). Table `clip_thumbnails` (migration `0010`), frames in
  `<work>/shorts-frames`. API `/api/jobs/{id}/shorts-thumbnails` (+ `/events`) and `.../clips/{n}/shorts-thumbnail`.
  `/clips/{n}/thumbnail` is still the small card picture. Frontend: `core/api/thumbnailClient.ts`,
  `features/thumbnails`, `ImageChoice`.

### Important notes for the next task
- Find moments: never load the language model while whisper is running (4 GB card). Keep prompts, JSON schema and
  parser in `moment_prompt.py` together. Changing a model means new size and SHA-256 in `moment_models.py`.
- `OWNCLIPPING_DATA_DIR` switches the drive F defaults off; keep it set for every test run, so nothing touches
  `F:\OwnClipping`. `tests/conftest.py` replaces the graphics probe, so unit tests never touch the card.
- NVENC: the developer decided to leave export on the processor. Remove nothing, add no other FFmpeg.
- The developer's Vite holds a per-project lock; for browser tests serve `frontend/dist` from the test backend.
- Child programs that can run during a job must use `process.creation_flags()` (own hidden console), or Ctrl+C on
  the app window kills them and the job ends "failed" instead of resuming.
- Fakes hid two real bugs in Task 8: always do a real run of new external tools on the test backend.
- Urdu or Hindi in libass (captions) is shaped and ordered by libass; the `drawtext` workarounds do not apply there.
- Real tests follow the Safety rule in Section 8 (own port such as 8765, temp data and output folders, clean up afterwards).
- Pinned backend deps now include `faster-whisper`, `mediapipe`, `numpy`, `opencv-contrib-python`, `pillow`, `uharfbuzz`. Real FFmpeg tests (`test_ffmpeg_render_real.py`) skip when ffmpeg is missing.
- Tests that start the app pass `create_app(settings, runtime)` with fakes from `tests/job_fakes.py`; never run real yt-dlp/FFmpeg in unit tests.
- Dev URL is http://localhost:5173 (port 80 needs admin rights on Windows).
- Backend venv: `backend/.venv`; run `.venv\Scripts\ruff`, `mypy`, `pytest`. Use the official `httpx` (pinned) for TestClient; its one Starlette deprecation warning is silenced by a narrow `filterwarnings` entry in `pyproject.toml`. Never add look-alike packages (e.g. `httpx2`).
- Use the existing components and tokens; never raw colors, spacing or font sizes. New stories wrap each state in `ThemePair`.
- Tests that mount components need the i18n plugin; `src/test-setup.ts` stubs `matchMedia` and the `<dialog>` API for jsdom.
- `AppShell` slots: `brand`, `steps`, `tools`, `settings`, `preview` (optional), `actions`.
- ffmpeg, ffprobe, Python 3.12 and Deno are installed on the dev PC; `/api/health` shows all tools available.
- There is only one yt-dlp: the Python package in `backend/.venv` (`yt-dlp[default]`, a minimum version so updates are
  kept). No `yt-dlp` command on PATH is needed. Deno on PATH is required for YouTube.
- Tests that read files use `process.cwd()` (vitest runs from `frontend/`); `?raw` CSS imports are empty under vitest.
- Add DB changes as a new numbered migration; never edit a shipped one.
- Histoire story tests run (dev deps `@vitest/browser-playwright`, `playwright` + Chromium); run `npx playwright install chromium` on a new PC.
- Histoire dark mode and the theme toggle rely on the `.dark` / `.light` classes (see `tokens.css`).
