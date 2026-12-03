"""Shows a folder in the system file manager (Windows Explorer on the target PC)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


class SystemFolderOpener:
    """Opens Explorer, with a file highlighted when one is given."""

    def open(self, folder: Path, select: Path | None = None) -> None:
        """Open `folder`; with `select` Explorer highlights that file.

        The folder is created first so the button never opens an error.
        """
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            if select is not None and select.is_file():
                # One argument "/select,<path>" is how Explorer expects it.
                subprocess.Popen(["explorer", f"/select,{select}"])
            else:
                subprocess.Popen(["explorer", str(folder)])
            return
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(folder)])
