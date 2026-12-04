"""How ffprobe is started."""

import subprocess
from typing import Any

import pytest

from app.infrastructure.media_probe import FfprobeMediaProbe
from app.infrastructure.process import creation_flags


def test_ffprobe_does_not_share_the_console_of_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ctrl+C reaches every program on the console; ffprobe dying that way failed running jobs."""
    seen: dict[str, Any] = {}

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        """Stand in for `subprocess.run` and keep its options."""
        seen.update(options)
        return subprocess.CompletedProcess(command, 0, stdout='{"format": {}, "streams": []}')

    monkeypatch.setattr("subprocess.run", run)
    FfprobeMediaProbe().probe("video.mp4")
    assert seen["creationflags"] == creation_flags()
