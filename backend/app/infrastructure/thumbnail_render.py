"""Draws the words on a frame: libass shapes the text (Urdu, Hindi too), FFmpeg writes the JPEG."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from app.application.job_ports import StepFailedError
from app.domain.thumbnail import HEIGHT, MAX_BYTES, WIDTH, Region, TextLayout, highlighted_rows
from app.infrastructure.ass_subtitles import ass_color, ass_style, escape_text, line_ratio
from app.infrastructure.font_metrics import font_path
from app.infrastructure.process import creation_flags, media_threads

_WHITE = (0xFF, 0xFF, 0xFF)
_YELLOW = (0xFF, 0xD9, 0x3D)
_BLACK = (0x00, 0x00, 0x00)
# Outline and shadow of the big text, and the outline inside a box, as shares of the text size.
_OUTLINE_SHARE = 0.09
_SHADOW_SHARE = 0.06
_BOXED_OUTLINE_SHARE = 0.03
_BOX_ALPHA = 0x30
_RIGHT_TO_LEFT_MARK = "‏"
_LEFT_TO_RIGHT_MARK = "‎"
# JPEG quality steps (lower is better); the first that fits under the size limit is used.
_QUALITIES = (2, 4, 7, 12)
_TIMEOUT_SECONDS = 60
_WHEN = "Dialogue: {layer},0:00:00.00,0:00:05.00,{style},,0,0,0,,{text}"


def build_ass(layout: TextLayout, words: list[str], highlight: int | None) -> str:
    """The subtitle document of one thumbnail."""
    block = layout.block
    mark = _RIGHT_TO_LEFT_MARK if block.right_to_left else _LEFT_TO_RIGHT_MARK
    size = block.size * line_ratio(block.font)
    if layout.box is None:
        outline, shadow = block.size * _OUTLINE_SHARE, block.size * _SHADOW_SHARE
    else:
        outline, shadow = block.size * _BOXED_OUTLINE_SHARE, 0.0
    events = []
    if layout.box is not None:
        left, top, width, height = layout.box
        shape = f"m 0 0 l {width} 0 {width} {height} 0 {height}"
        tags = (
            f"{{\\an7\\pos({left},{top})\\bord0\\shad0\\1c{ass_color(_BLACK)}"
            f"\\1a&H{_BOX_ALPHA:02X}&\\p1}}"
        )
        events.append(_WHEN.format(layer=0, style=block.font.value, text=tags + shape + "{\\p0}"))
    # One event per row, so every row sits exactly where the layout measured it.
    for index, row in enumerate(highlighted_rows(block.lines, words, highlight)):
        text = " ".join(
            f"{{\\1c{ass_color(_YELLOW)}}}{escape_text(piece)}{{\\1c{ass_color(_WHITE)}}}"
            if colored
            else escape_text(piece)
            for piece, colored in row
        )
        tags = (
            f"{{\\an8\\pos({WIDTH / 2:.0f},{layout.top + index * block.line_height})"
            f"\\fs{size:.2f}\\bord{outline:.1f}\\shad{shadow:.1f}}}"
        )
        events.append(_WHEN.format(layer=1, style=block.font.value, text=tags + mark + text))
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {WIDTH}",
        f"PlayResY: {HEIGHT}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        ass_style(block.font),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events,
        "",
    ]
    return "\n".join(lines)


def zoom_filter(window: Region | None) -> str:
    """Enlarge a part of the frame to the whole picture (nothing for `None`)."""
    if window is None:
        return ""
    return (
        f"crop={round(window.width * WIDTH)}:{round(window.height * HEIGHT)}:"
        f"{round(window.x * WIDTH)}:{round(window.y * HEIGHT)},"
        f"scale={WIDTH}:{HEIGHT}:flags=lanczos,"
    )


class FfmpegThumbnailRenderer:
    """Renders one JPEG; runs in its own scratch folder so the filter needs no path escaping."""

    def render(
        self,
        frame: Path,
        window: Region | None,
        layout: TextLayout,
        words: list[str],
        highlight: int | None,
        target: Path,
    ) -> None:
        """Write the thumbnail to `target` (under `MAX_BYTES`).

        Raises:
            StepFailedError: `render_failed`.
        """
        try:
            with tempfile.TemporaryDirectory(prefix="ownclipping-thumb-") as name:
                scratch = Path(name)
                shutil.copyfile(frame, scratch / "frame.jpg")
                fonts = scratch / "fonts"
                fonts.mkdir()
                font = layout.block.font
                shutil.copyfile(font_path(font), fonts / f"{font.value}.ttf")
                (scratch / "text.ass").write_text(
                    build_ass(layout, words, highlight), encoding="utf-8"
                )
                video = f"{zoom_filter(window)}ass=text.ass:fontsdir=fonts:shaping=complex"
                for quality in _QUALITIES:
                    self._run(scratch, video, quality)
                    if (scratch / "out.jpg").stat().st_size < MAX_BYTES:
                        break
                partial = target.with_name(target.name + ".part")
                shutil.copyfile(scratch / "out.jpg", partial)
                partial.replace(target)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise StepFailedError("render_failed", str(error)) from error

    @staticmethod
    def _run(scratch: Path, video: str, quality: int) -> None:
        """One FFmpeg run."""
        result = subprocess.run(
            [
                *["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"],
                *["-threads", str(media_threads()), "-i", "frame.jpg", "-vf", video],
                *["-frames:v", "1", "-q:v", str(quality), "-pix_fmt", "yuvj420p", "out.jpg"],
            ],
            cwd=scratch,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            creationflags=creation_flags(),
        )
        if result.returncode != 0:
            raise StepFailedError("render_failed", result.stderr.decode("utf-8", "replace"))
