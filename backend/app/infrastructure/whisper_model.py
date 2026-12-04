"""The speech-to-text models: faster-whisper "base" and "small", each downloaded once on first use.

The files are fetched directly (not through the Hugging Face cache) so the screen can show real
progress, the download can be cancelled, and everything the app downloads stays in its data folder.
"""

from __future__ import annotations

import errno
import hashlib
import logging
import shutil
import socket
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.domain.caption_settings import CaptionQuality

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 30
_CHUNK_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True)
class ModelFile:
    """One file of a model; `sha256` is checked for the large one."""

    name: str
    size: int
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """Where a model is kept, where it comes from and what it consists of."""

    folder: str
    base_url: str
    files: tuple[ModelFile, ...]

    @property
    def size(self) -> int:
        """Bytes of the whole model."""
        return sum(file.size for file in self.files)


def _hugging_face(name: str, revision: str, files: tuple[ModelFile, ...]) -> ModelSpec:
    """A model of https://huggingface.co/Systran (MIT) at a fixed revision.

    Every PC then gets exactly the files this app was tested with.
    """
    url = f"https://huggingface.co/Systran/{name}/resolve/{revision}/"
    return ModelSpec(name, url, files)


MODELS: Mapping[CaptionQuality, ModelSpec] = {
    CaptionQuality.FAST: _hugging_face(
        "faster-whisper-base",
        "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
        (
            ModelFile("config.json", 2_309),
            ModelFile("tokenizer.json", 2_203_239),
            ModelFile("vocabulary.txt", 459_861),
            ModelFile(
                "model.bin",
                145_217_532,
                "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
            ),
        ),
    ),
    CaptionQuality.BETTER: _hugging_face(
        "faster-whisper-small",
        "536b0662742c02347bc0e980a01041f333bce120",
        (
            ModelFile("config.json", 2_370),
            ModelFile("tokenizer.json", 2_203_239),
            ModelFile("vocabulary.txt", 459_861),
            ModelFile(
                "model.bin",
                483_546_902,
                "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
            ),
        ),
    ),
}

# Opens an address and returns the answer's body (replaced in tests).
Opener = Callable[[str], BinaryIO]
# Free bytes of the drive that holds a folder (replaced in tests).
FreeSpace = Callable[[Path], int]


def _open_url(url: str) -> BinaryIO:
    """Open a download over HTTPS."""
    response: BinaryIO = urllib.request.urlopen(url, timeout=_TIMEOUT_SECONDS)
    return response


def _free_bytes(folder: Path) -> int:
    """Free space of the drive of an existing folder."""
    return shutil.disk_usage(folder).free


def _from(done: int, total: int, on_progress: ProgressCallback) -> Callable[[int], None]:
    """Turn the bytes of one file into the progress of the whole model."""
    return lambda received: on_progress((done + received) / total)


class WhisperModelStore:
    """Knows where the models are and downloads what is missing."""

    def __init__(
        self,
        models_dir: Callable[[], Path],
        models: Mapping[CaptionQuality, ModelSpec] = MODELS,
        opener: Opener = _open_url,
        free_space: FreeSpace = _free_bytes,
    ) -> None:
        """Keep the models under `models_dir`; tests pass small `models` and fakes."""
        self._models_dir = models_dir
        self._models = models
        self._opener = opener
        self._free_space = free_space

    def folder(self, quality: CaptionQuality) -> Path:
        """Where the model of this quality is kept."""
        return self._models_dir() / self._models[quality].folder

    def is_ready(self, quality: CaptionQuality) -> bool:
        """True when every file is there (files only get their name once they are complete)."""
        return all(self._complete(quality, file) for file in self._models[quality].files)

    def missing_bytes(self, quality: CaptionQuality) -> int:
        """How much still has to be downloaded for this quality (0 when it is ready)."""
        files = self._models[quality].files
        return sum(file.size for file in files if not self._complete(quality, file))

    def ensure(
        self, quality: CaptionQuality, on_progress: ProgressCallback, cancel: CancelToken
    ) -> Path:
        """Download the missing files and return the model folder.

        Raises:
            StepFailedError: `no_internet`, `disk_full` or `model_download_failed`.
            Cancelled: when stopped.
        """
        spec = self._models[quality]
        folder = self.folder(quality)
        if self.is_ready(quality):
            return folder
        folder.mkdir(parents=True, exist_ok=True)
        missing = sum(file.size for file in spec.files if not self._complete(quality, file))
        if self._free_space(folder) < missing:
            raise StepFailedError("disk_full", f"The speech model needs {missing} bytes.")
        done = 0
        for file in spec.files:
            if not self._complete(quality, file):
                url = spec.base_url + file.name
                self._download(
                    url, folder / file.name, file, _from(done, spec.size, on_progress), cancel
                )
            done += file.size
            on_progress(done / spec.size)
        return folder

    def _complete(self, quality: CaptionQuality, file: ModelFile) -> bool:
        """True when this file is on the PC with the right size."""
        path = self.folder(quality) / file.name
        return path.is_file() and path.stat().st_size == file.size

    def _download(
        self,
        url: str,
        target: Path,
        file: ModelFile,
        on_bytes: Callable[[int], None],
        cancel: CancelToken,
    ) -> None:
        """Fetch one file into a `.part` file, check it, then give it its name."""
        partial = target.with_name(target.name + ".part")
        digest = hashlib.sha256()
        received = 0
        try:
            with self._opener(url) as body, partial.open("wb") as out:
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
            code = "disk_full" if error.errno == errno.ENOSPC else "model_download_failed"
            raise StepFailedError(code, str(error)) from error
        finally:
            partial.unlink(missing_ok=True)
