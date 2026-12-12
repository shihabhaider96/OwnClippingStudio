"""Draws thumbnails with the real FFmpeg and libass: Latin, Urdu and Hindi, under the size limit."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app.application.job_ports import CancelToken, RenderRequest
from app.application.thumbnail_ports import FrameSource
from app.domain.clip_settings import OutputMode
from app.domain.thumbnail import (
    MAX_BYTES,
    Region,
    ThumbnailTemplate,
    layout_text,
    zoom_window,
)
from app.infrastructure.ass_subtitles import LibassMetrics
from app.infrastructure.font_metrics import BundledFontMetrics
from app.infrastructure.thumbnail_frames import (
    FfmpegFrameAnalyzer,
    expression_of,
    square_tiles,
    without_repeats,
)
from app.infrastructure.thumbnail_render import FfmpegThumbnailRenderer
from tests.test_ffmpeg_style_real import make_video

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


def pixels(path: Path) -> bytes:
    """The picture as RGB bytes."""
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
        capture_output=True,
        check=True,
    ).stdout


def black_frame(folder: Path) -> Path:
    """A black 1080x1920 frame."""
    frame = folder / "frame.jpg"
    command = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1080x1920"]
    subprocess.run([*command, "-frames:v", "1", str(frame)], check=True)
    return frame


@pytest.mark.parametrize("text", ["THE HARDEST DAY", "استخارہ کا مطلب", "सबसे बड़ी बात"])
@pytest.mark.parametrize("template", list(ThumbnailTemplate))
def test_words_are_drawn_with_one_colored_word(
    tmp_path: Path, text: str, template: ThumbnailTemplate
) -> None:
    metrics = LibassMetrics(BundledFontMetrics())
    layout = layout_text(text, template, None, metrics)
    target = tmp_path / "Clip_thumbnail.jpg"
    window = zoom_window(None) if template is ThumbnailTemplate.FACE_ZOOM else None
    FfmpegThumbnailRenderer().render(black_frame(tmp_path), window, layout, text.split(), 1, target)
    data = pixels(target)
    assert len(data) == 1080 * 1920 * 3
    assert target.stat().st_size < MAX_BYTES
    colors = [data[i : i + 3] for i in range(0, len(data), 3)]
    rows = [i // 1080 for i, c in enumerate(colors) if c[0] > 200 and c[1] > 200]
    yellow = sum(1 for c in colors if c[0] > 200 and c[1] > 170 and c[2] < 110)
    white = sum(1 for c in colors if min(c) > 220)
    assert yellow > 500 and white > 500
    # Everything drawn stays between the top 10 % and the bottom 20 %.
    assert min(rows) >= 180 and max(rows) <= 1550


def test_the_frames_of_a_wide_video_are_framed_and_measured(tmp_path: Path) -> None:
    video = make_video(tmp_path / "in.mp4", sound=False)
    request = RenderRequest(
        input_path=video,
        output_path=video,
        start_offset=0.0,
        length=2.0,
        mode=OutputMode.ORIGINAL,
        source_width=320,
        source_height=180,
        crop_path=None,
        position_offset=0.0,
    )
    # No face models: the frames are still measured, only without faces.
    analyzer = FfmpegFrameAnalyzer(lambda: tmp_path, lambda _: None)
    analyzer._landmarker = object()
    source = FrameSource(request)
    stats = analyzer.sample(source, CancelToken())
    assert len(stats) >= 3 and all(item.face is None and item.brightness > 100 for item in stats)
    target = tmp_path / "frame.jpg"
    analyzer.extract(source, 1.0, target)
    assert len(pixels(target)) == 1080 * 1920 * 3


def test_a_smile_or_open_mouth_counts_as_expression() -> None:
    assert expression_of({"jawOpen": 0.5})[0] == pytest.approx(0.6)
    assert expression_of({"mouthSmileLeft": 0.8, "mouthSmileRight": 0.6})[0] == pytest.approx(0.7)
    assert expression_of({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0}) == (0.0, 1.0)


def test_tiles_cover_a_tall_picture_and_a_face_is_counted_once() -> None:
    tiles = square_tiles(0, 960, 540)
    assert tiles[0] == (0, 540) and tiles[-1] == (420, 960)
    assert square_tiles(300, 640, 540) == [(300, 640)]
    face, again = Region(0.1, 0.5, 0.2, 0.1), Region(0.11, 0.51, 0.18, 0.09)
    other = Region(0.6, 0.5, 0.2, 0.1)
    assert without_repeats([again, face, other]) == [face, other]
