"""Looks at the NVIDIA card with `nvidia-smi` and tries the two things the app does with it."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from app.domain.graphics import (
    GpuInfo,
    GpuPart,
    GpuReason,
    classify_encoder_error,
    pick_compute_type,
)
from app.infrastructure.ffmpeg_commands import NVENC_ARGUMENTS
from app.infrastructure.process import creation_flags

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_MIB = 1024 * 1024
_TIMEOUT_SECONDS = 60
_QUERY = (
    "nvidia-smi",
    "--query-gpu=name,driver_version,memory.total,memory.free",
    "--format=csv,noheader,nounits",
)

Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a short check below normal priority."""
    return subprocess.run(
        command,
        cwd=_BACKEND_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
        creationflags=creation_flags(),
    )


def parse_gpu(output: str) -> GpuInfo | None:
    """The first card of an `nvidia-smi` answer, or `None` when it cannot be understood."""
    first = output.strip().splitlines()[0] if output.strip() else ""
    parts = [part.strip() for part in first.split(",")]
    if len(parts) != 4 or not parts[2].isdigit() or not parts[3].isdigit():
        return None
    return GpuInfo(parts[0], parts[1], int(parts[2]) * _MIB, int(parts[3]) * _MIB)


def build_encoder_test() -> list[str]:
    """Encode a few small frames with the very settings used for clips."""
    return [
        "ffmpeg",
        *["-hide_banner", "-loglevel", "error", "-nostdin"],
        *["-f", "lavfi", "-i", "color=black:size=320x576:rate=30:duration=0.2"],
        *NVENC_ARGUMENTS,
        *["-pix_fmt", "yuv420p", "-f", "null", "-"],
    ]


class NvidiaProbe:
    """The real graphics card checks."""

    def __init__(self, run: Runner = _run) -> None:
        """Tests pass a stand-in for running programs."""
        self._run = run

    def read_gpu(self) -> GpuInfo | None:
        """The card and its free memory right now, or `None` without a usable driver."""
        try:
            result = self._run(list(_QUERY))
        except (OSError, subprocess.TimeoutExpired):
            return None
        return parse_gpu(result.stdout) if result.returncode == 0 else None

    def check_export(self) -> GpuPart:
        """Can FFmpeg encode a clip on the card?"""
        try:
            result = self._run(build_encoder_test())
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("The encoder test did not run", exc_info=True)
            return GpuPart(GpuReason.FAILED)
        if result.returncode == 0:
            return GpuPart()
        logger.info("NVENC cannot be used: %s", result.stderr.strip())
        return GpuPart(classify_encoder_error(result.stderr))

    def check_captions(self) -> GpuPart:
        """Can speech to text run on the card, and with which number format?"""
        command = [sys.executable, "-m", "app.infrastructure.cuda_check"]
        try:
            result = self._run(command)
            if result.returncode != 0:
                logger.warning("The CUDA check failed: %s", result.stderr.strip())
                return GpuPart(GpuReason.LIBRARIES_MISSING)
            answer = json.loads(result.stdout.strip().splitlines()[-1])
        except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
            logger.warning("The CUDA check did not answer", exc_info=True)
            return GpuPart(GpuReason.FAILED)
        if answer["missing"]:
            return GpuPart(GpuReason.LIBRARIES_MISSING)
        kind = pick_compute_type(set(answer["compute_types"]))
        return GpuPart(compute_type=kind) if kind else GpuPart(GpuReason.NO_GPU)
