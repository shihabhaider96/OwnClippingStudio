"""The graphics card: what it can do on this PC, and whether the person wants it used.

The check runs once in the background at the start of the app, because trying the encoder and
loading the CUDA libraries takes a few seconds. Whoever needs the answer waits for it. Work on the
card only ever happens inside the heavy slot (clip jobs, previews and captions share it), so two
things never compete for its memory.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from app.application.storage_ports import GraphicsProbe, StorageSettings
from app.domain.graphics import LANGUAGE_MODEL_FREE_BYTES, GpuInfo, GpuPart, GpuReason

logger = logging.getLogger(__name__)

_CHECK_TIMEOUT_SECONDS = 90


@dataclass(frozen=True, slots=True)
class GraphicsStatus:
    """What the Settings panel shows."""

    enabled: bool
    gpu: GpuInfo | None
    export: GpuPart
    captions: GpuPart


class GraphicsService:
    """Knows what runs on the graphics card."""

    def __init__(self, probe: GraphicsProbe, settings: StorageSettings) -> None:
        """Wire the probe and the saved switch."""
        self._probe = probe
        self._settings = settings
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._export = GpuPart(GpuReason.CHECKING)
        self._captions = GpuPart(GpuReason.CHECKING)

    def start(self) -> None:
        """Begin checking in the background (once)."""
        with self._lock:
            if self._thread is not None:
                return
            self._thread = threading.Thread(target=self._check, name="graphics", daemon=True)
            self._thread.start()

    def wait(self, timeout: float = _CHECK_TIMEOUT_SECONDS) -> None:
        """Start the check if needed and wait for its answer."""
        self.start()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def status(self) -> GraphicsStatus:
        """The switch, the card with its free memory, and what can use it."""
        with self._lock:
            export, captions = self._export, self._captions
        return GraphicsStatus(self._settings.use_gpu(), self._probe.read_gpu(), export, captions)

    def set_enabled(self, value: bool) -> None:
        """Change the "Use graphics card" switch."""
        self._settings.set_use_gpu(value)

    def export_on_gpu(self) -> bool:
        """True when the next clip should be encoded on the card."""
        if not self._settings.use_gpu():
            return False
        self.wait()
        with self._lock:
            return self._export.available

    def language_model_on_gpu(self) -> bool:
        """True when the card is wanted and has room for the language model right now."""
        if not self._settings.use_gpu():
            return False
        card = self._probe.read_gpu()
        return card is not None and card.free_bytes >= LANGUAGE_MODEL_FREE_BYTES

    def speech_compute_type(self) -> str | None:
        """The number format for speech to text on the card, or `None` for the processor."""
        if not self._settings.use_gpu():
            return None
        self.wait()
        with self._lock:
            return self._captions.compute_type if self._captions.available else None

    def _check(self) -> None:
        """Look at the card and try both uses; never fails."""
        try:
            if self._probe.read_gpu() is None:
                export = captions = GpuPart(GpuReason.NO_GPU)
            else:
                export = self._probe.check_export()
                captions = self._probe.check_captions()
        except Exception:
            logger.exception("The graphics card check failed")
            export = captions = GpuPart(GpuReason.FAILED)
        logger.info("Graphics card: export %s, captions %s", export, captions)
        with self._lock:
            self._export, self._captions = export, captions
