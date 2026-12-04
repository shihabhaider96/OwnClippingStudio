"""Updates the yt-dlp package inside this app's own virtual environment."""

from __future__ import annotations

import importlib
import importlib.metadata
import subprocess
import sys

from app.domain.source import SourceError, SourceErrorCode
from app.infrastructure.process import creation_flags

# The `default` extra brings `yt-dlp-ejs`, which solves YouTube's player challenges with Deno.
PACKAGE = "yt-dlp[default]"
_UPDATE_TIMEOUT_SECONDS = 300
_NETWORK_HINTS = ("getaddrinfo", "connection", "timed out", "network", "could not find a version")
# pip's last try to reach the package index failed.
_GAVE_UP = "retry(total=0,"


def _forget_loaded_yt_dlp() -> None:
    """Drop yt-dlp from the import cache so the next import loads the freshly installed files."""
    for name in [name for name in sys.modules if name == "yt_dlp" or name.startswith("yt_dlp.")]:
        del sys.modules[name]
    importlib.invalidate_caches()


def never_reached_index(output: str) -> bool:
    """True when pip ended "successfully" only because the installed version was all it could see.

    Without a connection pip keeps what is there and exits with 0, which is not an update.
    """
    lowered = output.lower()
    return _GAVE_UP in lowered and "successfully installed" not in lowered


class PipYtDlpUpdater:
    """Runs `pip install --upgrade` for yt-dlp with this process's Python (the project venv)."""

    def update(self) -> str:
        """Upgrade yt-dlp and return the installed version.

        Raises:
            SourceError: `NO_INTERNET` when pip could not reach the package index, otherwise
                `UPDATE_FAILED` with pip's output as detail.
        """
        command = [sys.executable, "-m", "pip", "install", "--upgrade", PACKAGE]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=_UPDATE_TIMEOUT_SECONDS,
                check=False,
                creationflags=creation_flags(),
            )
        except subprocess.TimeoutExpired as error:
            raise SourceError(SourceErrorCode.NO_INTERNET, "pip timed out.") from error
        if result.returncode != 0:
            output = (result.stderr or result.stdout).strip()
            is_network = any(hint in output.lower() for hint in _NETWORK_HINTS)
            code = SourceErrorCode.NO_INTERNET if is_network else SourceErrorCode.UPDATE_FAILED
            raise SourceError(code, output)
        if never_reached_index(result.stdout + result.stderr):
            raise SourceError(SourceErrorCode.NO_INTERNET, result.stderr.strip())
        _forget_loaded_yt_dlp()
        return importlib.metadata.version("yt-dlp")
