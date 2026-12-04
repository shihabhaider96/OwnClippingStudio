"""Run external programs (yt-dlp, FFmpeg) so they can be cancelled and never slow the PC down."""

from __future__ import annotations

import logging
import os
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
_CLOSE_SECONDS = 10

logger = logging.getLogger(__name__)


def media_threads() -> int:
    """Threads for FFmpeg and speech to text: all cores but one, so the PC stays usable."""
    return max(1, (os.cpu_count() or 2) - 1)


def creation_flags() -> int:
    """Process creation flags: below-normal priority and no window on Windows, none elsewhere."""
    if sys.platform == "win32":
        return _BELOW_NORMAL_PRIORITY_CLASS | _CREATE_NO_WINDOW
    return 0


def kill_tree(process: subprocess.Popen[str]) -> None:
    """Kill a process and everything it started.

    yt-dlp starts its own FFmpeg; killing only yt-dlp on Windows would leave that one downloading
    (and holding our output pipe open) after the job was stopped.
    """
    if sys.platform == "win32" and process.poll() is None:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
            creationflags=_CREATE_NO_WINDOW,
        )
    process.kill()


class ProcessEndedError(Exception):
    """A helper process ended although an answer was expected."""

    def __init__(self, code: int, tail: str) -> None:
        """Keep the exit code and the last lines it printed."""
        super().__init__(f"exit {code}: {tail}")
        self.code = code
        self.tail = tail


class LineProcess:
    """A program that stays running and answers one request line after another."""

    def __init__(self, command: list[str], cwd: Path | None = None) -> None:
        """Start the program below normal priority.

        Raises:
            FileNotFoundError: when the program does not exist.
        """
        self._process = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creation_flags(),
        )
        self._tail: deque[str] = deque(maxlen=_TAIL_LINES)

    def request(
        self, line: str, done: str, on_line: Callable[[str], None], cancel: CancelToken
    ) -> None:
        """Send `line` and hand every answer line to `on_line` until the line `done` arrives.

        Cancelling kills the program at once.

        Raises:
            Cancelled: when stopped.
            ProcessEndedError: when the program ended without finishing the answer.
        """
        cancel.raise_if_cancelled()
        process = self._process
        assert process.stdin is not None and process.stdout is not None
        forget = cancel.on_cancel(lambda: kill_tree(process))
        try:
            try:
                process.stdin.write(line + "\n")
                process.stdin.flush()
            except OSError:
                # It is already gone; its last lines below say why.
                logger.warning("The helper process stopped reading", exc_info=True)
            for raw in process.stdout:
                answer = raw.rstrip()
                if answer == done:
                    return
                self._tail.append(answer)
                on_line(answer)
            code = process.wait()
        finally:
            forget()
        cancel.raise_if_cancelled()
        raise ProcessEndedError(code, "\n".join(self._tail))

    def close(self) -> None:
        """Let the program end by closing its input; kill it if it does not."""
        process = self._process
        if process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                logger.warning("The helper process was already gone", exc_info=True)
        try:
            process.wait(_CLOSE_SECONDS)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            process.wait()
        if process.stdout is not None:
            process.stdout.close()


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
    forget = cancel.on_cancel(lambda: kill_tree(process))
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
            kill_tree(process)
            process.wait()
    if cancel.cancelled:
        raise Cancelled
    return code, "\n".join(tail)
