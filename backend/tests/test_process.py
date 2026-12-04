"""Stopping a program also stops the programs it started."""

import sys
import time

import pytest

from app.application.job_ports import Cancelled, CancelToken
from app.infrastructure.process import run_streaming

# A parent that starts a long-running child which inherits the output pipe (like yt-dlp + FFmpeg).
_PARENT = (
    "import subprocess, sys, time;"
    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
    "print('started', flush=True);"
    "time.sleep(60)"
)


@pytest.mark.skipif(sys.platform != "win32", reason="the app runs on Windows")
def test_cancelling_kills_the_whole_process_tree() -> None:
    token = CancelToken()
    began = time.monotonic()
    with pytest.raises(Cancelled):
        run_streaming([sys.executable, "-c", _PARENT], lambda _: token.interrupt(), token)
    # Reading ends only when the child has closed the pipe too, so it was killed as well.
    assert time.monotonic() - began < 30
