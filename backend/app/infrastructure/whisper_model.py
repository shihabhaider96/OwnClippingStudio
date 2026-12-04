"""The speech-to-text model: faster-whisper "base", downloaded once into `data/models`.

The files are fetched directly (not through the Hugging Face cache) so the screen can show real
progress, the download can be cancelled, and everything the app downloads stays in its data folder.
"""

from __future__ import annotations

import hashlib
import logging
import socket
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError

logger = logging.getLogger(__name__)

MODEL_FOLDER = "faster-whisper-base"
# A fixed revision of https://huggingface.co/Systran/faster-whisper-base (MIT), so every PC gets
# exactly the files this app was tested with.
_REVISION = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
_BASE_URL = f"https://huggingface.co/Systran/faster-whisper-base/resolve/{_REVISION}/"
_TIMEOUT_SECONDS = 30
_CHUNK_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class ModelFile:
    """One file of the model; `sha256` is checked for the large one."""

    name: str
    size: int
    sha256: str | None = None


MODEL_FILES = (
    ModelFile("config.json", 2_309),
    ModelFile("tokenizer.json", 2_203_239),
    ModelFile("vocabulary.txt", 459_861),
    ModelFile(
        "model.bin",
        145_217_532,
        "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
    ),
)

# Opens an address and returns the answer's body (replaced in tests).
Opener = Callable[[str], BinaryIO]


def _open_url(url: str) -> BinaryIO:
    """Open a download over HTTPS."""
    response: BinaryIO = urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS)
    return response


def _from(done: int, total: int, on_progress: ProgressCallback) -> Callable[[int], None]:
    """Turn the bytes of one file into the progress of the whole model."""
    return lambda received: on_progress((done + received) / total)


class WhisperModelStore:
    """Knows where the model is and downloads what is missing."""

    def __init__(
        self,
        models_dir: Path,
        files: tuple[ModelFile, ...] = MODEL_FILES,
        opener: Opener = _open_url,
    ) -> None:
        """Keep the model under `models_dir`; tests pass small `files` and a fake `opener`."""
        self.folder = models_dir / MODEL_FOLDER
        self._files = files
        self._opener = opener

    def is_ready(self) -> bool:
        """True when every file is there (files only get their name once they are complete)."""
        return all(self._complete(file) for file in self._files)

    def ensure(self, on_progress: ProgressCallback, cancel: CancelToken) -> Path:
        """Download the missing files and return the model folder.

        Raises:
            StepFailedError: `no_internet` or `model_download_failed`.
            Cancelled: when stopped.
        """
        if self.is_ready():
            return self.folder
        self.folder.mkdir(parents=True, exist_ok=True)
        total = sum(file.size for file in self._files)
        done = 0
        for file in self._files:
            if not self._complete(file):
                self._download(file, _from(done, total, on_progress), cancel)
            done += file.size
            on_progress(done / total)
        return self.folder

    def _complete(self, file: ModelFile) -> bool:
        """True when this file is on the PC with the right size."""
        path = self.folder / file.name
        return path.is_file() and path.stat().st_size == file.size

    def _download(
        self, file: ModelFile, on_bytes: Callable[[int], None], cancel: CancelToken
    ) -> None:
        """Fetch one file into a `.part` file, check it, then give it its name."""
        target = self.folder / file.name
        partial = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        received = 0
        try:
            with self._opener(_BASE_URL + file.name) as body, partial.open("wb") as out:
                while chunk := body.read(_CHUNK_BYTES):
                    cancel.raise_if_cancelled()
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    on_bytes(min(received, file.size))
            if received != file.size or (file.sha256 and digest.hexdigest() != file.sha256):
                raise StepFailedError(
                    "model_download_failed", f"{file.name} arrived incomplete or damaged."
                )
            partial.replace(target)
        except urllib.error.URLError as error:
            offline = isinstance(error.reason, socket.gaierror)
            code = "no_internet" if offline else "model_download_failed"
            raise StepFailedError(code, str(error)) from error
        except OSError as error:
            logger.warning("Model download failed", exc_info=True)
            raise StepFailedError("model_download_failed", str(error)) from error
        finally:
            partial.unlink(missing_ok=True)
