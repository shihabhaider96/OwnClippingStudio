"""What "Find moments" downloads once: llama.cpp, the language model and the sound classifier.

Every file is a fixed release, checked by size and SHA-256 before it is used, and kept in the work
folder. A stopped download continues where it was.

- llama.cpp (MIT), official ggml-org release, Vulkan build.
- Qwen3.5-4B (Apache 2.0), 4-bit GGUF conversion by Unsloth.
- YAMNet (Apache 2.0), MediaPipe's sound classifier.
"""

from __future__ import annotations

import errno
import hashlib
import logging
import shutil
import socket
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

from app.application.job_ports import CancelToken, ProgressCallback, StepFailedError
from app.application.moment_ports import Download, ModelPaths

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 30
_CHUNK_BYTES = 1024 * 1024
FOLDER = "find-moments"
SERVER_PROGRAM = "llama-server.exe"
# Not "*.part": those are removed at every start, and this download is worth continuing.
_UNFINISHED = ".download"


@dataclass(frozen=True, slots=True)
class RemoteFile:
    """One file to download. `name` is what the screen calls it, `file` its name on disk."""

    name: str
    file: str
    url: str
    size: int
    sha256: str


RUNTIME = RemoteFile(
    "runtime",
    "llama-b12977-bin-win-vulkan-x64.zip",
    "https://github.com/ggml-org/llama.cpp/releases/download/b12977/"
    "llama-b12977-bin-win-vulkan-x64.zip",
    38_599_391,
    "7eb25d19b6279242eadcd6bca45a1ffb2660b7de7fe074014ae6e2dc739c511f",
)
LANGUAGE_MODEL = RemoteFile(
    "language",
    "Qwen3.5-4B-Q4_K_S.gguf",
    "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/"
    "e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_S.gguf",
    2_590_430_368,
    "27caeb0e4b999d92ce0a9fdbdd1a7ba5112908d9de125645883732274be2ea77",
)
SOUND_MODEL = RemoteFile(
    "sound",
    "yamnet.tflite",
    "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/"
    "yamnet.tflite",
    4_126_810,
    "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf",
)

# Opens a request and returns the answer (replaced in tests).
Opener = Callable[[urllib.request.Request], Any]


def _open(request: urllib.request.Request) -> BinaryIO:
    """Open a download over HTTPS."""
    response: BinaryIO = urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS)
    return response


def _free_bytes(folder: Path) -> int:
    """Free space of the drive of an existing folder."""
    return shutil.disk_usage(folder).free


class MomentModelStore:
    """Knows where the files are and downloads what is missing."""

    def __init__(
        self,
        models_dir: Callable[[], Path],
        files: tuple[RemoteFile, RemoteFile, RemoteFile] = (RUNTIME, LANGUAGE_MODEL, SOUND_MODEL),
        opener: Opener = _open,
        free_space: Callable[[Path], int] = _free_bytes,
    ) -> None:
        """Keep the files under `models_dir`; tests pass small files and fakes."""
        self._models_dir = models_dir
        self._runtime, self._language, self._sound = files
        self._opener = opener
        self._free_space = free_space

    def paths(self) -> ModelPaths:
        """Where everything is (or will be)."""
        folder = self._models_dir() / FOLDER
        runtime = folder / Path(self._runtime.file).stem / SERVER_PROGRAM
        return ModelPaths(runtime, folder / self._language.file, folder / self._sound.file)

    def missing(self) -> list[Download]:
        """What still has to be downloaded."""
        return [Download(item.name, item.size) for item in self._wanted()]

    def ensure(self, on_progress: ProgressCallback, cancel: CancelToken) -> ModelPaths:
        """Download what is missing and unpack the program.

        Raises:
            StepFailedError: `no_internet`, `disk_full` or `model_download_failed`.
            Cancelled: when stopped.
        """
        wanted = self._wanted()
        paths = self.paths()
        if not wanted:
            return paths
        folder = self._models_dir() / FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        total = sum(item.size for item in wanted)
        if self._free_space(folder) < total:
            raise StepFailedError("disk_full", f"The models need {total} bytes.")
        done = 0
        for item in wanted:

            def within(received: int, before: int = done) -> None:
                """Progress of all downloads together."""
                on_progress((before + received) / total)

            self._download(item, folder / item.file, within, cancel)
            if item is self._runtime:
                self._unpack(folder / item.file, paths.runtime.parent)
            done += item.size
        return paths

    def _wanted(self) -> list[RemoteFile]:
        """The files that are not here yet; the program counts as here once it is unpacked."""
        paths = self.paths()
        wanted: list[RemoteFile] = []
        if not paths.runtime.is_file():
            wanted.append(self._runtime)
        for item, path in (
            (self._language, paths.language_model),
            (self._sound, paths.sound_model),
        ):
            if not path.is_file() or path.stat().st_size != item.size:
                wanted.append(item)
        return wanted

    def _download(
        self,
        item: RemoteFile,
        target: Path,
        on_bytes: Callable[[int], None],
        cancel: CancelToken,
    ) -> None:
        """Fetch one file (continuing an earlier try), check it, then give it its name."""
        partial = target.with_name(target.name + _UNFINISHED)
        try:
            received = partial.stat().st_size if partial.is_file() else 0
            if received < item.size:
                self._fetch(item, partial, received, on_bytes, cancel)
            if partial.stat().st_size != item.size or _sha256(partial, cancel) != item.sha256:
                partial.unlink()
                raise StepFailedError(
                    "model_download_failed", f"{item.file} arrived incomplete or damaged."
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

    def _fetch(
        self,
        item: RemoteFile,
        partial: Path,
        received: int,
        on_bytes: Callable[[int], None],
        cancel: CancelToken,
    ) -> None:
        """Download into `partial`, asking only for what is missing."""
        headers = {"Range": f"bytes={received}-"} if received else {}
        request = urllib.request.Request(item.url, headers=headers)
        with self._opener(request) as body:
            # A server that ignores the request for the rest sends everything again.
            resumed = received > 0 and getattr(body, "status", None) == 206
            if not resumed:
                received = 0
            with partial.open("ab" if resumed else "wb") as out:
                while chunk := body.read(_CHUNK_BYTES):
                    cancel.raise_if_cancelled()
                    out.write(chunk)
                    received += len(chunk)
                    on_bytes(min(received, item.size))

    @staticmethod
    def _unpack(archive: Path, folder: Path) -> None:
        """Unpack the checked program archive; the folder only appears once it is complete.

        Raises:
            StepFailedError: `model_download_failed`.
        """
        partial = folder.with_name(folder.name + ".unpacking")
        try:
            shutil.rmtree(partial, ignore_errors=True)
            with zipfile.ZipFile(archive) as packed:
                packed.extractall(partial)
            if not (partial / SERVER_PROGRAM).is_file():
                raise StepFailedError("model_download_failed", f"{SERVER_PROGRAM} is missing.")
            shutil.rmtree(folder, ignore_errors=True)
            partial.replace(folder)
            archive.unlink()
        except (OSError, zipfile.BadZipFile) as error:
            raise StepFailedError("model_download_failed", str(error)) from error


def _sha256(path: Path, cancel: CancelToken) -> str:
    """The checksum of a file.

    Raises:
        Cancelled: when stopped.
    """
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK_BYTES):
            cancel.raise_if_cancelled()
            digest.update(chunk)
    return digest.hexdigest()
