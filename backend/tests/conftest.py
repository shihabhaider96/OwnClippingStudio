"""Settings shared by every test."""

import pytest

from app import runtime
from tests.job_fakes import FakeGraphicsProbe


@pytest.fixture(autouse=True)
def no_real_graphics_card(monkeypatch: pytest.MonkeyPatch) -> None:
    """Apps built with the real runtime must not run nvidia-smi, FFmpeg or CUDA checks."""
    monkeypatch.setattr(runtime, "NvidiaProbe", FakeGraphicsProbe)
