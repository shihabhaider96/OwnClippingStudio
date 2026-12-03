"""Run external programs (yt-dlp, FFmpeg) so they can be cancelled and never slow the PC down."""

from __future__ import annotations

import subprocess
import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path

from app.application.job_ports import Cancelled, CancelToken

# Windows: run below normal priority and without a console window, so the PC stays usable.
_BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
_CREATE_NO_WINDOW = 0x08000000
_TAIL_LINES = 30


def creation_flags() -> int:
    """Process creation flags: below-normal priority and no window on Windows, none elsewhere."""
    if sys.platform == "win32":
        return _BELOW_NORMAL_PRIORITY_CLASS | _CREATE_NO_WINDOW
    return 0


def run_streaming(
    command: list[str],
    on_line: Callable[[str], None],
    cancel: CancelToken,
    cwd: Path | None = None,
) -> tuple[int, str]:
    """Run `command`, hand every output line to `on_line`, and return `(exit code, last lines)`.

    Cancelling kills the process at once instead of waiting for its next line.

    Raises:
        Cancelled: when the job was cancelled while the process ran.
        FileNotFoundError: when the program does not exist.
    """
    cancel.raise_if_cancelled()
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creation_flags(),
    )
    forget = cancel.on_cancel(process.kill)
    tail: deque[str] = deque(maxlen=_TAIL_LINES)
    try:
        assert process.stdout is not None
        for raw in process.stdout:
            line = raw.rstrip()
            tail.append(line)
            on_line(line)
        code = process.wait()
    finally:
        forget()
        if process.poll() is None:
            process.kill()
            process.wait()
    if cancel.cancelled:
        raise Cancelled
    return code, "\n".join(tail)
