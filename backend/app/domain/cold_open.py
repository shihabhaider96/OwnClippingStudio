"""The cold open: the punchiest line of a moment is played first, then the moment from its start.

Pure Python. Moment times are milliseconds from the start of the video; caption lines and crop
paths are milliseconds from the start of the clip.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.caption_segmenter import segment
from app.domain.captions import CaptionLine, CaptionWord
from app.domain.crop_path import CropKeyframe, CropPath
from app.domain.moments import LEAD_IN_MS, TAIL_MS

MIN_COLD_OPEN_MS = 2_000
MAX_COLD_OPEN_MS = 3_000
# A line this close to the start of the moment is already how the clip opens.
_ALREADY_OPENING_MS = 3_000


def cold_open_range(
    words: Sequence[CaptionWord], punch_first_word: int, moment: tuple[int, int]
) -> tuple[int, int] | None:
    """The 2 to 3 seconds to play first, snapped to whole words inside the moment.

    It starts with the first word of the punch line. Returns `None` when the moment already opens
    with that line, or when it holds too few words.
    """
    inside = [i for i, w in enumerate(words) if w.start_ms >= moment[0] and w.end_ms <= moment[1]]
    if not inside:
        return None
    start = min(max(punch_first_word, inside[0]), inside[-1])
    # A punch line at the very end is led into, so there are still two seconds to play.
    while start > inside[0] and words[inside[-1]].end_ms - words[start].start_ms < MIN_COLD_OPEN_MS:
        start -= 1
    end = start
    while end < inside[-1] and words[end].end_ms - words[start].start_ms < MIN_COLD_OPEN_MS:
        if words[end + 1].end_ms - words[start].start_ms > MAX_COLD_OPEN_MS:
            break
        end += 1
    if words[start].start_ms - moment[0] < _ALREADY_OPENING_MS:
        return None
    before = words[start - 1].end_ms if start > 0 else 0
    after = words[end + 1].start_ms if end + 1 < len(words) else moment[1]
    begin = min(words[start].start_ms, max(before, words[start].start_ms - LEAD_IN_MS, moment[0]))
    finish = max(words[end].end_ms, min(after, words[end].end_ms + TAIL_MS, moment[1]))
    return begin, finish


def lines_with_cold_open(
    lines: Sequence[CaptionLine], offset_ms: int, length_ms: int
) -> tuple[CaptionLine, ...]:
    """Captions of a clip that first plays `length_ms` from `offset_ms` of itself.

    The words of the opening are repeated at the front; all others move back by its length.
    """
    opening: list[CaptionWord] = []
    for line in lines:
        for word in line.words:
            middle = (word.start_ms + word.end_ms) // 2
            if offset_ms <= middle < offset_ms + length_ms:
                start = max(0, word.start_ms - offset_ms)
                end = min(length_ms, word.end_ms - offset_ms)
                opening.append(CaptionWord(word.text, start, max(end, start + 1)))
    moved = [
        CaptionLine(
            tuple(
                CaptionWord(w.text, w.start_ms + length_ms, w.end_ms + length_ms)
                for w in line.words
            )
        )
        for line in lines
    ]
    return (*segment(opening), *moved)


def path_with_cold_open(path: CropPath, offset_ms: int, length_ms: int) -> CropPath:
    """The camera path of a clip with a cold open: the opening's own positions, then the clip's.

    The two meet in a jump (a cut), not a pan.
    """
    opening = [CropKeyframe(0, path.center_at(offset_ms))]
    opening += [
        CropKeyframe(frame.time_ms - offset_ms, frame.center)
        for frame in path.keyframes
        if offset_ms < frame.time_ms < offset_ms + length_ms
    ]
    opening.append(CropKeyframe(length_ms - 1, path.center_at(offset_ms + length_ms - 1)))
    rest = [CropKeyframe(length_ms, path.center_at(0))]
    rest += [
        CropKeyframe(frame.time_ms + length_ms, frame.center)
        for frame in path.keyframes
        if frame.time_ms > 0
    ]
    return CropPath((*opening, *rest))
