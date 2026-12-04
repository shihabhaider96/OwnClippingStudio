"""Cuts, frames and styles one clip by running FFmpeg."""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, RenderRequest, StepFailedError
from app.domain.disk_estimate import says_disk_full
from app.domain.style_layout import FontMetrics
from app.infrastructure.ffmpeg_commands import (
    FILTER_FILE_THRESHOLD,
    build_render_command,
    build_styled_command,
    build_video_filter,
    parse_progress_seconds,
)
from app.infrastructure.ffmpeg_style import CAPTION_FILE, CAPTION_FONT_DIR, build_styled_graph
from app.infrastructure.font_metrics import BundledFontMetrics, font_path
from app.infrastructure.process import run_streaming

logger = logging.getLogger(__name__)

_GRAPH_FILE = "graph.filter"


class FfmpegClipRenderer:
    """Renders a clip with AAC audio, below normal priority.

    Video is encoded on the graphics card (NVENC) when asked, otherwise with libx264 (CRF 20,
    veryfast). A clip the card fails on is made again on the processor.
    """

    def __init__(
        self,
        scratch_dir: Callable[[], Path],
        metrics: FontMetrics | None = None,
        use_gpu: Callable[[], bool] = lambda: False,
    ) -> None:
        """Remember where scratch files go and whom to ask whether the card should be used.

        The temp folder is asked for each time, because the work folder can move.
        """
        self._scratch_dir = scratch_dir
        self._metrics = metrics or BundledFontMetrics()
        self._use_gpu = use_gpu

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Write the clip to `request.output_path`, reporting progress from FFmpeg's output.

        Raises:
            StepFailedError: `ffmpeg_failed` (with FFmpeg's message) or `ffmpeg_missing`.
            Cancelled: when the job was cancelled.
        """
        # FFmpeg runs inside its own folder, so the files are named with their full paths.
        cold = request.cold_open
        request = replace(
            request,
            input_path=request.input_path.resolve(),
            output_path=request.output_path.resolve(),
            cold_open=None if cold is None else replace(cold, path=cold.path.resolve()),
        )
        work = self._scratch_dir() / f"{request.output_path.name}.work"
        work.mkdir(parents=True, exist_ok=True)
        try:
            # Previews are small drafts that libx264 makes quickly; only exports use the card.
            if not request.draft and self._use_gpu():
                try:
                    self._encode(request, work, on_progress, cancel, on_gpu=True)
                    return
                except StepFailedError as error:
                    if error.code != "ffmpeg_failed":
                        raise
                    logger.warning("The graphics card failed on a clip; using the processor")
                    request.output_path.unlink(missing_ok=True)
            self._encode(request, work, on_progress, cancel, on_gpu=False)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _encode(
        self,
        request: RenderRequest,
        work: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
        *,
        on_gpu: bool,
    ) -> None:
        """Build the command for one encoder and run it."""
        if request.style.is_none and request.cold_open is None:
            command, length = self._plain(request, work, on_gpu), request.length
        else:
            command, length = self._styled(request, work, on_gpu)
        self._run(request, command, length, work, on_progress, cancel)

    @staticmethod
    def _plain(request: RenderRequest, work: Path, on_gpu: bool) -> list[str]:
        """The command of a clip without a style."""
        video_filter = build_video_filter(request)
        if len(video_filter) <= FILTER_FILE_THRESHOLD:
            return build_render_command(request, video_filter, filter_is_file=False, on_gpu=on_gpu)
        (work / _GRAPH_FILE).write_text(video_filter, encoding="utf-8")
        return build_render_command(request, _GRAPH_FILE, filter_is_file=True, on_gpu=on_gpu)

    def _styled(self, request: RenderRequest, work: Path, on_gpu: bool) -> tuple[list[str], float]:
        """Write the words and fonts into `work`; return the command and the output length."""
        styled = build_styled_graph(request, self._metrics)
        for name, text in styled.text_files.items():
            (work / name).write_text(text, encoding="utf-8", newline="")
        for font in styled.fonts:
            shutil.copyfile(font_path(font), work / f"{font.value}.ttf")
        if styled.captions is not None:
            (work / CAPTION_FILE).write_text(styled.captions, encoding="utf-8")
            fonts = work / CAPTION_FONT_DIR
            fonts.mkdir(exist_ok=True)
            for font in styled.caption_fonts:
                shutil.copyfile(font_path(font), fonts / f"{font.value}.ttf")
        in_file = len(styled.graph) > FILTER_FILE_THRESHOLD
        if in_file:
            (work / _GRAPH_FILE).write_text(styled.graph, encoding="utf-8")
        command = build_styled_command(
            request,
            _GRAPH_FILE if in_file else styled.graph,
            graph_is_file=in_file,
            audio_label=styled.audio_label,
            on_gpu=on_gpu,
        )
        return command, styled.total_seconds

    @staticmethod
    def _run(
        request: RenderRequest,
        command: list[str],
        length: float,
        work: Path,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> None:
        """Run FFmpeg inside `work`; `length` is the length of the finished file."""

        def on_line(line: str) -> None:
            """Turn FFmpeg's "written so far" lines into progress."""
            seconds = parse_progress_seconds(line)
            if seconds is not None and length > 0:
                on_progress(min(1.0, seconds / length))

        try:
            code, tail = run_streaming(command, on_line, cancel, cwd=work)
        except FileNotFoundError as error:
            raise StepFailedError("ffmpeg_missing", "ffmpeg was not found on PATH.") from error
        if code != 0 or not request.output_path.is_file():
            logger.warning("ffmpeg failed (%s): %s", code, tail)
            raise StepFailedError("disk_full" if says_disk_full(tail) else "ffmpeg_failed", tail)
