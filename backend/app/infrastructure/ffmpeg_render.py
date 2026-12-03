"""Cuts and frames one clip by running FFmpeg."""

from __future__ import annotations

import logging
from pathlib import Path

from app.application.job_ports import CancelToken, ProgressCallback, RenderRequest, StepFailedError
from app.infrastructure.ffmpeg_commands import (
    FILTER_FILE_THRESHOLD,
    build_render_command,
    build_video_filter,
    parse_progress_seconds,
)
from app.infrastructure.process import run_streaming

logger = logging.getLogger(__name__)


class FfmpegClipRenderer:
    """Renders a clip with libx264 (CRF 20, veryfast) and AAC audio, below normal priority."""

    def __init__(self, scratch_dir: Path) -> None:
        """Remember where a long filter file may be written (the temp folder)."""
        self._scratch_dir = scratch_dir

    def render(
        self, request: RenderRequest, on_progress: ProgressCallback, cancel: CancelToken
    ) -> None:
        """Write the clip to `request.output_path`, reporting progress from FFmpeg's output.

        Raises:
            StepFailedError: `ffmpeg_failed` (with FFmpeg's message) or `ffmpeg_missing`.
            Cancelled: when the job was cancelled.
        """
        video_filter = build_video_filter(request)
        filter_file: Path | None = None
        if len(video_filter) > FILTER_FILE_THRESHOLD:
            self._scratch_dir.mkdir(parents=True, exist_ok=True)
            filter_file = self._scratch_dir / f"{request.output_path.name}.filter"
            filter_file.write_text(video_filter, encoding="utf-8")
        command = build_render_command(
            request,
            str(filter_file) if filter_file else video_filter,
            filter_is_file=filter_file is not None,
        )

        def on_line(line: str) -> None:
            seconds = parse_progress_seconds(line)
            if seconds is not None and request.length > 0:
                on_progress(min(1.0, seconds / request.length))

        try:
            code, tail = run_streaming(command, on_line, cancel)
        except FileNotFoundError as error:
            raise StepFailedError("ffmpeg_missing", "ffmpeg was not found on PATH.") from error
        finally:
            if filter_file is not None:
                filter_file.unlink(missing_ok=True)
        if code != 0 or not request.output_path.is_file():
            logger.warning("ffmpeg failed (%s): %s", code, tail)
            raise StepFailedError("ffmpeg_failed", tail)
