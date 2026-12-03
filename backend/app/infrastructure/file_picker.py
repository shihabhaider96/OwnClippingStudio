"""Native "open file" window, so a video can be used in place without copying or uploading it."""

from __future__ import annotations

VIDEO_PATTERNS = "*.mp4 *.mkv *.mov *.webm *.avi *.m4v *.ts *.flv *.wmv"


class TkFilePicker:
    """Opens the operating system's file dialog on this PC (the backend runs locally)."""

    def pick(self) -> str | None:
        """Show the dialog and return the chosen path, or `None` when it was cancelled.

        A hidden always-on-top root window makes the dialog appear in front of the browser.
        """
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            chosen = filedialog.askopenfilename(
                title="Choose a video",
                filetypes=[("Video files", VIDEO_PATTERNS), ("All files", "*.*")],
            )
        finally:
            root.destroy()
        return str(chosen) if chosen else None
