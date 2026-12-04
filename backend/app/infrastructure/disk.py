"""Free disk space and the folders the app writes to."""

from __future__ import annotations

import ctypes
import os
import shutil
import sys
import uuid
from pathlib import Path

# Windows "Known Folder" id of the user's Videos folder (it may have been moved, for example to
# OneDrive, so asking Windows is more reliable than guessing `~/Videos`).
_FOLDERID_VIDEOS = "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}"
OUTPUT_FOLDER_NAME = "OwnClipping"


def _existing_part(folder: Path) -> Path:
    """The folder itself, or its nearest parent that exists (a folder not yet made has no stats)."""
    current = folder.resolve()
    while not current.exists() and current.parent != current:
        current = current.parent
    return current


class ShutilDiskSpace:
    """Free space measured with the operating system."""

    def free_bytes(self, folder: Path) -> int:
        """Free bytes on the drive that holds `folder`."""
        return shutil.disk_usage(_existing_part(folder)).free

    def same_drive(self, first: Path, second: Path) -> bool:
        """True when both folders are on the same drive (same device number)."""
        return os.stat(_existing_part(first)).st_dev == os.stat(_existing_part(second)).st_dev


def videos_folder() -> Path:
    """The user's Videos folder (Windows asks the shell; other systems use `~/Videos`)."""
    if sys.platform == "win32":
        try:
            guid = _guid(_FOLDERID_VIDEOS)
            buffer = ctypes.c_wchar_p()
            result = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, None, ctypes.byref(buffer)
            )
            if result == 0 and buffer.value:
                path = Path(buffer.value)
                ctypes.windll.ole32.CoTaskMemFree(buffer)
                return path
        except (OSError, AttributeError):
            pass
    return Path.home() / "Videos"


def _guid(text: str) -> ctypes.Structure:
    """Build a Windows GUID structure from its text form."""

    class Guid(ctypes.Structure):
        """The `GUID` structure of the Windows API."""

        _fields_ = (
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        )

    value = uuid.UUID(text)
    data4 = (ctypes.c_ubyte * 8)(*value.bytes[8:])
    return Guid(value.time_low, value.time_mid, value.time_hi_version, data4)


def default_output_dir() -> Path:
    """Where finished clips go: an `OwnClipping` folder inside the user's Videos folder."""
    return videos_folder() / OUTPUT_FOLDER_NAME
