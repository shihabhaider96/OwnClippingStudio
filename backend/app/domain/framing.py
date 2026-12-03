"""FFmpeg filter text for the output formats (pure string building, nothing is run here)."""

from __future__ import annotations

from app.domain.clip_settings import OutputMode

PREVIEW_WIDTH = 270
PREVIEW_HEIGHT = 480


def framing_filter(mode: OutputMode, crop_position: int, width: int, height: int) -> str:
    """Return the `-vf` filter that frames one picture in a `width` x `height` canvas.

    * ORIGINAL keeps the picture as it is, only scaled to the canvas height.
    * FIT_BLUR shows the whole picture in the middle over a blurred, enlarged copy of itself.
    * CENTER_CROP fills the canvas; `crop_position` 0 = left edge, 100 = right edge.
    * FOLLOW_PERSON also uses the centre plus the position here: the person finder runs only while
      clips are made, where the position is added on top of the person's path.
    """
    if mode is OutputMode.ORIGINAL:
        return f"scale=-2:{height}"
    if mode is OutputMode.FIT_BLUR:
        return (
            "split[background][foreground];"
            f"[background]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=20:2[blurred];"
            f"[foreground]scale={width}:{height}:force_original_aspect_ratio=decrease[sharp];"
            "[blurred][sharp]overlay=(W-w)/2:(H-h)/2"
        )
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}:(iw-ow)*{crop_position}/100:0"
    )
