"""What the app knows about the graphics card (pure)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class GpuReason(StrEnum):
    """Why a part runs on the processor. The frontend maps each to a friendly line."""

    CHECKING = "checking"
    NO_GPU = "no_gpu"
    DRIVER_TOO_OLD = "driver_too_old"
    ENCODER_MISSING = "encoder_missing"
    LIBRARIES_MISSING = "libraries_missing"
    FAILED = "check_failed"


@dataclass(frozen=True, slots=True)
class GpuInfo:
    """The graphics card as the driver reports it right now."""

    name: str
    driver: str
    total_bytes: int
    free_bytes: int


@dataclass(frozen=True, slots=True)
class GpuPart:
    """Whether one part of the app can use the card; `reason` says why not."""

    reason: GpuReason | None = None
    # Captions only: the CTranslate2 number format to load the model with.
    compute_type: str | None = None

    @property
    def available(self) -> bool:
        """True when the card can be used."""
        return self.reason is None


# Free card memory the local language model needs to run on the card (it uses about 2.9 GB).
LANGUAGE_MODEL_FREE_BYTES = 3_000 * 1024 * 1024


# Best first. float16 is left out on purpose: it is slow on older cards such as Pascal.
_COMPUTE_TYPES = ("int8_float32", "int8")


def pick_compute_type(supported: set[str]) -> str | None:
    """The number format for speech to text on this card, or `None` when none fits."""
    return next((kind for kind in _COMPUTE_TYPES if kind in supported), None)


def classify_encoder_error(output: str) -> GpuReason:
    """Turn what FFmpeg printed when NVENC would not open into a reason."""
    text = output.lower()
    if "driver does not support the required nvenc api version" in text or (
        "minimum required nvidia driver" in text
    ):
        return GpuReason.DRIVER_TOO_OLD
    if "unknown encoder" in text or "encoder not found" in text:
        return GpuReason.ENCODER_MISSING
    if "cannot load nvencodeapi" in text or "no nvenc capable devices" in text:
        return GpuReason.NO_GPU
    return GpuReason.FAILED
