"""Finds the speaker in a clip: FFmpeg samples frames, MediaPipe detects faces (on the CPU)."""

from __future__ import annotations

import logging
import math
import tempfile
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.application.job_ports import CancelToken, ProgressCallback
from app.domain.crop_path import CropPathParams, FaceBox, SubjectSample, pick_subject
from app.infrastructure.ffmpeg_commands import build_sampling_command
from app.infrastructure.process import creation_flags

logger = logging.getLogger(__name__)

MODEL_NAME = "blaze_face_short_range.tflite"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_detector/"
    "blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)
# Frames are looked at in this width: big enough for a small face, small enough to be quick.
_SAMPLE_WIDTH = 640
_MIN_CONFIDENCE = 0.5
_DOWNLOAD_TIMEOUT_SECONDS = 30


def sample_size(source: tuple[int, int]) -> tuple[int, int]:
    """Size of the sampled frames: at most 640 wide, same shape as the video, even numbers."""
    width = min(_SAMPLE_WIDTH, source[0]) // 2 * 2
    height = max(2, round(width * source[1] / max(1, source[0])) // 2 * 2)
    return width, height


def faces_from_boxes(
    boxes: list[tuple[int, int, int, int]], frame_size: tuple[int, int]
) -> list[FaceBox]:
    """Turn pixel boxes `(left, top, width, height)` into fractions of the frame."""
    frame_w, frame_h = frame_size
    return [
        FaceBox(
            center_x=(left + width / 2) / frame_w,
            center_y=(top + height / 2) / frame_h,
            size=width / frame_w,
        )
        for left, top, width, height in boxes
    ]


def ensure_model(models_dir: Path, name: str = MODEL_NAME, url: str = MODEL_URL) -> Path | None:
    """A face model file (by default the detector, 230 KB); downloaded once. `None` when offline."""
    target = models_dir / name
    if target.is_file():
        return target
    models_dir.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    try:
        with urllib.request.urlopen(url, timeout=_DOWNLOAD_TIMEOUT_SECONDS) as response:
            partial.write_bytes(response.read())
        partial.replace(target)
    except OSError:
        logger.warning("Could not download the face model %s.", name, exc_info=True)
        partial.unlink(missing_ok=True)
        return None
    return target


class MediaPipeSubjectFinder:
    """Samples a clip every ~400 ms and reports the speaker's horizontal position."""

    def __init__(self, models_dir: Callable[[], Path]) -> None:
        """Remember where the model is kept (it can move); the detector is made on first use."""
        self._models_dir = models_dir
        self._detector: Any = None

    def find(
        self,
        media: Path,
        start_offset: float,
        length: float,
        size: tuple[int, int],
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> list[SubjectSample]:
        """Return one sample per ~400 ms; without a face model every sample has no face."""
        interval_ms = CropPathParams().sample_interval_ms
        expected = max(1, math.ceil(length * 1000 / interval_ms))
        detector = self._get_detector()
        if detector is None:
            return [SubjectSample(i * interval_ms, None) for i in range(expected)]
        return self._sample(
            detector, media, start_offset, length, size, expected, on_progress, cancel
        )

    def _get_detector(self) -> Any:
        """Create the MediaPipe face detector once (importing MediaPipe is slow)."""
        if self._detector is None:
            model = ensure_model(self._models_dir())
            if model is None:
                return None
            from mediapipe.tasks.python import BaseOptions, vision

            options = vision.FaceDetectorOptions(
                # Read into memory, so the file is not held open when the work folder moves.
                base_options=BaseOptions(model_asset_buffer=model.read_bytes()),
                min_detection_confidence=_MIN_CONFIDENCE,
            )
            self._detector = vision.FaceDetector.create_from_options(options)
        return self._detector

    def _sample(
        self,
        detector: Any,
        media: Path,
        start_offset: float,
        length: float,
        size: tuple[int, int],
        expected: int,
        on_progress: ProgressCallback,
        cancel: CancelToken,
    ) -> list[SubjectSample]:
        """Read raw frames from FFmpeg and run the detector on each."""
        import subprocess

        import mediapipe as mp
        import numpy as np

        frame_w, frame_h = sample_size(size)
        frame_bytes = frame_w * frame_h * 3
        fps = 1000 / CropPathParams().sample_interval_ms
        command = build_sampling_command(media, start_offset, length, (frame_w, frame_h), fps)
        samples: list[SubjectSample] = []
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
                while len(samples) < expected:
                    data = process.stdout.read(frame_bytes)
                    if len(data) < frame_bytes:
                        break
                    picture = np.frombuffer(data, dtype=np.uint8).reshape(frame_h, frame_w, 3)
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=picture)
                    found = detector.detect(image).detections
                    boxes = [
                        (
                            d.bounding_box.origin_x,
                            d.bounding_box.origin_y,
                            d.bounding_box.width,
                            d.bounding_box.height,
                        )
                        for d in found
                    ]
                    index = len(samples)
                    samples.append(
                        SubjectSample(
                            index * CropPathParams().sample_interval_ms,
                            pick_subject(faces_from_boxes(boxes, (frame_w, frame_h))),
                        )
                    )
                    on_progress(len(samples) / expected)
            finally:
                forget()
                process.kill()
                process.wait()
            cancel.raise_if_cancelled()
            if not samples:
                errors.seek(0)
                logger.warning("No frames to look at: %s", errors.read().decode("utf-8", "replace"))
        return samples
