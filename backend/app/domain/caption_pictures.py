"""What is on screen when: caption lines turned into timed, fitted text blocks. Pure Python.

The choices follow the Android app's `CaptionOverlay.kt` and `CaptionBitmapRenderer.kt`; the
result is written as an ASS subtitle file by `infrastructure/ass_subtitles.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

from app.domain.caption_layout import CaptionBox, caption_box, effective_position
from app.domain.caption_segmenter import current_word_index, display_groups
from app.domain.caption_settings import CaptionPosition, CaptionSettings, CaptionTemplate
from app.domain.captions import CaptionLine
from app.domain.style_animation import pop_max_scale
from app.domain.style_layout import Font, FontMetrics, TextBlock, fit_block
from app.domain.text_script import is_right_to_left

# The box padding is this share of the text size; the text area is narrower by that much.
BOX_PADDING_SHARE = 0.35
# Subtitle files count in hundredths of a second; anything shorter cannot be shown.
_SHORTEST_MS = 10


@dataclass(frozen=True, slots=True)
class CaptionPicture:
    """One unchanging caption: from when to when, what it says and where."""

    start_ms: int
    end_ms: int
    block: TextBlock
    box: CaptionBox
    # Index of the highlighted word among `words`, or `None`.
    highlight: int | None
    words: tuple[str, ...]
    # True when this picture is the moment the group pops in.
    pops: bool

    def rows(self) -> list[list[tuple[str, bool]]]:
        """Each wrapped row as pieces of `(text, highlighted)`.

        Rows are matched to words by counting letters, so a very long word that had to be split
        over two rows stays highlighted on both.
        """
        owners = [index for index, word in enumerate(self.words) for _ in "".join(word.split())]
        position = 0
        rows: list[list[tuple[str, bool]]] = []
        for line in self.block.lines:
            pieces: list[tuple[str, bool]] = []
            for letter in line:
                if letter.isspace():
                    marked = False
                else:
                    marked = owners[position] == self.highlight
                    position += 1
                if pieces and pieces[-1][1] == marked:
                    pieces[-1] = (pieces[-1][0] + letter, marked)
                else:
                    pieces.append((letter, marked))
            rows.append(pieces)
        return rows

    @property
    def top(self) -> int:
        """Top of the first row: the rows are centred in the caption box."""
        area = self.box.area
        return area.top + (area.height - self.block.height) // 2


def _fit(text: str, box: CaptionBox, template: CaptionTemplate, metrics: FontMetrics) -> TextBlock:
    """Fit a group into the box, leaving room for what the look adds around the letters."""
    shrink = 1.0
    if template is CaptionTemplate.BOXED:
        shrink = 1.0 + BOX_PADDING_SHARE
    elif template is CaptionTemplate.BOLD_POP:
        shrink = pop_max_scale()
    font = Font.ANTON if template is CaptionTemplate.BOLD_POP else Font.POPPINS
    return fit_block(
        text,
        font,
        int(box.area.width / shrink),
        int(box.area.height / shrink),
        box.max_text_size,
        box.min_text_size,
        metrics,
    )


def _moments(group: CaptionLine, end_ms: int, settings: CaptionSettings, hook_ms: int) -> list[int]:
    """The times at which the picture of a group changes, including its start and end."""
    moments = {group.start_ms, end_ms}
    changes: list[int] = []
    if settings.template is CaptionTemplate.WORD_HIGHLIGHT:
        changes += [word.start_ms for word in group.words]
    if settings.position is CaptionPosition.MIDDLE:
        changes.append(hook_ms)
    moments.update(moment for moment in changes if group.start_ms < moment < end_ms)
    return sorted(moments)


def caption_pictures(
    lines: Sequence[CaptionLine],
    settings: CaptionSettings,
    size: tuple[int, int],
    clip_ms: int,
    hook_window_ms: int,
    metrics: FontMetrics,
) -> list[CaptionPicture]:
    """Every picture of the captions of one clip, in time order.

    A group ends where the next one starts, so two captions are never on screen together. It reads
    in the direction of its whole line: the three words of a "bold pop" group that begin with an
    English name still belong to their Urdu sentence.
    """
    if not settings.is_on:
        return []
    ordered = sorted(lines, key=lambda line: line.start_ms)
    groups = [
        (group, is_right_to_left(line.text))
        for line in ordered
        for group in display_groups([line], settings.template)
    ]
    pictures: list[CaptionPicture] = []
    for number, (group, right_to_left) in enumerate(groups):
        following = groups[number + 1][0].start_ms if number + 1 < len(groups) else clip_ms
        end = min(group.end_ms, following, clip_ms)
        if end - group.start_ms < _SHORTEST_MS:
            continue
        moments = _moments(group, end, settings, hook_window_ms)
        for start, stop in pairwise(moments):
            if stop - start < _SHORTEST_MS:
                continue
            position = effective_position(settings.position, start, hook_window_ms)
            box = caption_box(size[0], size[1], position, settings.size)
            block = _fit(group.text, box, settings.template, metrics)
            highlight = None
            if settings.template is CaptionTemplate.WORD_HIGHLIGHT:
                highlight = current_word_index(group, start)
            pictures.append(
                CaptionPicture(
                    start,
                    stop,
                    replace(block, right_to_left=right_to_left),
                    box,
                    highlight,
                    tuple(word.text for word in group.words),
                    settings.template is CaptionTemplate.BOLD_POP and start == group.start_ms,
                )
            )
    return pictures
