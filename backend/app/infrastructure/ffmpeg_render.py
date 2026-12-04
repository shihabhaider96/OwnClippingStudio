"""Cuts, frames and styles one clip by running FFmpeg."""

from __future__ import annotations

import logging
import shutil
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
    """Renders a clip with libx264 (CRF 20, veryfast) and AAC audio, below normal priority."""

    def __init__(self, scratch_dir: Path, metrics: FontMetrics | None = None) -> None:
        """Remember where filter and text files may be written (the temp folder)."""
        self._scratch_dir = scratch_dir
        self._metrics = metrics or BundledFontMetrics()

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Write the clip to `request.output_path`, reporting progress from FFmpeg's output.

        Raises:
            StepFailedError: `ffmpeg_failed` (with FFmpeg's message) or `ffmpeg_missing`.
            Cancelled: when the job was cancelled.
        """
        # FFmpeg runs inside its own folder, so the files are named with their full paths.
        request = replace(
            request,
            input_path=request.input_path.resolve(),
            output_path=request.output_path.resolve(),
        )
        work = self._scratch_dir / f"{request.output_path.name}.work"
        work.mkdir(parents=True, exist_ok=True)
        try:
            if request.style.is_none:
                command, length = self._plain(request, work), request.length
            else:
                command, length = self._styled(request, work)
            self._run(request, command, length, work, on_progress, cancel)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _plain(request: RenderRequest, work: Path) -> list[str]:
        """The command of a clip without a style."""
        video_filter = build_video_filter(request)
        if len(video_filter) <= FILTER_FILE_THRESHOLD:
            return build_render_command(request, video_filter, filter_is_file=False)
        (work / _GRAPH_FILE).write_text(video_filter, encoding="utf-8")
        return build_render_command(request, _GRAPH_FILE, filter_is_file=True)

    def _styled(self, request: RenderRequest, work: Path) -> tuple[list[str], float]:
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
