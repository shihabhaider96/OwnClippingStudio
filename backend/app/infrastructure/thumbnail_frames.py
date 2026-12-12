"""Looks through a clip for thumbnail frames: FFmpeg frames it, MediaPipe reads the faces.

The frames are framed like the clip itself (but without captions or template texts), so a face
found here is at the same place in the full size picture.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from app.application.job_ports import CancelToken, StepFailedError
from app.application.thumbnail_ports import FrameSource
from app.domain.clip_settings import OutputMode
from app.domain.crop_path import CropPath
from app.domain.thumbnail import HEIGHT, WIDTH, FrameStats, Region, faces_to_avoid
from app.infrastructure.face_finder import ensure_model
from app.infrastructure.ffmpeg_commands import build_video_filter
from app.infrastructure.process import creation_flags, media_threads

LANDMARKER_NAME = "face_landmarker.task"
LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
_SAMPLE_SIZE = (540, 960)
_SAMPLES_PER_SECOND = 2
_MIN_CONFIDENCE = 0.6
# The face is cut out with this much room around it before its expression is read.
_CROP_MARGIN = 0.4
_TIMEOUT_SECONDS = 120


def framing(source: FrameSource, size: tuple[int, int] | None, time: float | None = None) -> str:
    """The filter that turns a source frame into the thumbnail picture (before any text).

    "Original" keeps the source shape in the clip, but a thumbnail is always 9:16: a wide picture
    goes over a blurred copy of itself, a tall one fills the frame. `time` fixes the camera of
    "Follow the person" at one moment.
    """
    width, height = size or (WIDTH, HEIGHT)
    request = source.request
    if request.mode is OutputMode.ORIGINAL:
        if request.source_width * HEIGHT <= request.source_height * WIDTH:
            return (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
            )
        request = replace(request, mode=OutputMode.FIT_BLUR)
    if time is not None and request.crop_path is not None:
        center = request.crop_path.center_at(time * 1000)
        request = replace(request, crop_path=CropPath.fixed(center))
    return build_video_filter(replace(request, output_size=(width, height)))


def content_rows(source: FrameSource, height: int) -> tuple[int, int]:
    """The rows of a sampled frame that hold the real picture (not the blurred bars)."""
    request = source.request
    wide = request.source_width * HEIGHT > request.source_height * WIDTH
    if wide and request.mode in (OutputMode.ORIGINAL, OutputMode.FIT_BLUR):
        width = height * WIDTH / HEIGHT
        band = round(width * request.source_height / request.source_width)
        top = (height - band) // 2
        return top, top + band
    return 0, height


def square_tiles(top: int, bottom: int, width: int) -> list[tuple[int, int]]:
    """Row ranges of squares that cover `top..bottom` with at least half a square of overlap."""
    height = bottom - top
    if height <= width:
        return [(top, bottom)]
    steps = -(-(height - width) // (width // 2))
    return [
        (top + start, top + start + width)
        for start in (round(i * (height - width) / steps) for i in range(steps + 1))
    ]


def without_repeats(faces: list[Region]) -> list[Region]:
    """One box per face: the same face seen in two tiles keeps its biggest box."""
    kept: list[Region] = []
    for face in sorted(faces, key=lambda f: -f.width * f.height):
        center_x, center_y = face.x + face.width / 2, face.y + face.height / 2
        if not any(
            other.x <= center_x <= other.x + other.width
            and other.y <= center_y <= other.y + other.height
            for other in kept
        ):
            kept.append(face)
    return kept


def sharpness_of(gray: Any) -> float:
    """Variance of the Laplacian: high for crisp edges, low for blur."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    values = gray.astype("float32")
    laplacian = (
        4 * values[1:-1, 1:-1]
        - values[:-2, 1:-1]
        - values[2:, 1:-1]
        - values[1:-1, :-2]
        - values[1:-1, 2:]
    )
    return float(laplacian.var())


def expression_of(shapes: dict[str, float]) -> tuple[float, float]:
    """`(expression, eyes_closed)` from MediaPipe's face blendshapes."""

    def pair(name: str) -> float:
        """The mean of a left and right value."""
        return (shapes.get(f"{name}Left", 0.0) + shapes.get(f"{name}Right", 0.0)) / 2

    expression = max(
        pair("mouthSmile"),
        1.2 * shapes.get("jawOpen", 0.0),
        shapes.get("browInnerUp", 0.0),
        pair("eyeWide"),
    )
    return min(expression, 1.0), pair("eyeBlink")


def _cut(gray: Any, face: Region) -> Any:
    """The pixels of a face."""
    height, width = gray.shape
    left, top = round(face.x * width), round(face.y * height)
    return gray[
        max(top, 0) : top + round(face.height * height),
        max(left, 0) : left + round(face.width * width),
    ]


