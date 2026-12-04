"""Renders short, low resolution previews of a style on its own background thread.

Only the newest request matters: asking again cancels the render that is running. A preview waits
for a running clip job (one heavy job at a time). It uses the same renderer as the clips, so it
shows what the export will contain. "Follow the person" is previewed as a fixed centre crop,
because finding faces would make the preview slow.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import threading
import uuid
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from app.application.cold_open_request import with_cold_open
from app.application.heavy_work import HeavySlot
from app.application.job_ports import (
    Cancelled,
    CancelToken,
    ClipRenderer,
    ColdOpen,
    JobFolders,
    MediaDownloader,
    RenderRequest,
    StepFailedError,
)
from app.application.job_runner import find_cached
from app.application.source_ports import MediaProbe
from app.domain.caption_preview import shift_lines
from app.domain.captions import CaptionLine
from app.domain.clip_settings import ClipRange, ClipSettings, whole_seconds
from app.domain.clip_style import ClipStyle, PreviewPart, StyleError, StyleErrorCode
from app.domain.cold_open import lines_with_cold_open
from app.domain.download_plan import cache_key, padded_range
from app.domain.part_numbering import PartNumbering
from app.domain.source import Source, SourceError, SourceKind
from app.domain.style_preview import preview_plan, preview_size
from app.domain.vertical_framing import position_to_offset

logger = logging.getLogger(__name__)

# Downloaded sections kept for the next preview (changing a text needs no new download).
_KEPT_SECTIONS = 4
_KEPT_STATES = 20
_SECTION_PREFIX = "section_"


class PreviewStatus(StrEnum):
    """Where a preview is."""

    # Behind a clip job or an older render that is still stopping.
    WAITING = "waiting"
    RENDERING = "rendering"
    READY = "ready"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_final(self) -> bool:
        """True when nothing will change any more."""
        return self in (PreviewStatus.READY, PreviewStatus.FAILED, PreviewStatus.CANCELLED)


@dataclass(frozen=True, slots=True)
class PreviewState:
    """What the frontend is told about a preview; `error` is a stable code."""

    id: str
    status: PreviewStatus
    error: str | None = None


@dataclass(frozen=True, slots=True)
class PreviewRequest:
    """Everything a preview depends on, taken when it was asked for."""

    source: Source
    settings: ClipSettings
    style: ClipStyle
    part: PreviewPart
    clips: list[ClipRange]
    # The caption lines of the first clip, and the words shown while it has none.
    lines: tuple[CaptionLine, ...] = ()
    sample_text: str = ""
    # For a first clip made from a moment: its hook line and the part played first.
    hook_text: str = ""
    cold_open: ClipRange | None = None


class StylePreviewService:
    """Makes one preview at a time and remembers the last two finished files."""

    def __init__(
        self,
        downloader: MediaDownloader,
        probe: MediaProbe,
        renderer: ClipRenderer,
        folders: JobFolders,
        slot: HeavySlot,
    ) -> None:
        """Wire yt-dlp, ffprobe, FFmpeg, the folders and the slot shared with clip jobs."""
        self._downloader = downloader
        self._probe = probe
        self._renderer = renderer
        self._folders = folders
        self._slot = slot
        self._condition = threading.Condition()
        self._pending: tuple[str, PreviewRequest, CancelToken] | None = None
        self._latest: tuple[str, CancelToken] | None = None
        self._states: dict[str, PreviewState] = {}
        # Finished previews, oldest first; the one before the newest may still be playing.
        self._ready: list[str] = []
        self._thread: threading.Thread | None = None
        self._stopping = False

    @property
    def folder(self) -> Path:
        """Where previews live: inside the temp folder, so a restart removes them."""
        return self._folders.temp / "preview"

    def start(self, request: PreviewRequest) -> PreviewState:
        """Cancel the preview in progress and queue this one."""
        preview_id = uuid.uuid4().hex
        token = CancelToken()
        state = PreviewState(preview_id, PreviewStatus.WAITING)
        self.cancel()
        with self._condition:
            self._states[preview_id] = state
            for old in list(self._states)[:-_KEPT_STATES]:
                del self._states[old]
            self._latest = (preview_id, token)
            self._pending = (preview_id, request, token)
            self._stopping = False
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, name="preview", daemon=True)
                self._thread.start()
            self._condition.notify_all()
        return state

    def cancel(self) -> None:
        """Stop the preview in progress (finished previews stay)."""
        with self._condition:
            latest, self._latest = self._latest, None
            self._pending = None
            if latest is not None:
                self._set_state(latest[0], PreviewStatus.CANCELLED, None)
        if latest is not None:
            latest[1].cancel()

    def stop(self) -> None:
        """Cancel and end the thread."""
        self.cancel()
        with self._condition:
            self._stopping = True
            thread, self._thread = self._thread, None
            self._condition.notify_all()
        if thread is not None:
            thread.join(timeout=10)

    def state(self, preview_id: str) -> PreviewState:
        """The state of a preview.

        Raises:
            StyleError: `PREVIEW_NOT_FOUND`.
        """
        with self._condition:
            state = self._states.get(preview_id)
        if state is None:
            raise StyleError(StyleErrorCode.PREVIEW_NOT_FOUND, preview_id)
        return state

    def file(self, preview_id: str) -> Path:
        """The video of a finished preview.

        Raises:
            StyleError: `PREVIEW_NOT_FOUND` when it is unknown, unfinished or already deleted.
        """
        with self._condition:
            known = preview_id in self._ready
        path = self.folder / f"{preview_id}.mp4"
        if not known or not path.is_file():
            raise StyleError(StyleErrorCode.PREVIEW_NOT_FOUND, preview_id)
        return path

    def _set_state(self, preview_id: str, status: PreviewStatus, error: str | None) -> None:
        """Change a preview that has not ended yet; the caller holds the condition."""
        state = self._states.get(preview_id)
        if state is not None and not state.status.is_final:
            self._states[preview_id] = replace(state, status=status, error=error)

    def _update(self, preview_id: str, status: PreviewStatus, error: str | None = None) -> None:
        """Change the state of a preview, unless it already ended (cancelled while rendering)."""
        with self._condition:
            self._set_state(preview_id, status, error)

    def _loop(self) -> None:
        """Take the newest request and render it, until told to stop."""
        while True:
            with self._condition:
                while self._pending is None and not self._stopping:
                    self._condition.wait()
                if self._pending is None:
                    return
                preview_id, request, token = self._pending
                self._pending = None
            self._run(preview_id, request, token)

    def _run(self, preview_id: str, request: PreviewRequest, token: CancelToken) -> None:
        """Render one preview and record how it ended."""
        try:
            with self._slot.hold(token) as held:
                if not held:
                    return
                self._update(preview_id, PreviewStatus.RENDERING)
                self._render(preview_id, request, token)
            self._remember(preview_id)
            self._update(preview_id, PreviewStatus.READY)
        except Cancelled:
            self._update(preview_id, PreviewStatus.CANCELLED)
        except StepFailedError as error:
            logger.warning("Preview failed: %s %s", error.code, error.detail)
            self._update(preview_id, PreviewStatus.FAILED, error.code)
        except SourceError as error:
            logger.warning("Preview source unreadable: %s", error.detail)
            self._update(preview_id, PreviewStatus.FAILED, "no_video")
        except Exception:
            logger.exception("Preview crashed")
            self._update(preview_id, PreviewStatus.FAILED, "unexpected")

    def _render(self, preview_id: str, request: PreviewRequest, token: CancelToken) -> None:
        """Get the few seconds of the first clip and render them with the style."""
        window, lines = preview_plan(
            request.clips[0], request.part, request.lines, request.sample_text
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        media, offset = self._media(preview_id, request.source, window, token)
        info = self._probe.probe(str(media))
        if not info.has_video or not info.width or not info.height:
            raise StepFailedError("no_video", str(media))
        final = self.folder / f"{preview_id}.mp4"
        part = final.with_name(final.name + ".part")
        render = RenderRequest(
            input_path=media,
            output_path=part,
            start_offset=offset,
            length=float(window.length),
            mode=request.settings.output_mode,
            source_width=info.width,
            source_height=info.height,
            crop_path=None,
            position_offset=position_to_offset(request.settings.crop_position),
            style=request.style.only(request.part),
            numbering=PartNumbering.of(1, len(request.clips)),
            has_audio=info.has_audio,
            frame_rate=info.frame_rate,
            output_size=preview_size(request.settings.output_mode, info.width, info.height),
            draft=True,
            captions=lines if request.style.captions.is_on else (),
        )
        if request.hook_text:
            render = replace(render, style=replace(render.style, intro_text=request.hook_text))
        if request.cold_open is not None and request.part is PreviewPart.INTRO:
            render = self._with_opening(preview_id, request, request.cold_open, render, token)
        try:
            self._renderer.render(render, lambda _: None, token)
            os.replace(part, final)
        finally:
            part.unlink(missing_ok=True)

    def _with_opening(
        self,
        preview_id: str,
        request: PreviewRequest,
        opening: ClipRange,
        render: RenderRequest,
        token: CancelToken,
    ) -> RenderRequest:
        """The intro preview of a clip with a cold open; the opening is fetched on its own."""
        media, offset = self._media(preview_id, request.source, opening, token)
        at = opening.start_ms - request.clips[0].start_ms
        length_ms = opening.length_ms
        combined = with_cold_open(render, ColdOpen(media, offset, opening.length), 0)
        if request.style.captions.is_on:
            # The opening's words lie elsewhere in the clip than the seconds this preview shows.
            first = [
                line
                for line in lines_with_cold_open(request.lines, at, length_ms)
                if line.start_ms < length_ms
            ]
            later = shift_lines(render.captions, -length_ms, round(combined.length * 1000))
            combined = replace(combined, captions=(*first, *later))
        return combined

    def _media(
        self, preview_id: str, source: Source, window: ClipRange, token: CancelToken
    ) -> tuple[Path, float]:
        """The file to read and where the window starts in it.

        A local file or a kept download is read in place; otherwise only the window (with the usual
        padding) is downloaded, and kept for the next preview.
        """
        if source.kind is SourceKind.FILE and source.file_path:
            return Path(source.file_path), float(window.start)
        if not source.url:
            raise StepFailedError("unavailable", "The source has no link.")
        key = cache_key(source.youtube_video_id, source.url)
        cached = find_cached(self._folders.cache, key)
        if cached is not None:
            return cached, float(window.start)
        section = padded_range(window, whole_seconds(source.duration_seconds or 0))
        digest = hashlib.sha256(f"{key}:{section[0]}-{section[1]}".encode()).hexdigest()[:16]
        name = f"{_SECTION_PREFIX}{digest}"
        offset = float(window.start - section[0])
        kept = find_cached(self.folder, name)
        if kept is not None:
            return kept, offset
        # Downloaded in its own folder, so a cancelled download never looks like a finished one.
        scratch = self.folder / preview_id
        try:
            downloaded = self._downloader.download_section(
                source.url, section, scratch / name, lambda _: None, token
            )
            target = self.folder / downloaded.name
            os.replace(downloaded, target)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return target, offset

    def _remember(self, preview_id: str) -> None:
        """Keep the two newest previews and a few downloaded sections; delete the rest."""
        with self._condition:
            self._ready = [*self._ready, preview_id][-2:]
            keep = {f"{name}.mp4" for name in self._ready}
        sections = sorted(
            self.folder.glob(f"{_SECTION_PREFIX}*"), key=lambda path: path.stat().st_mtime
        )
        previews = [
            path for path in self.folder.glob("*.mp4") if not path.name.startswith(_SECTION_PREFIX)
        ]
        for path in [*sections[:-_KEPT_SECTIONS], *(p for p in previews if p.name not in keep)]:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # Still being played; a later preview or the next start removes it.
                logger.info("Could not delete %s yet", path)
