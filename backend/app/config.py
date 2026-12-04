"""Runtime settings. The backend is local-only, so the host is a constant, not a setting."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.infrastructure.disk import default_output_dir

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
# Where folders go on this PC while nothing else was chosen, if the drive exists.
PREFERRED_ROOT = Path("F:/OwnClipping")

_REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class Settings:
    """Where the database is, and the folders to start from.

    The data folder (ignored by git) holds the database. It is also the work folder when no other
    one applies; the folders actually in use are decided at startup and live in `JobFolders`.
    """

    data_dir: Path
    # Where finished clips go; `None` means `<data>/output` (used by tests).
    output_override: Path | None = None
    # Used instead while nothing was chosen, when their drive exists. Tests have neither.
    preferred_work: Path | None = None
    preferred_clips: Path | None = None

    @property
    def db_path(self) -> Path:
        """SQLite file holding all jobs and clips."""
        return self.data_dir / "jobs.db"

    @property
    def temp_dir(self) -> Path:
        """Scratch space for partial downloads; emptied on startup and after each clip."""
        return self.data_dir / "temp"

    @property
    def output_dir(self) -> Path:
        """Finished clips: the `OwnClipping` folder in the user's Videos folder when running."""
        return self.output_override or self.data_dir / "output"

    @property
    def cache_dir(self) -> Path:
        """Full downloads kept by "Keep downloaded videos"."""
        return self.data_dir / "cache"

    @property
    def thumbnails_dir(self) -> Path:
        """Small pictures of finished clips (made on demand, safe to delete)."""
        return self.data_dir / "thumbnails"

    @property
    def models_dir(self) -> Path:
        """Downloaded model files (for example Whisper)."""
        return self.data_dir / "models"


def server_port() -> int:
    """The port to listen on: `OWNCLIPPING_PORT`, or 8000.

    Raises:
        ValueError: when the variable is not a port number.
    """
    text = os.environ.get("OWNCLIPPING_PORT")
    if not text:
        return DEFAULT_PORT
    port = int(text)
    if not 0 < port < 65536:
        raise ValueError(f"OWNCLIPPING_PORT must be between 1 and 65535, not {port}.")
    return port


def load_settings() -> Settings:
    """Read settings from the environment, defaulting to `<repo>/data` and drive F.

    A separate data folder (`OWNCLIPPING_DATA_DIR`, used for test runs) switches both preferred
    folders off, so such a run never touches the real ones.
    """
    override = os.environ.get("OWNCLIPPING_DATA_DIR")
    output = os.environ.get("OWNCLIPPING_OUTPUT_DIR")
    return Settings(
        data_dir=Path(override) if override else _REPO_ROOT / "data",
        output_override=Path(output) if output else default_output_dir(),
        preferred_work=None if override else PREFERRED_ROOT / "Data",
        preferred_clips=None if override or output else PREFERRED_ROOT / "Clips",
    )