class FfmpegFrameAnalyzer:
    """Samples two frames a second and measures sharpness, light, face and expression."""

    def __init__(
        self, models_dir: Callable[[], Path], face_model: Callable[[Path], Path | None]
    ) -> None:
        """Remember where the models are; `face_model` fetches the detector of "Follow"."""
        self._models_dir = models_dir
        self._face_model = face_model
        self._detector: Any = None
        self._landmarker: Any = None

    def sample(self, source: FrameSource, cancel: CancelToken) -> list[FrameStats]:
        """Measure the clip; without the face models the frames simply have no face.

        Raises:
            StepFailedError: when FFmpeg gives no picture at all.
        """
        import numpy as np

        self._load()
        width, height = _SAMPLE_SIZE
        frame_bytes = width * height * 3
        request = source.request
        video = f"fps={_SAMPLES_PER_SECOND},{framing(source, _SAMPLE_SIZE)}"
        command = [
            *["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"],
            *["-threads", str(media_threads()), "-ss", f"{request.start_offset:.3f}"],
            *["-t", f"{request.length:.3f}", "-i", str(request.input_path)],
            *["-vf", video, "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"],
        ]
        stats: list[FrameStats] = []
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=errors,
                stdin=subprocess.DEVNULL,
                creationflags=creation_flags(),
            )
            forget = cancel.on_cancel(process.kill)
            try:
                assert process.stdout is not None
                while len(data := process.stdout.read(frame_bytes)) == frame_bytes:
                    picture = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                    time = len(stats) / _SAMPLES_PER_SECOND
                    stats.append(self._measure(source, picture, time))
            finally:
                forget()
                process.kill()
                process.wait()
            cancel.raise_if_cancelled()
            if not stats:
                errors.seek(0)
                raise StepFailedError("no_video", errors.read().decode("utf-8", "replace"))
        return stats

    def extract(self, source: FrameSource, time: float, target: Path) -> None:
        """Write the full size picture at `time` seconds of the clip as a JPEG.

        Raises:
            StepFailedError: when FFmpeg fails.
        """
        request = source.request
        command = [
            *["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"],
            *["-threads", str(media_threads()), "-ss", f"{request.start_offset + time:.3f}"],
            *["-i", str(request.input_path), "-frames:v", "1"],
            *["-vf", framing(source, None, time), "-q:v", "2", str(target)],
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
            check=False,
            creationflags=creation_flags(),
        )
        if result.returncode != 0 or not target.is_file():
            raise StepFailedError("no_video", result.stderr.decode("utf-8", "replace"))

    def _load(self) -> None:
        """Create the face detector and landmarker once; a missing model is skipped."""
        folder = self._models_dir()
        if self._detector is None:
            model = self._face_model(folder)
            if model is not None:
                from mediapipe.tasks.python import BaseOptions, vision

                self._detector = vision.FaceDetector.create_from_options(
                    vision.FaceDetectorOptions(
                        base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
                        min_detection_confidence=_MIN_CONFIDENCE,
                    )
                )
        if self._landmarker is None:
            model = ensure_model(folder, LANDMARKER_NAME, LANDMARKER_URL)
            if model is not None:
                from mediapipe.tasks.python import BaseOptions, vision

                self._landmarker = vision.FaceLandmarker.create_from_options(
                    vision.FaceLandmarkerOptions(
                        base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
                        output_face_blendshapes=True,
                    )
                )

    def _measure(self, source: FrameSource, picture: Any, time: float) -> FrameStats:
        """The numbers of one frame. Faces are only looked for in the real picture."""
        top, bottom = content_rows(source, picture.shape[0])
        gray = picture.mean(axis=2)
        content = gray[top:bottom]
        faces = [
            (face, sharpness_of(_cut(gray, face))) for face in self._faces(picture, top, bottom)
        ]
        around = faces_to_avoid(faces)
        if around is None:
            return FrameStats(time, sharpness_of(content), float(content.mean()))
        main, sharpness = max(faces, key=lambda item: item[0].width if item[1] > 0 else 0.0)
        expression, closed = self._expression(picture, main)
        return FrameStats(time, sharpness, float(content.mean()), around, expression, closed)

    def _faces(self, picture: Any, top: int, bottom: int) -> list[Region]:
        """Every face between the rows `top` and `bottom`, as fractions of the whole picture.

        The detector shrinks its input to a small square, so a small face in a tall picture gets
        lost. It therefore looks at overlapping square tiles of the picture.
        """
        if self._detector is None:
            return []
        import mediapipe as mp
        import numpy as np

        height, width = picture.shape[:2]
        found: list[Region] = []
        for tile_top, tile_bottom in square_tiles(top, bottom, width):
            tile = np.ascontiguousarray(picture[tile_top:tile_bottom])
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=tile)
            for detection in self._detector.detect(image).detections:
                box = detection.bounding_box
                found.append(
                    Region(
                        box.origin_x / width,
                        (tile_top + box.origin_y) / height,
                        box.width / width,
                        box.height / height,
                    )
                )
        return without_repeats(found)

    def _expression(self, picture: Any, face: Region) -> tuple[float, float]:
        """Read the face's expression from a crop around it; blank when it cannot be read."""
        if self._landmarker is None:
            return 0.0, 0.0
        import mediapipe as mp
        import numpy as np

        height, width = picture.shape[:2]
        margin_x, margin_y = face.width * _CROP_MARGIN, face.height * _CROP_MARGIN
        crop = picture[
            max(round((face.y - margin_y) * height), 0) : round(
                (face.y + face.height + margin_y) * height
            ),
            max(round((face.x - margin_x) * width), 0) : round(
                (face.x + face.width + margin_x) * width
            ),
        ]
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(crop))
        found = self._landmarker.detect(image).face_blendshapes
        if not found:
            return 0.0, 0.0
        return expression_of({item.category_name: item.score for item in found[0]})
