# Reference Explanation

Task reports, newest first.

## Task 12: Shorts thumbnails  (2026-12-12)

### Summary
Every clip now gets a 1080x1920 JPG (`<clip name>_thumbnail.jpg`, next to the clip). The Results screen has a
thumbnail editor per clip (4 frames, 4 looks, text, colored word), "Download thumbnail", "Make thumbnails for all
clips" and the YouTube Studio upload help line. Checks: backend ruff, ruff format, mypy, pytest (1284) pass; frontend
lint, type-check, test (520), build and story:build pass.

### What was implemented
- **Frames:** 2 per second of the clip are sampled, framed like the clip but without captions or template text, and
  scored on sharpness, brightness, face size, expression and closed eyes. First and last second are skipped; the
  best 4 that are apart in time are offered.
- **Text:** AI hook line, else Hook text, else the video title, shortened to at most 5 words. Editable (60
  characters). One yellow key word (changeable). Anton in capitals, Noto Naskh Arabic for Urdu, Noto Sans Devanagari
  for Hindi, drawn by libass. "Hide bad words" applies to the picture too.
- **Layout:** inside the safe area (top 10%, bottom 20%, sides 8%), above or below the faces. Looks: Big text bottom
  (default), Big text top, Text in a box, Face zoom + text.
- **Preview:** the editor shows the real output file; a change redraws it (0.2 s), typing after 0.8 s.
- **Older clips:** made on request from the finished clip file.
- A thumbnail that fails never fails its clip; the reason is shown and it can be made again. Deleting a clip deletes
  its thumbnail and frames.

### Files created
Backend: `domain/thumbnail.py`, `application/thumbnail_service.py`, `thumbnail_ports.py`,
`infrastructure/thumbnail_frames.py`, `thumbnail_render.py`, `thumbnail_repository.py`, migration
`0010_shorts_thumbnails.sql`, `api/thumbnails.py`, `tests/test_thumbnail_domain.py`, `test_thumbnails_api.py`,
`test_thumbnail_real.py`. Frontend: `core/api/thumbnailClient.ts`, `features/thumbnails/` (store, `ThumbnailEditor`,
`ThumbnailDialog`, stories, tests, fixtures), `ImageChoice.vue` (+ story).

### Files changed
`job_runner.py` (makes the thumbnail while the source is still there), `clip_pipeline.py`, `job_ports.py`,
`domain/storage.py` (`shorts-frames`), `maintenance.py`, `result_use_cases.py`, `api/jobs.py`, `runtime.py`,
`main.py`, `ass_subtitles.py`, `face_finder.py`, `tests/job_fakes.py`, `ResultsView.vue` (+ test), `ClipCard.vue`,
`tokens.css`, `en.json`, `README.md`.

### Design decisions
- Frames come from the source during the job, so there are no burned captions under the new text. Section downloads
  are deleted after the clip, so this is the only moment it is free.
- "Expressive look" uses MediaPipe's Face Landmarker (free, 3.6 MB, downloaded once into `models`): smile, open
  mouth, raised brows, wide eyes, and a penalty for closed eyes. Faces are still found with the "Follow the person"
  detector; it looks at square tiles here and ignores faces in the blurred bars.
- A thumbnail is always 9:16; a landscape "Original" clip gets the blurred background.
- Frames are kept in `<work>/shorts-frames` (about 0.7 MB per clip) so another one can be chosen later.

