"""Native "choose a folder" window (the backend runs on this PC, so it can show one)."""

from __future__ import annotations

from pathlib import Path


class TkFolderPicker:
    """Opens the operating system's folder dialog."""

    def pick(self, title: str, start: Path) -> str | None:
        """Show the dialog at `start` and return the chosen folder, or `None` when cancelled.

        A hidden always-on-top root window makes the dialog appear in front of the browser.
        """
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            chosen = filedialog.askdirectory(title=title, initialdir=str(start), mustexist=False)
        finally:
            root.destroy()
        return str(Path(chosen)) if chosen else None
