"""One heavy job at a time: clip jobs and style previews share this slot."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from app.application.job_ports import CancelToken

_POLL_SECONDS = 0.1


class HeavySlot:
    """The right to run FFmpeg or yt-dlp work; waiting for it can be cancelled."""

    def __init__(self) -> None:
        """Start free."""
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        """True while somebody holds the slot."""
        return self._lock.locked()

    @contextmanager
    def hold(self, cancel: CancelToken) -> Iterator[bool]:
        """Wait for the slot and keep it for the block.

        Yields False (without the slot) when `cancel` was set while waiting.
        """
        held = False
        while not held and not cancel.cancelled:
            held = self._lock.acquire(timeout=_POLL_SECONDS)
        try:
            yield held
        finally:
            if held:
                self._lock.release()