### Real test (test backend on port 8765, temp folders in TestScratch, deleted afterwards)
Copies of two real clips (two people in a kitchen) and a public-domain NASA interview (landscape, "Follow the
person" and "Fit with blur"). Thumbnails were made with each job (all under 300 KB); English, Urdu and Hindi text in
all looks was checked by eye; remaking from a finished clip took 7 s; delete removed the files. The Results screen
and editor were checked in Chromium, light and dark, with no console errors. Found and fixed: faces picked up in the
blurred background, loose line spacing, `@mentions` in default text.

### How to test
1. Make 2-3 clips. Each card gets "Thumbnail" and "Download thumbnail"; the JPG lies next to the clip.
2. Open "Thumbnail": choose another picture and look, type Urdu or Hindi text, pick the colored word.
3. Open an older job and press "Make thumbnails for all clips".

### Known issues / limitations
- Small faces (under about a tenth of the picture width), profiles and faces cut by the edge are often missed. In one
  NASA clip a man in the control room won over the small astronaut; the astronaut frames were still offered.
- Older clips use the finished video, so captions or hook text already in it show under the new text.
- Thumbnails waiting for older clips are forgotten when the app closes; press the button again.
- The colored word can only be chosen for texts of two or more words; there is one highlight color.
- Uploading custom Shorts thumbnails depends on your YouTube account being verified.

### Suggested commit message
```
feat: shorts thumbnails - best frame, big text in Urdu/Hindi/English, four looks, editor on Results

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

## Fix: Find moments (from the Task 11 report)  (2026-12-12)

### Summary
Six fixes. The list is never empty, Urdu candidates are no longer all rejected, the same video gives the same
moments, "My videos are usually in" sets the default language, bad words are masked in captions and the `.srt`,
and result cards show the real clip length.

### What was implemented
1. **Never empty:** if nothing reaches the limit (55), the best up to 5 appear under "Possible moments (lower
   confidence)", not ticked. "Show more moments" lowers the limit to 35 (`PUT /api/moments/show-more`).
2. **Urdu scoring.** Diagnosis (real model, 220 s file): the second check gave the SAME answer for four different
   candidates (score 45, "not self-contained", a nonsense title). It was a hard multi-field task with a free 0-100
   "be strict" score and no link to the first pass, so the model fell back to a default; the 20-point
   not-self-contained penalty and the sound mix then gave 33-36. Fix: one language-agnostic instruction, the review
   sees "First score: N" and answers only a change of -30..+30 on that same scale, the penalty is 10, and the
   search prompt says calm talks with one clear useful idea may score 70+.
3. **Repeatable:** temperature 0 and a fixed seed; the result is stored per video, quality and language
   (`moment_results`, migration 0009, tied to `PROMPT_VERSION`). "Search again" sends `fresh` and uses another
   seed and temperature 0.4 on purpose.
4. **My language:** app setting `my_language` (Settings > My videos), default for Find moments (new videos) and
   for captions. Auto hearing Hindi shows "Is this Urdu? Choose Urdu for Urdu script."
5. **Hide bad words** (setting, default on): word lists in `domain/bad_word_lists.py` (English, Urdu, Hindi,
   romanised) and `domain/bad_words.py`. Masking happens at output (burned captions, `.srt`, style preview); the
   editor keeps the real text and lists masked words with "Show f***" / "Hide word" (`POST
   /api/captions/clips/{n}/uncensor`).
6. **Real length:** `ClipJobResponse.length_seconds` uses the style timeline (cold open, intro, outro); cards use it.

### Real results (test backend, Urdu files read in place, "Better", language Urdu)
| File | Before | After |
|---|---|---|
| 220 s | 3-4 candidates at 33-36, all rejected | 61, 59, 58 shown (94 s) |
| 383 s lecture | all rejected | 1 moment, 72 (225 s) |
Same video asked again: identical moments in 0.2 s without the model. "Search again" on the 220 s file gave
different moments (60, 59) in 78 s.

### Files created
`backend/app/domain/bad_word_lists.py`, `bad_words.py`, migration `0009_moment_results.sql`,
`tests/test_bad_words.py`, `tests/test_moment_prompt.py`, `frontend/src/features/settings/components/PreferencesSection.vue` (+ story).

### Files changed
Moment domain/prompt/service/judging/use cases/repository/llama_server, captions domain/use cases/repository/API,
job use cases (masking), app settings (repository, API, schemas), style preview, `runtime.py`; frontend clients
(`momentClient`, `captionClient`, `jobClient`), `momentsStore`, `appSettingsStore`, `styleStore`, `captionStore`,
`MomentList`, `MomentSearchPanel`, `MomentsSetup`, `CaptionEditorPanel/Dialog`, `SettingsButton`, `StyleView`,
`ResultsView`, `en.json`, fixtures, stories, tests.

### Design decisions
The review answers a change, not a fresh score, so both passes share one scale. Masking is output-only so the
person never loses the real words. The kept result is invalidated by `PROMPT_VERSION`.

### How to test
Find moments on an Urdu file: expect 1-3 moments with scores in the 50s-70s; search twice for the same list;
"Search again" for a new one. Settings > My videos: change language and the bad-word switch. In captions, type a
rude word and check the clip, the `.srt` and "Show" in the editor.

### Known issues / limitations
The 383 s lecture gives only 1 moment (little self-contained speech). A real rendered clip's ffprobe length was
not re-measured; `length_seconds` is checked by tests against the style timeline. Word lists are not exhaustive.

### Suggested commit message
```
fix: find moments - never empty, fair Urdu scoring, repeatable results, my language, hide bad words, real clip length

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

## Task 11: Find moments  (2026-12-12)

### Summary
"Find moments" works end to end on this PC: the app listens to a video, a local model picks self-contained
moments, and real clips were made from them with the AI hook line, the cold open and word-highlight captions.
English was tested on a 43-minute link and Urdu on two local files. **Urdu works for speech to text, language
and candidate titles, but the final scoring dropped every Urdu candidate (see "Known issues"), so no Urdu clips
were made from found moments.** A power cut stopped the first real run; it was resumed, not restarted.
Checks at the end: backend ruff, ruff format, mypy and pytest (1136) pass; frontend lint, type-check, test (503)
and build pass.

### Power cut and what was checked
- The tree was clean on branch `shihabb` (only the WIP commit), so nothing in the code was lost.
- `jobs.db`: `PRAGMA integrity_check` returned `ok` (schema 8). The saved transcript (5 of 5 pieces, 43 minutes)
  and the search record were valid JSON, with no cut-off rows.
- All downloaded files matched their pinned size and SHA-256 (Qwen3.5-4B, YAMNet, whisper `base` and `small`,
  the llama.cpp zip; the 53 extracted runtime files matched the zip). Nothing needed repairing or re-downloading.
- The search resumed at "finding 55%" from its saved progress, without a download or a new transcript.

### Real timings (43-minute English video, "Better" model, this PC)
| Step | Time |
|---|---|
| Models (runtime, Qwen3.5-4B, YAMNet, whisper), first search only | about 30 minutes in the first run (log: downloads at 90% after 28 min), set by the network |
| Audio + speech to text + sound (graphics card) | about 7 minutes (listening stage 8 to 50% took about 6 min) |
| Local model: finding and checking (transcript already saved) | 745 s (12.4 min) |
| One search without downloads | about 19 minutes, so about 27 minutes per hour of video |
| Re-search with a saved transcript | 745 s for 43 minutes, about 17 minutes per hour |

Urdu local files, "Better", Urdu chosen: 383 s file 184 s; 220 s file 189 s (the language model call dominates for short files).
Clips: 3 moment clips (67 s, 45 s, 84 s) from the link took 386 to 411 s in total, almost all of it section
download and encoding on the processor. Captions of found moments were ready at once, cut from the saved transcript.
RAM: about 7 GB was free when the model started (Chrome, VS Code and Discord open); one heavy process at a time.

### Found moments
**English** (first run, resumed after the power cut, 9 moments; second run from the saved transcript, 5 moments):
the second run is listed. The two lists agree on the top ones but are not identical, because the model is not deterministic.
| Score | Category | Title |
|---|---|---|
| 70 | story | I faked blindness in one eye for years |
| 66 | surprising | The Coventry Fear Story |
| 61 | surprising | I'm a target. I train to stay on top. |
| 57 | story | She stalked me for three days |
| 56 | story | Fighter gets hit in groin in Hawaii |
First run also had "Millwall trip was terrifying" (62), "The shocking scene at the stadium" (60) and
"Why I train against myself" (56).

**Urdu** (language set to Urdu, speech correctly written in Urdu script; auto detect called it Hindi and wrote
Devanagari, so Urdu should be chosen by hand). The 220 s talk had three candidates with proper Urdu titles
(for example "استخارہ کا سادہ مطلب", "استخارہ کی اصل بات", "استخارہ کے بعد کیا ہوگا"). After the second check they
scored 33 to 36, under the shown limit of 55, so the list was empty. The 383 s maths lecture also gave no moments.

### What was seen in the clips (3 clips, 1080x1920)
- Fit with blur framing with the whole picture in the middle; the AI hook line on the opening frame
  ("Running for my life at a football match?", "I faked blindness in one eye for years", "I'm a target. I train to
  stay on top."); word-highlight captions with the spoken word in yellow; a `.srt` next to each clip.
- The cold open was added to clips 1 and 2 (2.2 s and 2.4 s longer than the moment), not to clip 3, whose moment
  has none; clip 1 shows the cold-open words as captions in its first seconds.
- Caption errors of the speech model are visible ("resuming talent", "I've got a sore rumb of your eyes"). The
  interview also discusses racist abuse and the transcript contains the slur as spoken; captions can be edited in the editor.
- Browser check (Chromium, light and dark): Clips (Find moments setup, language and quality chips), Style (AI hook
  switch with one editable line per clip) and Results (3 clips with posters and captions) render; no console errors.
- The captions of found moments are made at the Style step ("Create" needs them first). A job started without that
  step has no captions; the app does it, and this is how the first real try showed it.

### Files changed
- `CLAUDE.md` (roadmap, status), `REFERENCE_EXPLANATION.md` (this report). No code changed after the WIP commit.

### Design decisions
- The models were moved from the test folder into the real work folder `F:\OwnClipping\Data\models` (same
  size and SHA-256 checks) and the folder got the `.ownclipping-work` marker, so the app uses it and does not download again.
- `F:\OwnClipping\TestScratch` was deleted. Nothing was written to `Videos\OwnClipping`, `F:\OwnClipping\Clips` or the real `jobs.db`.

### How to test (step by step on the PC)
1. Start the app (`scripts\start.ps1`). Paste a video link, choose "Find moments", pick the spoken language, press "Find moments".
2. Tick moments, press "Next: Add a style", choose "Hook text", keep "AI hook text", tick the cold open, pick a caption style.
3. Create the clips and open the results. Models are already in `F:\OwnClipping\Data\models`, so nothing is downloaded.

### Known issues / limitations
- **Urdu moments were all rejected by the final score.** Three real candidates were found and titled in Urdu, but the
  second check lowered their scores (72, 65, 58 before; 33 to 36 after). It may be right for a calm talk, or the
  check may be too hard on Urdu or mixed-language speech. Not changed, because it needs a decision and better Urdu test videos (clips with laughter, anger or a story).
- The moment search is not deterministic: two runs on the same transcript gave 9 and 5 moments.
- Result cards show the moment length (0:01:06, 0:00:44), not the clip length with the cold open (68.8 s, 47.2 s).
- Language "Auto" can call Urdu Hindi (Devanagari); the screen says to pick the language if it is wrong.
- The Urdu clips with an AI hook and cold open were not made, because no Urdu moment was found.

### Suggested commit message
```
feat: find moments - local transcript and model pick self-contained clips, AI hook text and cold open

Real run finished after a power cut: English link (43 min) and Urdu files searched, three clips made
with hook text, cold open and word-highlight captions. Models checked by size and SHA-256.
```

## Task 10: storage on drive F and graphics card speed-up  (2026-12-04)

### Summary
The app now keeps clips and working files in folders you choose (default `F:\OwnClipping\Clips` and
`F:\OwnClipping\Data`), and speech to text runs on the Quadro P1000, 2 to 3 times faster.
**Export on the graphics card does not work on this PC yet, and its speed and quality were not measured.**
The installed FFmpeg 9.1 requires NVIDIA driver 610 or newer for NVENC; this PC has 582.67, and R580 appears to
be the last driver branch for Pascal cards. The NVENC path and its CPU fallback are built, so every clip is
encoded with libx264 as before. See "Open decision" below.
Checks: backend ruff, ruff format, mypy and pytest (1050) pass; frontend lint, type-check, test (449), build and
`story:build` (61 stories, 227 variants) pass.

### Real timings (test backend, this PC)
**Speech to text**, 120 s of synthetic English speech:

| | Graphics card (int8_float32) | Processor (int8) | Faster |
|---|---|---|---|
| Fast (base), model only | 6.7 s | 13.0 s | 1.9x |
| Better (small), model only | 12.8 s | 36.4 s | 2.8x |
| Fast, 4 x 30 s clips through the app | 11.1 s | 21.5 s | 1.9x |
| Better, 4 x 30 s clips through the app | 19.3 s | 60.5 s | 3.1x |

Card memory used while writing captions: about 0.3 GB (Fast) and 0.5 GB (Better) of about 3.5 GB free.
`int8` and `int8_float32` were equally fast; `int8_float32` is used.

**Export**, 30 s of film footage (Sintel, 1920x818) to 1080x1920:

| | libx264 CRF 20 veryfast | NVENC |
|---|---|---|
| Fit with blur | 16.6 to 16.8 s, 8.5 MB | not possible (driver) |
| Center crop | 16.7 to 16.9 s, 13.2 MB | not possible (driver) |

With the card path forced on, the real NVENC failure was caught and the same clip was made with libx264; the
failed try added 0.2 to 0.6 s. In the app the startup check sees the failure, so no try is made at all.
One 30 s clip with "Better" captions through the app: captions 5.5 s (card), export 17.1 s (processor).

### Open decision (export on the card)
- An FFmpeg built for NVENC API 13.0 or older would work with driver 582.67. One way that stays inside the
  project is the `imageio-ffmpeg` pip package, which carries its own older FFmpeg. Installing and running it was
  stopped by Claude Code's permission check, so it was not done and is not in the code. It would need your
  permission, and then: a check that it can draw the styles and captions, the NVENC quality settings compared
  with CRF 20 on a real clip, and the timings.
- Or install an older FFmpeg yourself and put it first on PATH; the app then finds NVENC by itself.
- Or leave export on the processor.

### What was implemented
**1. Folders**
- Settings has "Clips folder" and "Work folder" with free space and a native folder dialog.
- Defaults are on drive F. Without drive F, or when a chosen folder cannot be used, the earlier places
  (`Videos\OwnClipping`, `data\`) are used and the panel says so; the saved choice is kept.
- The work folder holds models, kept downloads, temporary files and thumbnails. `jobs.db` stays in `data\`.
- Moving it takes models, kept downloads and thumbnails along (renamed on one drive, copied between drives),
  with progress over SSE. Nothing is deleted until everything arrived; a failure or closing the app undoes it.
  Refused while a job or captions run.
- The first start with drive F moves what is already in `data\` in the same way.
- Clips in earlier clips folders still play, download, delete and "Open folder" where they are.

**2. Graphics card**
- A background check at startup: `nvidia-smi`, a tiny real NVENC encode, and loading the CUDA libraries in a
  separate process.
- Export: `h264_nvenc -preset p5 -tune hq -rc vbr -cq 22 -b:v 0 -spatial-aq 1`, audio unchanged; a clip NVENC
  fails on is made again with libx264. Previews stay on libx264. **The `-cq 22` value is untested.**
- Captions: faster-whisper on CUDA; if the card fails during a job, that sound and the rest use the processor.
- CUDA libraries are pinned pip packages in the venv (`nvidia-cublas-cu12`, `nvidia-cudnn-cu12`,
  `nvidia-cuda-nvrtc-cu12`, about 1.3 GB).
- One GPU job at a time through the existing heavy slot (clip jobs, previews, captions, folder moves).
- Settings has "Use graphics card" (default on), the card, its free memory, what Export and Captions use and
  why, and the hint to close games and heavy apps.

### Real test results
Test backend on port 8765 with temporary data and output folders; your app on 8000/5173 was not touched.
A new test folder on drive F stood in for `F:\OwnClipping` and was removed afterwards.

| Case | Result |
|---|---|
| First start adopts folders on F: with 634 MB of models in the data folder | moved in 2.6 s, same files |
| Captions on the card and with the switch off | both work, same line count |
| New clips folder, then the older clip | still streams; delete removes it |
| Clips folder inside the work folder's temp | refused (`folders_overlap`) |
| Work folder moved from F: back to C: | 0.9 s, models complete, captions need no download |
| Restart | folders and switch remembered |
| Card setting the P1000 cannot run (float16) | caught, same audio transcribed on the processor |
| Settings panel in a browser, light and dark | correct; switch works by keyboard; no console errors |

Not tested: clicking "Choose folder" (the native dialog would have opened on your desktop), a real drive F that
is missing, and Urdu or Hindi speech on the card.

### Files created
Backend: `app/domain/{storage,graphics}.py`, `app/application/{folders,graphics,storage_ports}.py`,
`app/infrastructure/{folder_system,folder_picker,storage_settings,gpu_probe,cuda_libraries,cuda_check}.py`,
`app/api/storage.py`, `tests/{conftest,test_folders,test_graphics,test_storage_api,test_storage_rules}.py`.
Frontend: `src/core/api/storageClient.ts`, `src/features/settings/{storageStore.ts,storageStore.test.ts,
storageFixtures.ts}`, `components/{FoldersSection,GraphicsSection}.vue` with stories, `storageSections.test.ts`.

### Files changed
Backend: `config.py`, `runtime.py`, `main.py`, `api/{schemas,maintenance}.py`,
`application/{job_ports,job_runner,maintenance,result_use_cases}.py`,
`infrastructure/{ffmpeg_commands,ffmpeg_render,ffmpeg_thumbnail,face_finder,whisper_model,whisper_transcriber,
whisper_worker}.py`, `requirements.txt`, `pyproject.toml`, `tests/{job_fakes,test_thumbnail,test_whisper,
test_ffmpeg_render_real,test_ffmpeg_style_real}.py`.
Frontend: `features/settings/SettingsButton.vue`, `locales/en.json`. Also `README.md`, `CLAUDE.md`.

### Design decisions
- `JobFolders` is one object whose paths are read at the moment of use, so folders change without a restart.
- The app only uses a work folder that is empty or carries its marker file, because it deletes temporary files
  there. A folder with other content gets an `OwnClipping Data` subfolder. Half clips are now only removed when
  they are named like the app's own (`*_clip*.mp4.part`).
- `OWNCLIPPING_DATA_DIR` switches the drive F defaults off, so test runs never reach the real folders.
- Clips are served and deleted only in folders the app has used as clips folders.
- float16 is never chosen: it is slow on Pascal.

### How to test (step by step on the PC)
1. Close the running app, then run `.\scripts\start.ps1`.
2. Open Settings. Both folders should show `F:\OwnClipping\...` with their free space.
3. Under "Graphics card": the Quadro P1000, "Captions: Uses the graphics card", "Export: Uses the processor".
4. Write captions for a video. Switch "Use graphics card" off and write them again; it takes clearly longer.
5. Make a clip: it appears in `F:\OwnClipping\Clips`. An older job's clips still play.
6. "Choose folder for working files", pick another folder and watch the progress bar; then move it back.

### Known issues / limitations
- No export on the graphics card with FFmpeg 9.1 and driver 582.67 (see "Open decision").
- The NVENC quality settings have not been compared with CRF 20.
- Face finding for "Follow the person" runs on the processor.
- While a chosen work folder is unavailable, a speech model may be downloaded again into `data\`.
- A job started while the work folder moves waits for the move to finish.
- The CUDA libraries are installed even on a PC without an NVIDIA card.

### Suggested commit message
```
feat: folders on drive F and speech to text on the graphics card

Clips and work folders are chosen in Settings and models move along. Captions run on CUDA with a
processor fallback. NVENC export is built with a libx264 fallback; it needs an FFmpeg that
supports the installed NVIDIA driver.

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

## Task 9: polish and testing  (2026-12-04)

### Summary
The whole app was audited against the code, UX and performance rules, the old known issues were worked through,
and the new features were added: caption quality choice, a Settings panel (yt-dlp, Deno, temporary files), a job
history, better keyboard and screen reader support and a new README. Real edge-case runs and a browser walk found seven bugs; all are
fixed and were run again.
Checks: backend ruff, ruff format, mypy and pytest (984) pass; frontend lint, type-check, test (436), build and
`story:build` (59 stories, 213 variants) pass.

### What was implemented
**1. Audit fixes**
- Raw sizes in `AppShell`, `VideoPlayerPanel`, `CaptionEditorPanel`, `OutputFormatPanel` and `ResultsView` became
  tokens (new tokens in `tokens.css`).
- Visually hidden text is one utility class (`base.css`) instead of per-component CSS.
- The clip time range on Results was built in code; it is now a text in `en.json`.
- The summary paragraphs of the Clips and Style screens became the `SummaryNote` component.
- Missing stories added: `ConfirmDialogPanel`, `VideoPlayerPanel`, `ModalPanel`, `ModalDialog`, `SummaryNote`,
  `StepScreen`, `SettingsPanel`, `SettingsButton`, `JobHistoryList`. `AppShell`, `BackendStatus` and the four screens
  now show their states in light and dark (`story/stubBackend.ts`, `story/StoryScenario.vue`).
- Missing comments added: the `ApiError` constructor and 110 test helpers and fakes.
- Manual clip fields overlapped (an input was wider than its field); fixed in `TextField`.
- The browser asked for an icon file that does not exist (a 404 on every load).
- One primary button per screen was already true. A confirmation dialog has its own, as a separate layer.

**2. Old known issues:** fixed are the job history, orphan thumbnails, the model loaded once per clip, killing only
the Python process, cancelling a real link download, the missing Deno check, the single Source story, and the
browser, keyboard and playback checks that had not been done. The rest are listed in README.md under "Limitations".

**3. Caption quality:** "Fast (base)" (default) and "Better for Urdu and Hindi (small)", with a one-line helper.
The small model (486 MB) is downloaded once with size and SHA-256 check and progress; free space is checked first.
One speech process per caption job loads the model once. Migration `0007`.

**5. yt-dlp:** Settings panel with the version, "Update yt-dlp" and the Deno status; Deno check in
`check-tools.ps1`; `requirements.txt` says `yt-dlp[default]>=2026.11.23`, so an update is never undone. The
`default` extra adds `yt-dlp-ejs`.

**6. Housekeeping:** "Your jobs" on Results (the newest 50, open their clips); leftovers (temp files, orphan
thumbnails, unfinished model files) are removed at startup; "Clear temporary files" shows the size and what it
freed, with kept downloads only when ticked. Refused while a job or captions are running.

**7. Accessibility:** skip link, one hidden `h1` per screen, page title and focus move on a step change, focus is
kept after delete, cancel and retry, clip buttons are named with their clip number, switches are named by their
label only, the player video has a name.

**Two tabs:** a tab that becomes visible reads the video and the jobs again; starting a job for a video that was
changed elsewhere is refused.

### Real test results (item 4)
Test backend on port 8765 with temporary data and output folders; Vite on 5199 for the browser runs.

| Case | Result |
|---|---|
| 3-hour local file | 3 clips of 30 s deep in the file in 17 s; 100-clip job cancelled cleanly (no process or temp file left) |
| Finished live stream (YouTube, 3 h 54 min, 4K) | read in 6 s; 2 clips at 3 h 30 min, Follow the person with intro and outro, 153 s |
| Live now / upcoming stream | blocked / "not started" |
| No audio | all tried modes and styles work; captions end with no lines |
| Vertical source, and a phone video with a rotation flag | only "Original"; styled output upright 720x1280 |
| 4K source | 15 s clip: original (stays 4K) 26 s, follow 11 s, fit with blur 11 s |
| Very short video | 4 s works. **Bug:** 0.5 s was accepted with a dead "Next"; now not clippable, with the reason |
| Link removed mid-job | remaining clips "unavailable"; retry works when it is back |
| Connection lost mid-job (local video site stopped) | **Bug:** "unknown error"; now "no internet"; retry works |
| Connection silent mid-job | **Bug:** the job stayed "downloading" for ever; now fails after about 30 s |
| Connection silent halfway through a clip | **Bug:** "no video"; now "the download ended before the clip did" |
| Disk almost full | a job that cannot fit is refused before it starts (real check); a drive filling up mid-job was tested with fakes only |
| Backend closed and restarted mid-job and mid-captions | both continue |
| Only the Python process killed (interpreter, and the venv launcher) | FFmpeg and the speech process end with it; the job resumes at the next start |
| Two tabs | both follow the same job; a deletion and a new video reach the other tab; a stale job request is refused |
| Cancel during a real section download | yt-dlp and its FFmpeg gone, no temp file |
| "Update yt-dlp" | works (already newest). **Bug:** offline it reported success; now "no internet" |
| Captions, YouTube link | both models; "Better" got a ship's name closer than "Fast" |
| Captions, 4 x 30 s synthetic speech | Fast 72 s, Better 190 s; one model load per job; below normal priority |
| Keyboard walk of every screen in Chromium | all controls reachable and named, visible focus, dialogs return focus; no problems after the fixes |

### Files created
- Backend: `app/api/maintenance.py`, `app/application/maintenance.py`, `app/infrastructure/process_group.py`,
  `app/infrastructure/migrations/0007_caption_quality.sql`, `tests/test_maintenance_api.py`,
  `tests/test_ytdlp_update.py`.
- Frontend: `core/api/maintenanceClient.ts` (+ test), `core/design-system/useModalDialog.ts`,
  `core/design-system/story/{StoryScenario.vue,stubBackend.ts}`, `components/{ModalDialog,ModalPanel,SummaryNote}.vue`
  and their stories, `ConfirmDialogPanel.story.vue`, `VideoPlayerPanel.story.vue`, `core/utils/{focus,tabVisibility}.ts`,
  `features/settings/` (store, panel, button, stories, test), `features/results/components/JobHistoryList.vue`
  (+ story, test), `features/shell/StepScreen.story.vue`.

### Files changed
Backend `app/` (API, caption, job and result use cases, domain rules for captions, source, disk and tools, FFmpeg,
yt-dlp, whisper, process and repository adapters, `config.py`, `main.py`, `runtime.py`), `requirements.txt` and the
matching tests (docstrings in most). Frontend: `App.vue`, API clients, design-system components and tokens,
captions, clip settings, results, source, style and health features with their stories and tests, `en.json`,
`index.html`, `vite.config.ts`. Scripts: `check-tools.ps1`, `start.ps1`. `README.md` rewritten, `CLAUDE.md`.
Removed: `features/results/story/ResultsScenario.vue` (replaced by the shared `StoryScenario.vue`).

### Design decisions
- Child programs are put in a Windows job object, so they cannot outlive the app however it ends. Explorer is
  started outside it.
- FFmpeg gets its own network time limit (`-rw_timeout`), because yt-dlp's socket timeout does not reach it.
- A speech process stays alive for a whole caption job and answers one request per clip.
- Clearing temporary files and updating yt-dlp take the same heavy slot as jobs, so they never run under one.
- `OWNCLIPPING_PORT` moves the backend and the Vite proxy; `start.ps1` stops with an explanation when a port is
  taken and Vite no longer moves to another port by itself.

### How to test (step by step on the PC)
1. Close the app, run `.\scripts\check-tools.ps1` (Deno must be listed), then `.\scripts\start.ps1`.
2. Open Settings in the top bar: version, Deno, "Update yt-dlp", "Clear temporary files".
3. Choose a video, make 2 clips. On Results make more clips, then open the earlier job under "Your jobs".
4. On Style choose captions, "Better for Urdu and Hindi (small)", "Write captions" (about 490 MB the first time).
   Use a real Urdu or Hindi recording and compare with "Fast (base)".
5. Put the mouse away: Tab from the top (first stop "Skip to content") through all four steps.
6. Open two tabs; change the video in one and switch to the other.
7. During a job, end the `python.exe` processes of the app in Task Manager; check no `ffmpeg.exe` stays; start again.
8. Once: press "Use a file from my PC" and "Open folder" (not automated), and turn Wi-Fi off during a link job.

### Known issues / limitations
- All remaining product limitations are in README.md under "Limitations".
- Not tested for real: a drive filling up during a job (fakes only); unplugging the network (a local video site was
  stopped or silenced instead); a YouTube video removed during a job (same local site); the native file dialog and
  opening Explorer; Narrator or NVDA (only Chromium's accessibility tree was checked); seeking in the embedded
  YouTube player; tab switching (the browser event was sent by the test).
- Urdu and Hindi recognition quality was not measured with a real recording.
- The tests ran "Update yt-dlp" on the project's own venv (nothing newer to install), and installing the new
  requirements added `yt-dlp-ejs` and the other packages of the `default` extra to it.
- Your `data\jobs.db` was not touched; it gets migration `0007` at the next start.
- The test folders are still on disk (about 2.7 GB, safe to delete):
  `C:\Users\Lenovo\AppData\Local\Temp\claude\s\085991202323\scratchpad\real`. A safety check of the coding tool
  refused a file removal during the run, so deleting them is left to you.

### The whole app (final summary)
OwnClipping Studio runs on this PC only (FastAPI on 127.0.0.1, Vue in the browser) and turns a link or a local file
into short clips in four steps:
1. **Source:** title, length and picture are read without downloading; local files are used in place.
2. **Clips:** auto split or manual timeline; original, fit with blur, follow the person or center crop.
3. **Style:** intro and outro templates and captions (Whisper on this PC, typed, or none; five looks, editor,
   `.srt`, Urdu and Hindi drawing), with a rendered preview.
4. **Results:** one heavy job at a time with live progress, cancel, retry, resume after a restart, play, download,
   delete, open folder and a job history.
Only the needed sections of a link are downloaded (the whole video once when that is cheaper), disk space is checked
first, and everything is free and open source. State lives in SQLite (7 migrations); rules ported from the Android
app are pure Python in `domain/`, tested with the same cases.

### Suggested commit message
```
feat: polish and testing: caption quality, settings panel, job history, accessibility and edge-case fixes

- "Better for Urdu and Hindi (small)" model; one model load per caption job
- yt-dlp version and update, Deno check; temporary file cleanup; job history
- keyboard and screen reader pass; two tabs stay in step
- fix: silent or lost connections, cut-off downloads, sub-second videos, offline update,
  FFmpeg surviving a killed backend, overlapping time fields
- new README with troubleshooting and limitations

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
```

---

## Task 8: captions on the Style step  (2026-12-04)

### Summary
Captions work like in the Android app: pick a style, press "Write captions" (or "I will type them"), check and
edit the lines per clip, then "Create N clips" burns the stored lines in. The export never transcribes again.
Checks: backend ruff, ruff format, mypy and pytest (959) pass; frontend lint, type-check, test (424), build and
`story:build` pass.

**Speed on this PC** (4 cores, faster-whisper `base` int8, 3 threads, below normal priority):

| What | Time |
|---|---|
| First use: model download (about 148 MB) | 98 s on this connection |
| 90 s of clips (3 x 30 s, 56 s of it speech), local file | 15.1 s, about 6x faster than real time |
| One 30 s clip, including loading the model | 6.3 s |
| One 15 s clip of a YouTube link (audio-only download, then writing) | 8.6-11.6 s |
| Export of 3 x 30 s clips with captions (1080x1920, fit with blur) | 43 s |

The speech in the local test was synthetic (FFmpeg `flite`), written almost word for word; real recordings with
noise or music will be less exact. Urdu and Hindi **recognition** quality was not measured (no real recording);
`base` is noticeably weaker there than in English. Urdu and Hindi **drawing** was tested with typed lines.

**Real run** on a separate test backend (port 8765, temporary data and output folders, deleted afterwards; the
developer's app and folders were not touched): model download with progress, writing, Cancel (no process or file
left), Ctrl+Break during clip 2 and restart (it continued with clip 2), editing a line, caption preview, export
with `.srt`, audio-only captions from a public YouTube link, typed Urdu and Hindi captions in an export, and the
screens in a real browser (light and dark, no console errors).

The real run found two bugs that all fake-based tests had missed; both are fixed:
1. Every transcription failed: current PyAV no longer accepts an argument faster-whisper 1.2.1 passes. The
   worker now reads FFmpeg's 16 kHz WAV itself and hands faster-whisper the samples.
2. Ctrl+C / Ctrl+Break on the app's window also killed `ffprobe`, so a job could end as "failed" instead of
   resuming. `ffprobe` now runs with its own hidden console, like FFmpeg already did.

### What was implemented
- **Speech to text**: faster-whisper `base`, int8, CPU, word timestamps, silence skipped, in its own process
  below normal priority (cancel = kill). Language: Auto detect (default), English, Urdu, Hindi, Arabic, Spanish,
  French, German, Turkish.
- **Model download** once into `data/models`, pinned to one revision, size and SHA-256 checked, with progress,
  cancel and a clear message before and during it.
- **Caption job**: own thread, shares the one heavy slot with exports and previews, takes only the sound of each
  clip (`yt-dlp --download-sections`, audio only, 3 s padding; a local file or kept download is read in place),
  saves lines clip by clip, resumes after a restart, SSE progress (max 2/s).
- **Rules ported from Android** with their test cases: `CaptionSegmenter`, `CaptionEditing`, `CaptionLayout`,
  the fingerprint/staleness rule of `Captions`, `SrtWriter`.
- **Styles**: None, Classic, Bold pop (1-3 words), Word highlight (karaoke), Boxed; position Bottom/Middle, size
  S/M/L, highlight Yellow/Green/Pink/Brand. One ASS file per clip, burned in by FFmpeg's `ass` filter
  (`shaping=complex`) in the same encode as the templates, with the bundled fonts. Captions stay in the safe area,
  are drawn only on the clip itself (never on title or end cards) and move to the bottom while hook text shows.
- **`.srt`** next to each clip when switched on, shifted by the intro card; deleted with the clip.
- **Staleness**: captions remember the video and the clip ranges; changed clips mark them outdated, they are
  never burned in then, and the screen asks to write them again.
- **UI**: captions card on the Style step, progress with Stop (confirmed), editor dialog (clip chips, lines, add,
  fix, move, delete), "No captions yet" question on Create, caption preview, Create disabled while writing.
- **Right to left**: every text field has `dir="auto"`, and so do caption lines in the editor. In the ASS file
  Urdu rows get a right-to-left mark and the Urdu font; Hindi uses the Devanagari font.

### Files created
Backend: `app/domain/{captions,caption_settings,caption_segmenter,caption_editing,caption_layout,caption_preview,
caption_pictures,caption_job,srt}.py`, `app/application/{caption_ports,caption_service,caption_use_cases}.py`,
`app/infrastructure/{ass_subtitles,caption_repository,ffmpeg_audio,whisper_model,whisper_transcriber,
whisper_worker}.py`, `app/infrastructure/migrations/0006_captions.sql`, `app/api/captions.py`,
`tests/{test_caption_rules,test_ass_subtitles,test_captions_api,test_whisper,test_ffmpeg_captions_real,
test_media_probe}.py`.
Frontend: `core/api/captionClient.ts` (+test), `features/captions/` (store, choices, fixtures, store test;
`CaptionSection`, `CaptionStatusPanel`, `CaptionEditorDialog`, `CaptionEditorPanel`, `CaptionLineItem` with
stories and tests), `core/design-system/components/TextField.test.ts`.

### Files changed
Backend: `domain/{clip_style,job,style_preview}.py`, `application/{job_ports,clip_pipeline,job_use_cases,
result_use_cases,style_preview,style_use_cases}.py`, `infrastructure/{style_repository,job_repository,
ytdlp_download,ffmpeg_style,ffmpeg_render,media_probe}.py`, `api/{schemas,jobs,style}.py`, `runtime.py`,
`main.py`, `requirements.txt` (`faster-whisper==1.2.1`), `pyproject.toml`, tests.
Frontend: `core/api/styleClient.ts`, `features/style/*` (store, view, preview panel, templates, tests, story),
`features/results/jobStore.ts`, `TextField.vue` (+story), `locales/en.json`. Root: `LICENSES.md`, `CLAUDE.md`,
this file.

### Design decisions
- The caption *choices* are part of the saved style; the *lines* are their own record, owned by the backend. A job
  gets a copy of the lines when it starts, so editing later never changes a running export.
- libass sizes fonts differently from `drawtext`; each font's own metrics convert the size, and a test compares
  the drawn width with the HarfBuzz measurement for Latin, Urdu and Hindi.
- libass shapes and orders right-to-left text itself, so none of the `drawtext` workarounds are used. The
  direction comes from the first letter of the whole line (the same rule as `dir="auto"`), also for Bold pop's
  small groups.
- A separate process for speech to text: it can be stopped at once, runs below normal priority and frees the
  model's memory.
- Starting an export while captions of the same video are being written is refused (the clips would miss them).

### How to test (step by step on the PC)
1. `scripts/start.ps1` (it installs `faster-whisper`).
2. Choose a short video with speech, set 2 clips, "Next: Add a style".
3. In Captions pick "Word highlight", then "Write captions". The first time, watch the model download.
4. When the lines are ready, "Edit captions": fix a word, save, "Done". The preview shows your text.
5. Turn on "Also save a subtitle file", "Create 2 clips". Play a clip; open the folder and check the `.srt`.
6. Go back to Clips, change the length: the Style step says the captions are outdated.
7. "I will type them": add an Urdu line. It types right to left, and the preview shows it joined and in order.
8. Start writing again and close the app window; start it again and open Style: writing continues.

### Known issues / limitations
- An Urdu line that begins with an English word is laid out left to right (first-letter rule). Start it with an
  Urdu word. A text mixing Urdu and Hindi uses one of the two fonts.
- Moving a line (as in Android) does not push its neighbours; if two overlap, the screen switches to the later one
  when it starts, and the `.srt` holds both times.
- The editor shows start times in whole seconds; a time you do not change keeps its exact milliseconds.
- The model is loaded once per clip (a few seconds each).
- While captions are being written, previews and exports wait for the heavy slot.

### Suggested commit message
```
feat: captions with on-device speech to text, editor, five styles, .srt and right-to-left text

Also fix: ffprobe no longer dies on Ctrl+C, so jobs resume after the app closes.
```

## Fix: resume after closing the app, Urdu and Hindi text  (2026-12-03)

### Summary
(1) Closing the backend during a job no longer cancels it: the job stays queued and continues at the next start;
finished clips are skipped and half files are deleted. Only the Cancel button sets "cancelled". (2) Hook text
and cards now draw Urdu and Hindi with their own fonts, shaped and in the right order. Checks: backend ruff,
ruff format, mypy and pytest (533) pass; frontend lint, type-check, test (394) and build pass (no frontend code
changed). Real run on a separate test backend (port 8765, temporary data and output folders, deleted
afterwards; port 8000 was not in use and not touched), 3 styled 30 s clips from a generated local video with
Urdu/Hindi texts and a progress stream open:
- **Ctrl+Break during clip 2**: the server was gone after 2.4 s, the job was `queued` (clips done / queued /
  queued), no `.part` or temp files. After the restart all 3 clips were done, clip 1 was not made again and
  every file decoded cleanly.
- **Hard kill of the process tree during clip 2** (a crash): the half files stayed, were deleted at the next
  start, and the job finished the same way.
- **Cancel button**, then restart: the job stayed `cancelled`.

### What was implemented
- **Stop reasons**: `CancelToken.interrupt()` (app closing) is separate from `cancel()` (the person); the first
  one counts. On an interrupt `JobRunner` puts the job and the running clip back to `queued`. A step that breaks
  while being stopped is not recorded as failed.
- **Worker shutdown**: `JobWorker.stop` interrupts, does not start waiting jobs, and is stopped before the
  preview service (so a job waiting behind a preview cannot start while closing).
- **Open progress streams**: Uvicorn waited for them before shutting down, so the job simply went on. It now
  closes them after 2 s (`timeout_graceful_shutdown`). Uvicorn logs one "Cancel 1 running task(s)" line then.
- **Child programs**: stopping yt-dlp now kills its whole process tree, including the FFmpeg it starts.
- **Half downloads**: pieces of an interrupted kept download (`<key>.f137.mp4`, `<key>.temp.mp4`, `.part-Frag`)
  could be taken for the finished video. Only exactly `<key>.<extension>` counts now; the rest is deleted at
  startup.
- **Fonts**: Noto Naskh Arabic Bold (Urdu) and Noto Sans Devanagari Bold (Hindi), both OFL and both with Latin
  letters; license texts in `LICENSES.md` and next to the fonts. The script of each text picks the font; Latin
  text keeps Anton, Poppins and Bebas Neue.
- **FFmpeg check** (9.1 gyan.dev full build): it is built with `--enable-libharfbuzz` and `--enable-libfribidi`,
  and `drawtext` shapes by default. Three limits were found by rendering, and handled:
  1. Noto Nastaliq Urdu comes out as boxes in `drawtext`, so Naskh is used.
  2. `drawtext` always orders a line left to right, so every line of a right-to-left text is wrapped in a Unicode
     right-to-left embedding.
  3. `drawtext` shapes a whole line by its first letter, so a Hindi line starting with a Latin word is drawn as
     two pieces side by side.
- **Measuring**: Pillow (without libraqm) measured Urdu and Hindi 20-40% too wide. Their widths now come from
  HarfBuzz (`uharfbuzz`, Apache-2.0, pinned) with the same font file; tests compare them with the drawn width
  (within 4%). Long words are never split inside a letter cluster.

### Files created
`backend/app/domain/text_script.py`; `backend/app/assets/fonts/{noto_naskh_arabic_bold.ttf,
noto_sans_devanagari_bold.ttf,notonaskharabic_OFL.txt,notosansdevanagari_OFL.txt}`;
`backend/tests/{test_text_script,test_ffmpeg_scripts_real,test_process}.py`.

### Files changed
`backend/app/application/{job_ports,job_runner,job_worker}.py`, `app/domain/{download_plan,style_layout}.py`,
`app/infrastructure/{process,ytdlp_download,ffmpeg_style,ffmpeg_render,font_metrics}.py` (`PillowFontMetrics`
is now `BundledFontMetrics`), `app/main.py`, `requirements.txt`, `pyproject.toml`,
`tests/{job_fakes,test_job_runner,test_style_layout}.py`. Root: `LICENSES.md`, `CLAUDE.md`, this file.

### Design decisions
- An interrupt reuses the cancel path (same process killing and cleanup); only what is written to the database
  differs.
- Direction follows the Unicode rule (the first letter of the text), as browsers do with automatic direction.
- The "not empty boxes" test renders the same Urdu and Hindi hook once with the right font and once with Anton
  and requires them to differ clearly; another test asserts that HarfBuzz finds a glyph for every character.

### How to test (step by step on the PC)
1. Close the running app and start `scripts\start.ps1` again (it installs `uharfbuzz` by itself).
2. Start a few clips; while clip 2 is being made press Ctrl+C in the script window. Start the script again:
   Results continues, clip 1 is not made again.
3. Start another job and press Cancel on Results; restart: it stays cancelled.
4. On Style pick "Hook text" and type an Urdu sentence, then a Hindi one; check the preview. Try "Title card" and
   "Part 2 teaser" with them too.

### Known issues / limitations
- One text with both Urdu and Hindi gets only one font (the script with more characters); the other shows boxes.
- Urdu is drawn in Naskh, not Nastaliq.
- A text that starts with an English word is laid out left to right, even if the rest is Urdu; start it with an
  Urdu word.
- The text fields on the Style screen do not switch to right-to-left while typing; only the video is affected by
  the new rules.
- No emoji, and other scripts (for example Chinese or Bengali) still have no font.
- Killing only the Python process (not its tree) in Task Manager was not tested; its FFmpeg might keep running.
- Stopping a link download mid way was tested with a stand-in process tree, not with a real link.

### Suggested commit message
`fix: resume jobs after closing the app, draw Urdu and Hindi text with their own fonts`

## Task 7: Style step (intro and outro templates with preview)  (2026-12-03)

### Summary
The Style step is back between Clip Settings and Results, like in the Android app. Every clip can get an
intro (None, Hook text, Title card, Zoom punch-in, Fade in) and an outro (None, Follow for more, Part 2
teaser, Fade out), drawn by FFmpeg with the bundled OFL fonts Anton, Poppins and Bebas Neue. The screen shows
a real rendered preview of the first clip. The style is saved per video and copied into the job.
Checks: backend ruff, ruff format, mypy and pytest (461) pass; frontend lint, type-check, test (394), build
and story build (45 stories, 150 variants) pass. A real run on a separate test backend (port 8765, temporary
data and output folders, deleted afterwards; port 8000 untouched) with a generated local video: previews
appeared about 2 s after choosing a template, the style was still there after a reload and a backend restart,
and 3 styled 10 s clips came out at 14 s (1.5 s title card + clip + 2.5 s teaser) numbered correctly.

### What was implemented
- **Flow**: Clip Settings' button is now "Next: Add a style"; Style holds the one "Create N clips" button.
  The default is "None / None", so Create works at once.
- **Templates**: Hook text pops in over the first 2.5 s; Title card is a 1.5 s card before the clip; Zoom
  punch-in zooms during the first 1.5 s; Fade in / Fade out take 0.7 s; Follow for more and Part 2 teaser are
  2.5 s cards after the clip. Texts are editable (max 40 characters, empty = the default text).
- **Part 2 teaser**: headline "Part N is coming" (or your own) plus "Part k of n"; the last clip shows only
  "Part n of n". The numbers come from the clip's position in the job, so a retry keeps them.
- **Safe area**: text stays inside top 10%, bottom 20%, sides 8%; it wraps and shrinks, and is never cut.
  Widths are measured from the real font files.
- **Preview**: the first 5 s (intro) or last 4 s (outro) of the first clip at 540x960 (Original format: same
  shape, short side up to 540). It starts 800 ms after the last change, cancels the running render, and keeps
  the last video visible meanwhile. For a link only that padded section is downloaded and then reused.
- **One heavy job at a time**: previews and clip jobs share one lock. A preview waits for a running job, and
  pressing Create or Retry cancels the preview.
- **Storage**: migration `0005` (`style_session` table, `jobs.style` column).
- **API**: `GET/PUT /api/style`, `POST/DELETE /api/style/preview`, `GET /api/style/preview/{id}/events` (SSE)
  and `.../{id}/file`.
- **Layout fixes found in the real run**: the right-hand preview now really stays in view while the settings
  scroll (`AppShell`, also helps Clip Settings), and option cards in a row align their text at the top.

### Files created
`LICENSES.md`. Backend: `app/assets/fonts/` (3 fonts, 3 OFL texts); `app/domain/{clip_style,template_catalog,
template_texts,style_timeline,safe_area,text_fit,part_numbering,style_animation,style_layout,style_preview}.py`;
`app/application/{heavy_work,style_ports,style_use_cases,style_preview}.py`;
`app/infrastructure/{ffmpeg_style,font_metrics,style_repository}.py`, `migrations/0005_style.sql`;
`app/api/style.py`; `tests/{test_style_domain,test_style_layout,test_ffmpeg_style,test_ffmpeg_style_real,
test_style_api}.py`.
Frontend: `core/api/styleClient.ts` (+test); `features/style/{styleStore.ts,templates.ts,styleFixtures.ts,
styleStore.test.ts,StyleView.test.ts}`; `features/style/components/{TemplateSection,StylePreviewPanel}` (.vue,
stories, tests); `features/results/useStartErrorText.ts`.

### Files changed
Backend: `app/domain/job.py`, `app/application/{clip_pipeline,job_ports,job_use_cases,job_worker,
source_ports}.py`, `app/infrastructure/{ffmpeg_commands,ffmpeg_render,job_repository,media_probe,process}.py`,
`app/api/{jobs,schemas}.py`, `app/main.py`, `app/runtime.py`, `requirements.txt` (`pillow==13.0.0`),
`tests/{job_fakes,test_source_infrastructure}.py`.
Frontend: `features/style/{StyleView.vue,StyleView.story.vue}`, `features/clip-settings/ClipSettingsView.vue`
(+test), `core/design-system/{tokens.css,components/TextField.vue,TextField.story.vue,AppShell.vue,
OptionCard.vue}`, `locales/en.json`, `App.test.ts`. Docs: `CLAUDE.md`, this file.

### Design decisions
- Rules are ported from `ClipStyle.kt`, `TemplateCatalog.kt`, `StyleTimeline.kt`, `SafeArea.kt`, `TextFit.kt`,
  `PartNumbering.kt` and `StyleAnimation.kt` with their test cases. The Android project was only read.
- One difference from Android: it keeps a custom teaser headline on the last clip too; here the last clip
  shows only "Part n of n", as the task asked.
- A styled clip is encoded once: the style is part of the render step's FFmpeg graph, not a second pass.
- The zoom uses FFmpeg's `perspective` filter, evaluated per frame: smooth and cheap on this CPU (a 5 s
  1080x1920 test took 3.2 s against 2.4 s without it).
- Texts reach FFmpeg through text files with expansion off, and fonts are copied into a per-render work folder,
  so quotes, colons, `%` or Windows paths cannot break a filter.
- Pillow (free, now pinned) measures the text, so the pure layout rules decide sizes before FFmpeg draws.

### How to test (step by step on the PC)
1. Close the running app and start `scripts\start.ps1` again (it installs Pillow by itself).
2. Choose a video, set the clips, press "Next: Add a style".
3. Pick "Hook text" and type a long sentence: about a second after you stop, the preview on the right shows it,
   smaller if needed, and inside the frame.
4. Pick "Part 2 teaser": the preview switches to the outro. Try "Title card", "Zoom punch-in", the fades and
   "Follow for more"; use Intro / Outro above the preview to switch.
5. Reload the page: your choices are still there. Press "Create N clips" and play the first and the last clip:
   the first says "Part 2 is coming / Part 1 of N", the last only "Part N of N".
6. Delete or fail one clip and retry it (failed clips only): its part number stays the same.
7. Choose None / None: clips are made exactly as before.

### Known issues / limitations
- The bundled fonts have no emoji and only cover Latin scripts.
- A custom teaser headline is the same on every clip except the last; only the default one counts up.
- With "Follow the person" the preview is a center crop; the real clips follow the speaker.
- While clips are being made, a preview waits until the job is over.
- Preview of a link was covered by tests with a fake downloader; the real run used a local video file. Please
  try one real link.
- Older issue noticed while reading the Task 5 code (not changed, not tested): closing the backend during a job
  appears to mark that job "cancelled" (`JobWorker.stop` cancels its token) instead of resuming it at the next
  start. Worth a small fix task.

### Suggested commit message
`feat: style step with intro and outro templates, safe-area text and rendered preview`

## Fix: safety rule, Source screen and thumbnails  (2026-12-03)

### Summary
Four fixes after testing on the PC. (1) The safety rule for real tests is now in CLAUDE.md Section 8.
(2) The Source screen shows only one chosen source: picking a file empties the link field and reading a link
drops a file chosen before (card and preview). (3) A local file gets a real thumbnail (one FFmpeg frame about
10% in, remembered on disk) and its card shows the file name with extension, resolution, size and folder, with
the full path as a tooltip. (4) Clip thumbnails on Results no longer use a fixed frame at 1 s: the middle of
the clip is tried first and an almost-black frame is skipped. Checks: backend ruff, ruff format, mypy, pytest
(302) pass; frontend lint, type-check, test (369), build and story build (43 stories, 138 variants) pass.

### What was implemented
- **Safety rule** (CLAUDE.md Section 8): real tests never touch the developer's running app (port 8000), the real
  `jobs.db` or `Videos\OwnClipping`; use another port (e.g. 8765), `OWNCLIPPING_DATA_DIR` and
  `OWNCLIPPING_OUTPUT_DIR` in temp folders, and delete them afterwards. This round's real checks followed it:
  test backend on port 8765 with temp folders, both removed afterwards; port 8000 was not touched.
- **Source screen**: `sourceStore` empties `linkDraft` when a file is chosen (not when the dialog is cancelled),
  drops a file source when a link read starts, and on restore fills the link field only for a link source.
  `SourceCard` shows, for a file: name with extension (heading), `Resolution 1920×1080`, `Size`, the duration and
  `Folder`, with the full path as tooltip on the name and the folder line. New fields come from the backend:
  `file_name`, `file_size_bytes`, `folder`, `file_path`.
- **Local file thumbnail**: `GET /api/source/file/thumbnail` (one frame about 10% in, cached in
  `data/thumbnails`); `thumbnail_url` of a file source points to it with `?v=<source id>`, so a new file never
  shows an old picture. A link source keeps its YouTube thumbnail.
- **Better frame choice** (`ffmpeg_thumbnail.py`): `candidate_seconds` gives the preferred moment first (clip:
  50%, file: 10%) then 50/25/75/10/90%; each is checked with one tiny gray frame and the first with an average
  brightness of at least 20/255 wins (if all are dark, the brightest one). The same code serves clips and files.

### Files created
`frontend/src/features/source/components/SourceCard.test.ts`.

### Files changed
Backend: `app/infrastructure/ffmpeg_thumbnail.py`, `app/application/job_ports.py` (`ThumbnailMaker` signature),
`app/api/{source,jobs,schemas}.py`, `tests/{job_fakes,test_thumbnail,test_source_api,test_results_api}.py`.
Frontend: `core/api/sourceClient.ts` (+test), `features/source/{sourceStore.ts,sourceStore.test.ts,SourceView.test.ts}`,
`features/source/components/{SourceCard.vue,SourceCard.story.vue}`, fixtures in other tests/stories that build a
`SourceInfo`, `locales/en.json` (`source.resolution`, `resolutionLabel`, `sizeLabel`, `folderLabel`; `fromFile`
removed). Docs: `CLAUDE.md`, this file.

### Design decisions
- The source's file details are read from the disk when the response is built (like clip sizes), so a moved
  or grown file is shown as it is now; the domain stays unchanged.
- A link that was chosen before stays when the next link fails (as before); only a *file* is dropped when a link
  is read, because that is the case where two sources looked chosen.
- A frame is called "almost black" below 20 of 255 average brightness; a video that is dark everywhere still gets
  its brightest candidate instead of no picture.

### How to test (step by step on the PC)
1. `scripts\start.ps1`. Source: paste a link, press Enter, then press "Use a file from my PC" and choose a video:
   the link field empties, the card shows the file's picture, `name.ext`, Resolution, Size, Length and Folder;
   hover the name or the folder to see the full path. Cancel the dialog once: nothing changes.
2. Paste a link again: the file card and its preview go away at once and the link card replaces them.
3. Make clips from a video that starts with a dark intro: the card pictures on Results show the middle of each
   clip, not a black frame.

### Known issues / limitations
- Old pictures in `data/thumbnails` are not deleted when another source is chosen (a few KB each; safe to delete
  the folder).
- The picture of a local file is made when it is first requested, so the very first card may show the
  placeholder for a moment.

### Suggested commit message
fix: one chosen source on the Source step, local file thumbnail and details, brighter clip thumbnails

## Task 6: Results screen  (2026-12-03)

### Summary
The Results step now behaves like the Android app's Results screen, on the desktop. **While processing** it shows
a ProgressCard (overall %, "Downloading clip 2 of 4…", "Finding the speaker…", "Creating clip 2 of 4…"), a calm
hint, one row per clip with its own state, and a Cancel button that asks first ("Stop creating clips?").
**When done** it shows a success banner ("Your 4 clips are ready!" + where they are saved), a grid of clips
(thumbnail, number, duration, size) and a small Storage note (free disk space + size of today's clips). A click
plays the clip in a modal player. Each clip has Download, Open folder and Delete (with confirm); a failed clip
has Try again (and there is "Try failed clips again"). The ONE primary button is **Open folder**; the secondary
button is **Make more clips** (back to Clip Settings, same video and settings kept). Reloading the page or
restarting the backend keeps everything because the job table in SQLite and the files on disk are the truth.
Checks: backend ruff, ruff format, mypy, pytest (294) pass; frontend lint, type-check, test (358), build and
story build (43 stories, 138 variants) pass.

### What was implemented
- **Backend**
  - `GET /api/jobs/{id}/clips/{n}/file` streams a finished clip with range requests (the player can seek);
    `?download=true` makes the browser save it. Only files inside the output folder are ever served.
  - `GET /api/jobs/{id}/clips/{n}/thumbnail`: one FFmpeg frame (270 px wide, 1 s in), cached in `data/thumbnails`,
    made again when the clip is newer; 404 when it cannot be made (the card shows a placeholder).
  - `DELETE /api/jobs/{id}/clips/{n}`: deletes the file (only inside the output folder) and marks the clip
    `deleted`; the row stays so clip numbers never change, and a retry never makes a deleted clip again.
  - `POST /api/jobs/{id}/clips/{n}/retry` and `POST /api/jobs/{id}/retry`: failed clips go back to the queue and the
    same worker runs the job again; finished clips are skipped. Refused with `job_running` while any job works.
  - `POST /api/jobs/{id}/open-folder[?position=n]`: opens Explorer on the output folder, with the clip highlighted.
  - `GET /api/storage`: free bytes on the output drive, bytes and count of today's finished clips (local midnight).
  - Clips now report `size_bytes` and `file_missing` (the file was removed outside the app).
  - Domain: `ClipStatus.DELETED` and `ClipStatus.is_made` (done or deleted); new error codes `clip_not_found`,
    `clip_not_ready`, `nothing_to_retry`. Use cases in `application/result_use_cases.py`.
- **Frontend**
  - New design-system components, each with stories (light + dark) and tests: `SuccessBanner`, `ClipCard`,
    `VideoPlayerDialog` (+ `VideoPlayerPanel`, drawn inline in stories because a native modal uses the top layer).
  - `ResultsView` rewritten; `jobStore` got `readyClips`, `failedClips`, `storage`, `removeClip`, `retry`,
    `showFolder`, `actionError`; `jobClient` got the new calls; `StepScreen` got `stay` (the primary button is an
    action, not navigation) and a `secondary` slot; fixtures for tests and stories in `resultsFixtures.ts`.

### Files created
Backend: `app/application/result_use_cases.py`, `app/infrastructure/ffmpeg_thumbnail.py`,
`app/infrastructure/folder_opener.py`, `tests/test_results_api.py`, `tests/test_thumbnail.py`.
Frontend: `core/design-system/components/{SuccessBanner,ClipCard,VideoPlayerDialog,VideoPlayerPanel}.vue`
with `.story.vue` and `.test.ts` (the panel is covered by the dialog files), `features/results/resultsFixtures.ts`,
`features/results/story/ResultsScenario.vue`.

### Files changed
Backend: `app/domain/job.py`, `app/application/{job_ports,job_runner,job_use_cases}.py`,
`app/infrastructure/job_repository.py` (`created_since`), `app/api/{jobs,schemas}.py`, `app/runtime.py`,
`app/config.py` (`thumbnails_dir`), `app/main.py`, `tests/job_fakes.py`.
Frontend: `core/api/jobClient.ts` (+test), `features/results/{ResultsView.vue,ResultsView.story.vue,ResultsView.test.ts,jobStore.ts,jobStore.test.ts}`,
`features/shell/StepScreen.vue`, `core/design-system/tokens.css` (player width), `locales/en.json`, `App.test.ts`.
Docs: `CLAUDE.md`, this file.

### Design decisions
- **Deleting keeps the row** (`deleted`) instead of removing it: "Clip 3" stays "Clip 3", the job stays valid
  after a restart, and a later retry skips it.
- **A missing file is reported, not hidden**: if a finished clip's file was removed by hand, the card says so
  and offers no play or download button.
- **Download uses the browser's own download** from an attachment address, so large files are streamed, not
  loaded into memory. Play uses the same address inline with range support.
- **Open folder runs on the backend** (it is the same PC) with `explorer /select,<file>`.
- **Retry reuses the job**: the worker simply runs it again, the runner already skipped finished clips; the
  overall percent starts at the share that is already finished.
- **"Today"** means since local midnight; the Storage note counts only files that still exist.
- **Calm hint** says the clips keep being made when the page is left (true here: the backend does the work).
- **Style step**: "Create" still goes straight to Results; Task 7 puts Style back between them.

### How to test (step by step on the PC)
1. `scripts\start.ps1`, open http://localhost:5173, choose a video, Clips, press **Create N clips**.
2. **While processing**: the card says "Downloading clip 1 of N…", then "Finding the speaker…" (Follow the person
   only), then "Creating clip 1 of N…" with a growing %. Each row shows Waiting / its step / Done. Press **Cancel**:
   a question appears; "Keep going" changes nothing, "Stop" ends the job and shows "Stopped" with the clips that
   were finished. Reload the page while it runs: the progress comes back and keeps updating.
3. **When done**: the banner says "Your N clips are ready!" and where they are saved; the Storage note shows free
   space and today's clip size. Click a thumbnail: the clip plays in a window (seek works, Escape or Close ends it).
4. **Download** saves the clip through the browser; **Open folder** (on a card) opens Explorer with that file
   selected; **Delete** asks first, then the file disappears from `Videos\OwnClipping`, the card goes away and
   the Storage numbers drop.
5. **Primary "Open folder"** opens the output folder. **Make more clips** returns to Clips with the same video.
6. **Retry**: to see a failure, turn the internet off and make clips from a link; the cards show "No internet
   connection." Turn it on and press **Try again** (one clip) or **Try failed clips again**.
7. **Restart**: close the backend window and start the app again, open Results: the same clips, sizes and
   thumbnails are there. Delete a clip's file in Explorer and reload: that card says the file was moved or deleted.

### Known issues / limitations
- Only the latest job is shown; there is no history of older jobs yet.
- "Make more clips" makes the same clips again if the settings are not changed; names get " (2)" so nothing
  is overwritten.
- The thumbnail is one frame at 1 s; a clip that starts with a black frame there looks dark.
- Opening Explorer, the browser's Save dialog and playback in a real browser were not run by an automated test;
  they are covered by unit tests with fakes and by the manual steps above. I checked the real backend for range
  reads, thumbnail, storage and delete with a real job.
- While testing I accidentally reached the backend you had running on port 8000 (old code) with my test script:
  it created a job there that replaced your current video and clip settings, and wrote two test clips to your
  `Videos\OwnClipping` folder (I deleted those two files; the job row is still in your `jobs.db`).

### Suggested commit message
feat: results screen with progress, clip grid, player, download, delete, retry and storage note

## Task 5: Processing engine and start of a job  (2026-12-03)

### Summary
Pressing **"Create N clips"** on Clip Settings now really makes the clips. The backend has a job runner
(one job at a time, state in SQLite, resumes after a restart, cancel cleans up). Per clip it runs a pipeline
of three steps: **AcquireMedia** (yt-dlp section download with 3 s padding, or the local file in place, or a
cut from a full download), **FindSpeaker** (only for "Follow the person": MediaPipe face detection every
400 ms, smoothing ported from the Android app) and **RenderClip** (exact cut, framing to 1080x1920, libx264
CRF 20 veryfast + AAC). Clips are written to `Videos\OwnClipping\<title>_clip1.mp4`. Progress reaches the
browser through SSE (max 2 updates/s) and a simple Results screen shows the overall bar, the step, every clip
and a Cancel button. Style and captions plug in later by adding a step to the list in `app/runtime.py`.
The disk is checked before a job starts; if it does not fit the job is refused and the numbers are shown.
Checks: backend ruff, ruff format, mypy, pytest (273) pass; frontend lint, type-check, test (318), build and
story build (40 stories, 127 variants) pass.

Real runs on this PC (not only fakes): "Me at the zoo" with Follow the person (2 clips, full download because
the clips cover >40% of a 19 s video; output 1080x1920 h264+aac, and a frame showed the face in the crop);
a 43-minute YouTube lecture, 3 clips of 30 s as section downloads (about 2 min 10 s in total: roughly 25-35 s
download plus 10-15 s render per clip, the temp folder was empty afterwards); and a local 1920x1080 file with
Follow the person (3 clips, the file was untouched, no download). I did not run a full 1-hour video myself:
the steps are below.

### What was implemented
- **Domain (pure)**: `vertical_framing.py`, `crop_path.py` (ports of VerticalFraming.kt, CropPath.kt,
  PlanCropPathUseCase.kt, SubjectTracking.kt with the same test cases: fill gaps, moving average 5, dead zone
  0.04, max pan 0.25/s, clamp, position offset; plus `simplify_path`), `clip_naming.py` (ClipFileNamer.kt plus
  Windows rules), `download_plan.py` (padding, mode choice, cache key), `disk_estimate.py`, `job.py`
  (statuses, steps, errors, percent math, `ProgressThrottle`).
- **Download mode rule**: sections by default; **one full download** when the clips cover more than 40% of the
  video or there are more than 15 clips; a cached full download when "Keep downloaded videos" is on.
  **Keep downloaded videos** (default off, new switch on Clip Settings, stored in the new `app_settings`
  table): the full download stays in `data/cache` and later jobs for the same video reuse it.
- **Application**: `clip_pipeline.py` (steps `AcquireMedia`, `FindSpeaker`, `RenderClip`, `ClipPipeline`),
  `job_runner.py` (prepare media, per-clip failure isolation, finish/cancel/fail, throttled events,
  cleanup of leftovers), `job_worker.py` (one thread + queue), `job_use_cases.py` (`StartJob`, `GetJob`,
  `CancelJob`, `ResumeJobs`), `job_ports.py`.
- **Infrastructure**: `ytdlp_download.py` (subprocess, `--download-sections "*s-e" --force-keyframes-at-cuts`,
  `-S res:1080,vcodec:h264,acodec:aac`), `ffmpeg_commands.py` + `ffmpeg_render.py` (`-ss` before `-i`,
  `-progress pipe:1`, threads = cores - 1, below-normal priority, output written as `.part` then renamed),
  `face_finder.py` (MediaPipe Tasks, model `blaze_face_short_range.tflite` downloaded once to `data/models`,
  frames from an FFmpeg rawvideo pipe), `job_repository.py`, `event_broker.py`, `disk.py` (free space, Videos
  folder via the Windows known-folder API), `process.py`, migration `0004`.
- **API**: `POST /api/jobs`, `GET /api/jobs/latest`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`,
  `GET /api/jobs/{id}/events` (SSE: current state first, heartbeat every 15 s, ends with the job),
  `GET/PUT /api/app-settings`. Refusals use the usual `{error: {code, detail}}`
  (`no_source`, `no_settings`, `job_running`, `not_enough_space` with `needed=..;free=..`).
- **Frontend**: `jobClient.ts` (typed calls + `followJob` over EventSource), `jobStore.ts`,
  `appSettingsStore.ts`, `SwitchField` component (story, test), `formatBytes`, a real `ResultsView`
  (overall `ProgressCard`, one `ClipListItem` per clip, Cancel, folder path), `StepScreen` got `beforeNext`
  and `nextStep`. The Left-Right position slider now also shows for Follow the person.

### Files created
Backend: `app/domain/{vertical_framing,crop_path,clip_naming,download_plan,disk_estimate,job}.py`,
`app/application/{job_ports,clip_pipeline,job_runner,job_worker,job_use_cases}.py`,
`app/infrastructure/{disk,event_broker,face_finder,ffmpeg_commands,ffmpeg_render,job_repository,process,ytdlp_download}.py`,
`app/infrastructure/migrations/0004_job_columns_and_app_settings.sql`, `app/api/jobs.py`, `app/runtime.py`,
tests `job_fakes.py`, `test_{vertical_framing,crop_path,clip_naming,job_rules,ffmpeg_commands,ffmpeg_render_real,job_runner,jobs_api}.py`.
Frontend: `core/api/jobClient(.test).ts`, `core/utils/bytes(.test).ts`, `core/design-system/components/SwitchField(.vue,.story.vue,.test.ts)`,
`features/results/{jobStore,jobStore.test,ResultsView.test}.ts`, `features/app-settings/appSettingsStore(.test).ts`.

### Files changed
Backend: `app/config.py` (cache dir, output folder = Videos\OwnClipping, env override `OWNCLIPPING_OUTPUT_DIR`),
`app/main.py` (runtime, resume, worker start/stop, `JobError` handler), `app/api/schemas.py`,
`app/domain/{framing,source}.py` (Follow the person preview uses the crop position; vertical test shared),
`pyproject.toml` (mypy ignore for mediapipe), `requirements.txt` (mediapipe, numpy, opencv-contrib-python pinned),
`tests/test_clip_settings_api.py`.
Frontend: `ClipSettingsView.vue` (+test), `OutputFormatPanel.vue` (+test), `ResultsView.vue` (+story),
`StepScreen.vue`, `tokens.css` (switch sizes), `locales/en.json`, `App.test.ts`.
Docs: `CLAUDE.md`, this file.

### Design decisions
- **Sections are exact**: with `--force-keyframes-at-cuts` the downloaded file starts at the requested second
  (measured: start_time 0, duration 10.000 s for 5-15 s), so the clip offset is simply `clip.start - section_start`.
  I compared it with and without that flag on a real video: the same picture quality (PSNR about 47 dB), about
  3 s slower. I kept the flag for guaranteed exact cuts.
- **yt-dlp and FFmpeg run as subprocesses** so Cancel can kill them and they can run at below-normal priority.
- **FFmpeg filter size**: the follow-the-person `x` expression is a balanced tree of `if(lt(t,..))` with
  `clip()` segments after `simplify_path`, because a long chain of terms hits FFmpeg's expression depth limit
  (found by a real test with 300 keyframes); very long filters are passed with `-/vf file`.
- **Fit with blur** blurs a 270x480 copy and scales it up, which is much faster than blurring 1080x1920.
- **No face found** (or the model cannot be downloaded offline) falls back to a center crop with the position
  offset, and the clip still succeeds.
- **Resume**: on start, temp files, `*.part` files in output and cache are deleted; clips that were `running`
  go back to `queued`; finished clips are skipped. A finished clip file is never overwritten (`name (2).mp4`).
- **Progress**: the job percent is a weighted sum (the up-front full download counts 40%); the throttle never
  swallows a change of step or clip, and the browser re-reads the job (the truth) when the clip or status changes.
- **Style step is skipped for now**: "Create N clips" goes straight to Results; the Style step is still in
  the indicator and will sit between them again in Task 7.

### How to test (step by step on the PC)
1. `scripts\start.ps1`, open http://localhost:5173. First run only: make sure `backend\.venv` has the new
   packages (the script installs `requirements.txt`; MediaPipe is about 100 MB).
2. **1-hour YouTube video**: paste the link on Source, Next. On Clips keep Auto split 30 s, 5 clips, choose
   "Follow the person" and press **Create 5 clips**. Results opens: the bar shows "Clip 1 of 5 · Downloading
   the video part", then "Finding the speaker", then "Creating the clip". Expected: only about 36 s are
   downloaded per clip (check `data\temp` while it runs: small `.mp4` files, never a whole hour), about
   30-60 s per clip in total on this laptop, and `data\temp` is empty afterwards.
3. Open `Videos\OwnClipping`: `<title>_clip1.mp4` ... `_clip5.mp4`, each 1080x1920, 30 s, sound in sync, the
   speaker kept in view. Move the Left-Right slider and make them again to see the offset move the view.
4. **More than 40% of the video / more than 15 clips**: choose 20 clips: the job makes ONE download first
   (bar says downloading, then the clips are cut from it) and deletes it at the end.
5. **Keep downloaded videos**: switch it on, create clips (full download goes to `data\cache`), then create
   more clips from the same video: no download step is needed. Switch it off and delete `data\cache` to free space.
6. **Local file**: Source, Choose a file, pick a landscape video, Clips, Create. No download step; the file is
   not changed or copied.
7. **Cancel**: press Cancel while a clip is being made: the job turns "Stopped", finished clips stay, no `.part`
   or temp file is left.
8. **Resume**: start a job, close the backend window while it runs, start again: the job continues, finished
   clips are not made twice and half files are gone.
9. **Disk check**: with a very full disk, Create shows "There is not enough free disk space. X are needed but
   only Y are free." and nothing is started.

### Known issues / limitations
- Results is a simple progress view: play, download, delete, retry and "Open folder" are Task 6.
- Section downloads give no byte progress from yt-dlp, so the download part of a clip shows as "working" and
  jumps when it ends. A full download shows a real percentage.
- The face model (about 230 KB) needs internet once; offline the first Follow the person job uses center crop.
- yt-dlp warns that no JavaScript runtime (deno) is installed; some YouTube formats can then be missing. 1080p
  worked on the videos I tried; installing deno removes the warning.
- Cancel with a real yt-dlp/FFmpeg kill is covered by the fake-runner tests and the process helper, not by an
  automated real-process test. I did not run a full 1-hour video myself.
- Style, captions and the Style screen are not part of this task.

### Suggested commit message
feat: processing engine with job runner, section downloads, speaker following and results progress

## Task 4: Clip Settings  (2026-12-03)

### Summary
The Clip Settings step works end to end. **Auto split** (length chips 15/30/45/60/90s + Custom h:mm:ss,
count chips 2/5/10/15/20 + stepper + "Use all (X)", "Start from" under Advanced, live list "Clip 1: 00:00 – 00:30"
with first 6 + "N more" and a warning when the last clip is shorter) and **Manual** (a timeline of the whole
video with two draggable handles plus h:mm:ss fields; add, edit, delete with confirm; selecting a clip seeks
the preview player to its start). **Output format** cards (Original, Fit with blur default, Follow the person,
Center crop + Left-Right slider) with a 9:16 still of the first clip made by the backend with ONE ffmpeg frame
grab from the stream URL (no download). A vertical source hides the vertical modes and says why. A summary
line and the one primary button "Next: Style". Settings are saved in SQLite and survive a reload. The split
rules live in the backend domain and are mirrored in a small TS module; both run the same shared test cases.
I also installed the two Histoire packages you approved: **the red markers are gone** (checked below).
Checks: backend ruff, mypy, pytest (158) pass; frontend lint, type-check, test (280), build and story build
(39 stories, 119 variants) pass. I ran the real backend with a real YouTube link: it returned a correct 9:16
blurred-fit picture (~14 KB), and saved settings were read back.

### What was implemented
- **Domain** (`app/domain/clip_settings.py`): `ClipSettings`, `ClipRange`, `SplitMode`, `OutputMode`, split
  math (`visible_lengths`, `resolve_length`, `available_clip_count`, `max_clip_count`, `visible_counts`,
  `resolve_count`, `split_clips`, `last_clip_is_short`, `manual_clip_error`), `validate_settings` with coded
  `SettingsError`. `app/domain/framing.py` builds the FFmpeg filter text of each output mode (pure strings).
- **Use cases** (`clip_settings_use_cases.py`): `GetClipSettings`, `SaveClipSettings`, `GrabPreviewFrame`.
  Settings are returned only for the video they were made for; a new video starts with defaults.
- **Infrastructure**: SQLite repository (migration `0003_create_clip_settings.sql`), `ffmpeg_frame.py` (one
  frame, `-ss` before `-i`, HTTP headers passed on), `ytdlp_stream.py` (finds a direct stream URL without
  downloading; cached for 20 minutes so slider changes stay fast).
- **API**: `GET/PUT /api/clip-settings`, `GET /api/preview/frame?seconds&mode&position` (JPEG). Errors are
  `{error:{code,detail}}` (`no_source` 409, other settings codes 422, `preview_failed` 502).
- **Source** now also knows `width`, `height`, `is_vertical` (yt-dlp or ffprobe, rotation flags respected).
- **Frontend**: `clipSettingsClient.ts`, `splitMath.ts`, `clipSettingsStore.ts` (follows the chosen video,
  normalizes every change, debounced save), `ClipSettingsView`, `AutoSplitPanel`, `ClipRangeList`,
  `ManualClipsPanel`, `OutputFormatPanel`, `OutputFramePreview`, new design-system `PositionSlider`,
  `SourcePreview` can seek (local video directly, YouTube via the official player's message API).
- **Shared test cases**: `shared/clip-split-cases.json` is read by pytest and vitest.
- **Histoire red markers**: installed `@vitest/browser-playwright@5.1.2`, `playwright@1.65.2` (exact pins) and
  Chromium.

### Files created
- Backend: `app/domain/clip_settings.py`, `app/domain/framing.py`, `app/application/preview_ports.py`,
  `app/application/clip_settings_use_cases.py`, `app/infrastructure/clip_settings_repository.py`,
  `ffmpeg_frame.py`, `ytdlp_stream.py`, `migrations/0003_create_clip_settings.sql`, `app/api/clip_settings.py`;
  tests `test_clip_settings_domain.py`, `test_clip_settings_api.py`, `test_ffmpeg_frame_real.py` (runs real
  ffmpeg on all four modes; skipped if ffmpeg is missing).
- `shared/clip-split-cases.json`.
- Frontend: `core/api/clipSettingsClient.ts` (+test), `core/design-system/components/PositionSlider.vue`
  (+story, +test), `features/clip-settings/` `splitMath.ts`, `clipSettingsStore.ts`, `useDebouncedValue.ts`
  (+tests), `components/` `AutoSplitPanel`, `ClipRangeList`, `ManualClipsPanel`, `OutputFormatPanel`,
  `OutputFramePreview` (each with story in light and dark, and tests), `ClipSettingsView.test.ts`.

### Files changed
- Backend: `domain/source.py` (width/height/is_vertical), `source_ports.py`, `source_use_cases.py`,
  `media_probe.py`, `api/schemas.py`, `main.py`.
- Frontend: `ClipSettingsView.vue` and its story, `SourcePreview.vue` (seek, `enablejsapi=1`),
  `sourceClient.ts` (+ fixtures in tests and stories), `core/utils/time.ts` (`formatClipTime`),
  `tokens.css` (`--size-frame-vertical`), `tokens.contrast.test.ts` (danger text on the soft indigo),
  `locales/en.json` (`clipSettings.*`), `package.json` and lock file (two dev packages).
- `CLAUDE.md` (status, roadmap).

### Design decisions
- **Math choices** (the Android source was not available, so I followed your description): a shorter last
  clip counts as a clip, so a 100 s video at 30 s gives 4 clips (the last 10 s, with the warning). A preset
  is hidden when it is not shorter than the video; custom lengths are limited to 1 s .. video length. Counts
  that do not fit are hidden; the cap is 100. Times are whole seconds.
- **One truth for rules**: backend domain validates on save; the TS mirror only gives instant feedback. Both
  pass the same JSON cases, so they cannot drift apart.
- **Settings belong to one video.** A new video resets them; saving is refused (409) if the video changed.
- **Preview cost**: one frame per picture, a 20 minute address cache, and the browser waits 300 ms after the
  last slider move before asking. Preview is 270x480, small and fast.
- **Follow the person**: person finding belongs to Task 5, so the preview shows the center and says so.
- **Center crop position** is shown only for Center crop (the only mode it changes).
- **New base component `PositionSlider`** (a labelled 0-100 slider) because no existing component fit; the
  timeline for manual clips reuses `TimelineRange`.

### How to test (step by step on the PC)
1. `scripts\start.ps1`, open http://localhost:5173, choose a video on the Source step (a YouTube link, or a file).
2. Press "Next: Choose clips" to reach Clip settings. Check the defaults: 30s chip chosen, 5 clips, Fit with blur.
3. Try the length chips and Custom (type `0:00:40`); hidden presets for a short video; the count chips, stepper
   and "Use all (X)"; open Advanced and set "Start from". Check the list "Clip 1: 00:00 – 00:30", "N more",
   and the warning when the last clip is shorter.
4. Switch to Manual: drag the two handles, type times, add a clip, select clips (the player jumps to their start),
   delete one (a confirm dialog appears).
5. Choose each output format; Center crop shows the Left-Right slider and the picture on the right updates.
6. Reload the page: the settings are still there. Choose another video: they start fresh.
7. With a phone (vertical) video file: only "Original" is offered with an explanation.
8. Histoire: `npm run story:dev` in `frontend`: the sidebar circles are grey, no red marks.

### Known issues / limitations
- I did not click through the UI in a real browser; behaviour is covered by component tests and a real backend run.
- The YouTube seek (sent as a message to the official player) is tested only with a mock; please check that
  selecting a manual clip jumps the embedded player. Other sites show only a thumbnail, so there is nothing to seek.
- The preview picture for a link needs internet and takes a few seconds the first time (yt-dlp must find the address).
- "Follow the person" shows the center until Task 5 adds person finding.
- Histoire check: I read the colors of all 59 sidebar status icons in headless Chrome (all the same grey) and
  found no "Test collection failed" message; I did not open the Tests pane by hand.

### Suggested commit message
```
feat: clip settings step with auto split, manual timeline, output formats and frame preview
```

## Task 3: Source step  (2026-12-03)

### Summary
The Source step works end to end: paste a link (or use the Paste button), or pick a file from the PC
through a native file dialog. The backend reads title, channel, duration, thumbnail, live state and formats
with yt-dlp **without downloading anything**; the UI shows a loading state, then a video card and a preview
(YouTube's official embedded player, or the local file in a `<video>`). The chosen video is stored in SQLite,
so a reload keeps it. I also added the automated contrast test (one real failure found and fixed) and fixed
the ConfirmDialog stories. The Histoire red-circle cause was found here and fixed in Task 4 (see "Histoire red circle").
Checks: backend ruff, mypy, pytest (80) pass; frontend lint, type-check, test (163), build and story build
(33 stories, 99 variants) pass. The real backend was started and tested with a real YouTube link, a removed
video, a bad link, a generic page, a real mp4 (range streaming) and a non-video file.

### What was implemented
- **Domain** (`app/domain/source.py`): `Source`, `LiveStatus`, `SourceErrorCode`, `SourceError`, link cleaning
  (`normalize_link`), YouTube id parsing, `classify_ytdlp_error` (maps yt-dlp messages to codes), and
  `source_from_info` (yt-dlp dict to `Source`). `is_clippable` is false while a stream is live, upcoming or
  still processing; a finished live stream (`was_live`) is a normal video.
- **Use cases**: `ReadLinkMetadata`, `RegisterLocalFile`, `GetCurrentSource`, `ClearSource`, `UpdateYtDlp`
  (ports in `source_ports.py`).
- **Infrastructure**: yt-dlp wrapper (`download=False`, `skip_download`, `noplaylist`), ffprobe probe,
  pip-based yt-dlp updater, tkinter file dialog, SQLite repository (migration `0002_create_source_session.sql`,
  one row).
- **API**: see CLAUDE.md "What works now". Errors: `{error: {code, detail}}` with a status per code.
- **Frontend**: `sourceClient.ts` + shared `requestJson` (typed errors, unreachable backend code),
  `sourceStore` (link text, source, phase, error, yt-dlp update; ignores slow stale answers), `SourceView`
  with `LinkInput`, `SourceCard`, `SourcePreview`, `SourceErrorState`. Primary button "Next: Choose clips",
  disabled until the video is ready; a live stream shows "This stream is still live. Clips can be made after it ends."
  Friendly title and fix text for every error code (invalid link, private/removed, login required, unsupported
  site, no internet, outdated yt-dlp with an "Update yt-dlp" button that updates and re-reads the link, and more).
- **Contrast test**: `tokens.contrast.test.ts` + `contrast.ts` read `tokens.css`, both themes, 77 pairs:
  text 4.5:1 on every surface it is used on, 3:1 for borders, focus ring, icons and progress bars, plus the
  thumbnail badge. It found one real failure: light `--color-border-strong` on the page background was 2.91:1;
  changed `#8a92a3` to `#838b9c` (3.19:1). Decorative `--color-border` is intentionally not asserted.
- **ConfirmDialog stories**: a native `<dialog>` opens in the browser top layer, so only one can be open at a
  time. The visible box is now its own component, `ConfirmDialogPanel`, which the real dialog contains. The
  stories draw the panel inline: default and destructive, each in light and dark side by side. One extra
  variant keeps a real interactive modal.

### Histoire red circle
- **What it means:** the red filled circle with an x is Histoire's "tests failing" marker. Histoire 1.0
  has a Tests pane that tries to collect story tests when it connects, using Vitest browser mode. That needs
  the packages `@vitest/browser-playwright` and `playwright` (and a Chromium). They are not installed, so
  collection fails with `HistoireSdkError: histoire test runs stories in a browser and requires
  @vitest/browser-playwright and playwright` and every variant (74 then, 99 now) is marked "failed to collect".
  I confirmed this by running `histoire dev` and driving it with headless Chrome ("Test collection failed",
  "Needs attention 74"). It is not a render error: all stories render and `story:build` succeeds.
- **Fix:** applied in Task 4 (the two packages and Chromium were installed after your OK); the red marks are gone.

### Files created
Backend: `app/domain/source.py`, `app/application/source_ports.py`, `source_use_cases.py`,
`app/infrastructure/ytdlp_reader.py`, `media_probe.py`, `ytdlp_update.py`, `file_picker.py`,
`source_repository.py`, `migrations/0002_create_source_session.sql`, `app/api/source.py`,
tests `test_source_domain.py`, `test_source_use_cases.py`, `test_source_infrastructure.py`, `test_source_api.py`.
Frontend: `core/api/sourceClient.ts` (+ test), `core/design-system/contrast.ts`, `tokens.contrast.test.ts`,
`components/ConfirmDialogPanel.vue`, `features/source/sourceStore.ts` (+ test), `SourceView.test.ts`,
`features/source/components/` (LinkInput, SourceCard, SourcePreview, SourceErrorState with stories; tests for
LinkInput and SourcePreview).

### Files changed
Backend: `app/main.py` (router, error handler, settings in app state), `app/api/schemas.py`, `pyproject.toml`
(mypy override for yt_dlp, test lint ignores). Frontend: `core/api/client.ts` (shared `requestJson`),
`App.vue` (restores the source on load), `App.test.ts`, `SourceView.vue` and story, `StepScreen.vue`
(`primaryLabel`, `primaryDisabled`), `TextField.vue` (`large`), `ConfirmDialog.vue` and story, `tokens.css`,
`locales/en.json`, `CLAUDE.md`.

### Design decisions
- **Local file = native dialog, not upload.** A browser file input hides the real path, and uploading would
  copy a possibly huge file. The backend runs on this PC, so it opens the Windows file dialog (tkinter) and
  uses the file in place. A path-based endpoint exists too (used by tests).
- **Preview of local files** goes through `GET /api/source/file`, which serves only the registered file with
  range support. Browsers play mp4/webm/mov; other containers (mkv, avi) may not preview, but clips can still
  be made from them later.
- **Metadata read is a normal request**, not a job: a few seconds at most and no heavy work. The job runner
  arrives in Task 5. Handlers are plain `def`, so FastAPI uses worker threads.
- **yt-dlp update** runs pip in the app's venv and then drops yt-dlp from `sys.modules`, so the new version
  is used without a restart. `requirements.txt` still pins the older version; it is not rewritten.
- **Error codes, not texts, cross the API**; all wording is in `en.json`.
- **Embed domain** is `youtube-nocookie.com`. Videos whose owner disabled embedding show YouTube's own message
  inside the player; the card and Next button still work.
- "Available formats" are stored as a list of video heights (not shown in the UI yet; Task 5 will use them).

### How to test (step by step on the PC)
1. `.\scripts\start.ps1`. The Source screen shows the link field, Paste, "Use a file from my PC", the note,
   and a disabled "Next: Choose clips".
2. Paste `https://www.youtube.com/watch?v=jNQXAC9IVRw` and press Enter (or click Paste with it copied). You see
   "Reading video details…", then the card (title, channel, 0:00:19) and the YouTube player on the right.
3. Reload the page: the video is still there. "Choose another video" clears it.
4. Try `hello` (invalid link), `https://www.youtube.com/watch?v=zzzzzzzzzzz` (unavailable), an age-restricted
   video (login message), and switch off Wi-Fi (no internet).
5. Click "Use a file from my PC", choose an .mp4: the card shows the file name and it plays on the right.
   Cancel the dialog: nothing changes.
6. Paste a link to a stream that is live right now: the warning appears and Next stays disabled.
7. Checks: frontend `npm run lint`, `type-check`, `test`, `build`; backend `ruff check .`, `mypy`, `pytest`.

### Known issues / limitations
- Not clicked through in a browser by me; the native file dialog and live-stream behaviour were not exercised
  for real (no live stream to test). yt-dlp's live fields were covered with mocked output.
- The "outdated yt-dlp" detection is based on yt-dlp message phrases; new wording may fall back to
  "Something went wrong" (which still offers Try again).
- SourceView has one Histoire variant; its states are shown by the component stories.

### Suggested commit message
```
feat: source step with yt-dlp metadata, file picker, preview, contrast test
```

## Task 2: Design system  (2026-12-03)

### Summary
Built the design tokens (light + dark, OS-following plus a toggle) and every reusable component
from CLAUDE.md Section 5, each with Histoire stories shown in light and dark side by side.
AppShell now has the top bar, a two-column body and a sticky action bar, and the four views use it.
Frontend lint, type-check, tests (47), build and the Histoire story build (29 stories, 74 variants)
pass. No backend code changed, so backend checks were not re-run.

### What was implemented
- **Tokens**: colors written once as `light-dark(light, dark)`; `color-scheme` picks the theme (OS by
  default, `.light` / `.dark` classes override, also on nested elements). Indigo primary, calm neutral
  surfaces, success / warning / danger / info colors with soft backgrounds, spacing, radius, shadows,
  type scale (system font), sizes, focus ring, reduced-motion handling.
- **Theme toggle**: `themeStore` (follow system, toggle to opposite, saved in localStorage) + `ThemeToggle`.
- **Components** (24): PrimaryButton (the only primary style), SecondaryButton, TextButton, IconButton,
  AppCard, SectionHeader, TextField, TimeInput, ChipSelector, SegmentedSelector, OptionCard,
  NumberStepper, ProgressCard, EmptyState, ErrorState, LoadingState, InfoHint, ConfirmDialog,
  VideoThumbnail, ClipListItem, TimelineRange, AppShell, StepIndicator, ThemeToggle.
- **AppShell**: top bar (brand, steps, tools), two columns (settings left, sticky preview right, stacked
  below 60rem), sticky bottom bar with the primary button at the right, skip link.
- **Views** use `StepScreen` (AppShell + stores + router) and fill the `settings` / `preview` slots.
- **Logic helpers**: `formatTime` / `parseTime`, `clamp` / `moveHandle`, `useRadioGroup` (arrow keys).

### Files created
`frontend/src/core/design-system/components/` (AppCard, ChipSelector, ClipListItem, ConfirmDialog,
ErrorState, IconButton, InfoHint, LoadingState, NumberStepper, OptionCard, ProgressCard, SectionHeader,
SegmentedSelector, TextButton, TextField, ThemeToggle, TimeInput, TimelineRange, VideoThumbnail, each
with `.story.vue`; tests for ChipSelector, ConfirmDialog, NumberStepper, TimeInput, TimelineRange),
`core/design-system/story/ThemePair.vue`, `core/design-system/useRadioGroup.ts` (+ test),
`core/theme/themeStore.ts` (+ test), `core/utils/time.ts`, `core/utils/range.ts` (+ tests),
`features/shell/StepScreen.vue`, `src/test-setup.ts`.

### Files changed
`tokens.css`, `base.css`, `AppShell.vue`, `PrimaryButton.vue` (loading spinner), `StepIndicator.vue`
(narrow layout), all stories of the Task 1 components, `App.vue` (now only RouterView + init), the four
views, `locales/en.json`, `histoire.setup.ts` (Pinia + memory router), `vite.config.ts` (test setup file),
`eslint.config.js` (`no-undef` off for TS/Vue, TypeScript checks names), `CLAUDE.md`.

### Design decisions
- **`light-dark()` instead of duplicated dark blocks**: one definition per color, and both themes can
  show side by side in stories. Needs a modern browser (Chrome/Edge 123+, Firefox 120+).
- **StepScreen**: views render AppShell through it so the top bar, Back and the primary button are
  identical everywhere without repeating code in four views.
- **Native controls for accessibility**: `<dialog>` for ConfirmDialog (focus trap, Escape), two native
  range inputs for TimelineRange (keyboard for free), radio-group pattern for chips and segments.
- **Destructive confirm** uses a danger TextButton, so no second primary style exists.
- **Only a few CSS literals remain**: media-query breakpoints (CSS cannot use variables there) and
  aspect ratios.
- Contrast was chosen by token pairing (text on surfaces, normal text on soft status backgrounds); no
  automated contrast tool was run.

### How to test (step by step on the PC)
1. In `frontend\` run `npm run story:dev`; open each component and check light and dark side by side.
2. Try keyboard use: Tab through chips (arrow keys move the choice), the steppers, the timeline handles
   (arrow keys), and open the ConfirmDialog (Escape closes it).
3. Run `.\scripts\start.ps1`; the top bar shows the step indicator and a theme toggle. Toggle it, reload
   (it is remembered). Narrow the window: the preview stacks under the settings.
4. Checks: `npm run lint`, `npm run type-check`, `npm run test`, `npm run build`.

### Known issues / limitations
- Not checked visually in a browser by me, and contrast was not measured with a tool: please look at the
  stories once in both themes.
- ConfirmDialog tests use a small stub of the dialog API because jsdom lacks it.
- Stories contain sample text (demo data); all app UI text is in `en.json`.
- Task 3+ will add `primary disabled` state wiring to `StepScreen` when screens need it.

### Suggested commit message
```
feat: design system with tokens, reusable components and stories
```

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
