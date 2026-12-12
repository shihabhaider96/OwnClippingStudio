"""Caption words, lines and when captions are outdated (port of `Captions.kt`).

All times are milliseconds from the start of the clip the caption belongs to.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.domain.clip_settings import ClipRange
from app.domain.source import Source

_MS = 1000


@dataclass(frozen=True, slots=True)
class CaptionWord:
    """One spoken word."""

    text: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True)
class CaptionLine:
    """The words that are on screen together; never empty. It may wrap to two rows when drawn."""

    words: tuple[CaptionWord, ...]

    @property
    def start_ms(self) -> int:
        """When the line appears."""
        return self.words[0].start_ms

    @property
    def end_ms(self) -> int:
        """When the line disappears."""
        return self.words[-1].end_ms

    @property
    def text(self) -> str:
        """The words separated by one space."""
        return " ".join(word.text for word in self.words)


@dataclass(frozen=True, slots=True)
class ClipCaptions:
    """The captions of one clip; `clip_number` starts at 1."""

    clip_number: int
    lines: tuple[CaptionLine, ...]
    # Offensive words (normalised spelling) the person chose to show in this clip.
    unmasked: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Captions:
    """The captions of a whole request: made once, edited by the person, burned in by the export."""

    # Tells which video and clips they were made for; see `fingerprint_of`.
    fingerprint: str
    clips: tuple[ClipCaptions, ...] = ()

    def lines_of(self, clip_number: int) -> tuple[CaptionLine, ...]:
        """The lines of one clip, empty when it has none."""
        return next((clip.lines for clip in self.clips if clip.clip_number == clip_number), ())

    def unmasked_of(self, clip_number: int) -> tuple[str, ...]:
        """The offensive words shown on purpose in one clip."""
        return next((clip.unmasked for clip in self.clips if clip.clip_number == clip_number), ())

    def has_clip(self, clip_number: int) -> bool:
        """True when this clip was transcribed or typed (even when no words were found)."""
        return any(clip.clip_number == clip_number for clip in self.clips)

    def with_lines(self, clip_number: int, lines: Sequence[CaptionLine]) -> Captions:
        """Replace the lines of one clip, adding the clip in order when it has no entry yet."""
        others = [clip for clip in self.clips if clip.clip_number != clip_number]
        updated = [*others, ClipCaptions(clip_number, tuple(lines), self.unmasked_of(clip_number))]
        return replace(self, clips=tuple(sorted(updated, key=lambda clip: clip.clip_number)))

    def with_unmasked(self, clip_number: int, word: str, show: bool) -> Captions:
        """Show (or mask again) one offensive word in one clip."""
        shown = {w for w in self.unmasked_of(clip_number) if w != word}
        if show:
            shown.add(word)
        others = [clip for clip in self.clips if clip.clip_number != clip_number]
        lines = self.lines_of(clip_number)
        updated = [*others, ClipCaptions(clip_number, lines, tuple(sorted(shown)))]
        return replace(self, clips=tuple(sorted(updated, key=lambda clip: clip.clip_number)))


def video_key(source: Source) -> str:
    """What identifies a video, also after the same link or file is chosen again."""
    return source.url or source.file_path or source.id


def fingerprint_of(video: str, ranges: Sequence[ClipRange]) -> str:
    """A text that changes whenever the video, the number of clips or any clip time changes."""
    return video + "#" + "|".join(f"{clip.start_ms}-{clip.end_ms}" for clip in ranges)


def is_outdated(captions: Captions | None, video: str, ranges: Sequence[ClipRange]) -> bool:
    """True when captions exist but were made for other clips than the current ones."""
    return captions is not None and captions.fingerprint != fingerprint_of(video, ranges)


def clean_words(words: Sequence[CaptionWord], clip_ms: int) -> list[CaptionWord]:
    """Make transcribed words safe to use: trimmed, inside the clip, in order, never overlapping."""
    cleaned: list[CaptionWord] = []
    previous_end = 0
    for word in words:
        text = " ".join(word.text.split())
        start = max(word.start_ms, previous_end)
        if not text or start >= clip_ms:
            continue
        end = min(max(word.end_ms, start + 1), clip_ms)
        cleaned.append(CaptionWord(text, start, end))
        previous_end = end
    return cleaned
