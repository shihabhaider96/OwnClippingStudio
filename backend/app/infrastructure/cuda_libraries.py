"""The CUDA libraries that come as pip packages inside the virtual environment.

CTranslate2 (speech to text) loads them by name when it first uses the card, so their folders have
to be on the DLL search path of that process. Nothing is installed system-wide.
"""

from __future__ import annotations

import os
import sys
import sysconfig
from pathlib import Path

_PACKAGES = ("cublas", "cudnn", "cuda_nvrtc")
# The libraries speech to text cannot run without.
REQUIRED = ("cublas64_12.dll", "cudnn64_9.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll")


def library_folders(site: Path | None = None) -> list[Path]:
    """The `bin` folders of the installed NVIDIA packages."""
    root = (site or Path(sysconfig.get_paths()["purelib"])) / "nvidia"
    return [folder for name in _PACKAGES if (folder := root / name / "bin").is_dir()]


def find_library(name: str, folders: list[Path]) -> Path | None:
    """Where a library lies among the folders."""
    return next((folder / name for folder in folders if (folder / name).is_file()), None)


def add_to_search_path() -> None:
    """Let this process find the libraries (only matters on Windows)."""
    folders = library_folders()
    if not folders or sys.platform != "win32":
        return
    os.environ["PATH"] = os.pathsep.join([*map(str, folders), os.environ.get("PATH", "")])
    for folder in folders:
        os.add_dll_directory(str(folder))
