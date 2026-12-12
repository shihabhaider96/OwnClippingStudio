"""Shorts thumbnails: which frame, which words and where they go. Pure Python.

A thumbnail is always a 1080x1920 picture. Face boxes are fractions of that picture, so the same
numbers work for the small sampled frames and the full size ones.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from app.domain.safe_area import SafeArea
from app.domain.style_layout import Font, FontMetrics, TextBlock, clean_text, fit_block

WIDTH = 1080
HEIGHT = 1920
MAX_BYTES = 2_000_000
MAX_TEXT_LENGTH = 60
MAX_WORDS = 5
MAX_CANDIDATES = 4
_WANTED_CANDIDATES = 3

# The first and last second are skipped: they are often a cut, a fade or a half finished word.
_EDGE_SECONDS = 1.0
_DARK = 45.0
_BURNT = 225.0
# A frame this much softer than the sharp frames of its clip counts as blurred.
_BLURRY_SHARE = 0.35
# A face this wide (share of the picture) is as readable as a thumbnail face needs to be.
_GOOD_FACE_WIDTH = 0.35

# Text sizes (pixels of the 1080 wide picture).
_BIG_SIZE = 184.0
_BOXED_SIZE = 140.0
_MIN_SIZE = 64.0
BOX_PADDING = 40
# Room between the face and the text, and the smallest space worth putting text in.
_FACE_GAP = 40
_GOOD_ZONE = 260
_SMALL_ZONE = 150
# Without a face (or without room) the text uses this share of the safe height.
_PLAIN_ZONE_SHARE = 0.4
# Latin lines sit closer together than the font's own line box (share of the text size).
_LATIN_LINE_PITCH = 1.15
# A face in a blurred background measures far below this sharpness.
_BLURRED_FACE = 15.0
# Other faces at least this wide (share of the biggest one) must stay clear of the text too.
_COMPANION_SHARE = 0.5
# The detector's box runs from the eyebrows to the chin; hair and forehead are added on top.
_FOREHEAD = 0.3
# "Face zoom": the face is enlarged towards this width and lifted to this height.
_ZOOM_FACE_WIDTH = 0.55
_ZOOM_FACE_Y = 0.38
_MAX_ZOOM = 1.8
_PLAIN_ZOOM = 1.15

# Words that never carry a headline, and must not end a shortened one.
_SMALL_WORD_LIST = """
a an and are as at be but by for from had has have he her his i if in is it its me my not of on one
or our she so than that the their them then there they this to up was we were what when who why
will with you your
اور یا کا کی کے کو میں سے پر تو کہ یہ وہ ہے ہیں تھا تھی نے بھی ایک
और या का की के को में से पर तो कि यह वह है हैं था थी ने भी एक
"""
_SMALL_WORDS = frozenset(_SMALL_WORD_LIST.split())
# Where a long title can be cut: separators and the ends of sentences (en and em dash too).
_TITLE_BREAKS = ("|", " - ", " \u2013 ", " \u2014 ", ": ", ". ", "? ", "! ")
# Punctuation that must not end a headline (with the Urdu full stop and the Hindi danda).
_TRAILING = " .,;:-|\u2013\u2014\u06d4\u060c\u0964"


class ThumbnailTemplate(StrEnum):
    """The looks of a thumbnail."""

    BIG_TOP = "big_top"
    BIG_BOTTOM = "big_bottom"
    BOXED = "boxed"
    FACE_ZOOM = "face_zoom"


class ThumbnailErrorCode(StrEnum):
    """Why a thumbnail cannot be made or shown. The frontend maps each code to a message."""

    NOT_MADE = "thumbnail_not_made"
    FRAMES_FAILED = "thumbnail_frames_failed"
    RENDER_FAILED = "thumbnail_render_failed"
    CLIP_MISSING = "thumbnail_clip_missing"
    INVALID = "thumbnail_invalid"


class ThumbnailError(Exception):
    """A thumbnail problem with a stable code and a technical detail."""

    def __init__(self, code: ThumbnailErrorCode, detail: str = "") -> None:
        """Store the code and the detail."""
        super().__init__(detail or code.value)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class Region:
    """A rectangle in fractions of the picture."""

    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class FrameStats:
    """What was measured in one sampled frame. `time` is seconds from the start of the clip."""

    time: float
    sharpness: float
    brightness: float
    face: Region | None = None
    # 0 (blank) .. 1 (laughing, surprised, talking with an open mouth).
    expression: float = 0.0
    eyes_closed: float = 0.0


@dataclass(frozen=True, slots=True)
class Candidate:
    """A frame offered to the person."""

    time: float
    face: Region | None
    score: float


@dataclass(frozen=True, slots=True)
class Design:
    """What the person chose. A blank `text` means the default, `highlight` `None` means auto."""

    frame: int = 0
    template: ThumbnailTemplate = ThumbnailTemplate.BIG_BOTTOM
    text: str = ""
    highlight: int | None = None


@dataclass(frozen=True, slots=True)
class ThumbnailRecord:
    """The thumbnail of one clip as it is stored."""

    clip_id: str
    frames: tuple[Candidate, ...] = ()
    design: Design = Design()
    default_text: str = ""
    path: str | None = None
    # Goes up with every new picture, so the browser never shows an old one.
    version: int = 0
    # A `ThumbnailErrorCode` of the last attempt, or `None`.
    error: str | None = None

    @property
    def text(self) -> str:
        """The words on the picture."""
        return clean_text(self.design.text) or self.default_text


@dataclass(frozen=True, slots=True)
class TextLayout:
    """Where the words go, in pixels of the 1080x1920 picture."""

    block: TextBlock
    top: int
    # The box behind the text (left, top, width, height), for the boxed look.
    box: tuple[int, int, int, int] | None = None


def validate_design(design: Design, frame_count: int) -> None:
    """Refuse a choice that does not exist.

    Raises:
        ThumbnailError: `INVALID`.
    """
    if not 0 <= design.frame < max(frame_count, 1):
        raise ThumbnailError(ThumbnailErrorCode.INVALID, f"frame={design.frame}")
    if len(design.text) > MAX_TEXT_LENGTH:
        raise ThumbnailError(ThumbnailErrorCode.INVALID, f"length={len(design.text)}")


# -- words --------------------------------------------------------------------------------


def _plain_word(word: str) -> str:
    """A word without punctuation, in lower case, for comparing."""
    return "".join(c for c in word if unicodedata.category(c)[0] in "LMN").casefold()


def shorten(text: str) -> str:
    """At most `MAX_WORDS` words of a title or hook line that still read as a headline."""
    plain = "".join(c for c in text if unicodedata.category(c) not in ("So", "Cs") and c != "#")
    # "@name" mentions are addresses, not headline words.
    cleaned = " ".join(word for word in clean_text(plain).split() if not word.startswith("@"))
    words = cleaned.split()
    if len(words) > MAX_WORDS:
        for mark in _TITLE_BREAKS:
            head = cleaned.split(mark)[0].split()
            if 2 <= len(head) <= MAX_WORDS:
                words = head
                break
        else:
            words = words[:MAX_WORDS]
        while len(words) > 2 and _plain_word(words[-1]) in _SMALL_WORDS | {""}:
            words.pop()
    # A separator can be left hanging where a mention or an emoji was.
    while words and not _plain_word(words[-1]):
        words.pop()
    return " ".join(words).rstrip(_TRAILING)[:MAX_TEXT_LENGTH]


def default_text(hook_line: str, style_hook: str, title: str) -> str:
    """The AI hook line of a moment, else the Hook text of the style, else the title."""
    for text in (hook_line, style_hook, title):
        short = shorten(text)
        if short:
            return short
    return ""


def key_word(words: Sequence[str]) -> int | None:
    """The word to color: a number, else the longest word that says something."""
    if not words:
        return None
    plain = [_plain_word(word) for word in words]
    meaningful = [i for i, word in enumerate(plain) if word and word not in _SMALL_WORDS]
    numbers = [i for i in meaningful if any(c.isdigit() for c in plain[i])]
    pool = numbers or meaningful or range(len(words))
    return max(pool, key=lambda i: len(plain[i]))


def highlighted_rows(
    lines: Sequence[str], words: Sequence[str], chosen: int | None
) -> list[list[tuple[str, bool]]]:
    """Each wrapped line as `(piece, colored)`; a word split over two lines stays colored."""
    index = 0
    left = len(words[0]) if words else 0
    rows: list[list[tuple[str, bool]]] = []
    for line in lines:
        row: list[tuple[str, bool]] = []
        for piece in line.split(" "):
            row.append((piece, index == chosen))
            left -= len(piece)
            if left <= 0 and index + 1 < len(words):
                index += 1
                left = len(words[index])
        rows.append(row)
    return rows


# -- frames -------------------------------------------------------------------------------


def _usable(stats: Sequence[FrameStats], length: float) -> list[FrameStats]:
    """The frames away from the first and last second (all of them for a very short clip)."""
    inside = [s for s in stats if _EDGE_SECONDS <= s.time <= length - _EDGE_SECONDS]
    return inside or list(stats)


def _sharp_level(values: list[float]) -> float:
    """What a sharp frame of this clip measures (the 90th percentile)."""
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * (len(ordered) - 1))] if ordered else 0.0


def score_frames(stats: Sequence[FrameStats]) -> list[float]:
    """How good each frame is as a thumbnail.

    Sharpness is compared inside the clip (there is no absolute number for "sharp"), and frames
    with a face are compared by the sharpness of the face, the others by that of the picture.
    """
    levels = {
        has_face: _sharp_level([s.sharpness for s in stats if (s.face is not None) is has_face])
        for has_face in (True, False)
    }
    scores = []
    for frame in stats:
        level = levels[frame.face is not None]
        sharp = min(frame.sharpness / level, 1.0) if level > 0 else 0.0
        score = 0.4 * sharp
        if sharp < _BLURRY_SHARE:
            score -= 0.5
        if frame.brightness < _DARK:
            score -= 0.6
        elif frame.brightness > _BURNT:
            score -= 0.3
        face = frame.face
        if face is not None:
            score += 0.25 + 0.2 * min(face.width / _GOOD_FACE_WIDTH, 1.0)
            score += 0.25 * frame.expression - 0.35 * frame.eyes_closed
            if face.x <= 0.01 or face.x + face.width >= 0.99 or face.y <= 0.01:
                score -= 0.1
        scores.append(score)
    return scores


def pick_frames(stats: Sequence[FrameStats], length: float) -> tuple[Candidate, ...]:
    """Up to four good frames, best first, far enough apart to look different."""
    usable = _usable(stats, length)
    ranked = sorted(zip(score_frames(usable), usable, strict=True), key=lambda pair: -pair[0])
    gap = max(1.5, (length - 2 * _EDGE_SECONDS) / 8)
    while True:
        chosen: list[tuple[float, FrameStats]] = []
        for score, frame in ranked:
            if len(chosen) < MAX_CANDIDATES and all(
                abs(frame.time - other.time) >= gap for _, other in chosen
            ):
                chosen.append((score, frame))
        if len(chosen) >= min(_WANTED_CANDIDATES, len(ranked)) or gap < 0.5:
            break
        gap /= 2
    return tuple(Candidate(f.time, f.face, round(score, 3)) for score, f in chosen)


def faces_to_avoid(faces: Sequence[tuple[Region, float]]) -> Region | None:
    """One area around the real faces of a picture, from `(face, sharpness)` pairs.

    Faces of the blurred background are ignored, and so are faces much smaller than the main one.
    """
    sharp = [face for face, sharpness in faces if sharpness >= _BLURRED_FACE]
    if not sharp:
        return None
    biggest = max(face.width for face in sharp)
    main = [face for face in sharp if face.width >= biggest * _COMPANION_SHARE]
    left, top = min(f.x for f in main), min(f.y for f in main)
    right = max(f.x + f.width for f in main)
    bottom = max(f.y + f.height for f in main)
    return Region(left, top, right - left, bottom - top)


# -- layout -------------------------------------------------------------------------------


def zoom_window(face: Region | None) -> Region:
    """The part of the frame "Face zoom" enlarges to the whole picture."""
    if face is None:
        size = 1 / _PLAIN_ZOOM
        return Region((1 - size) / 2, (1 - size) / 2, size, size)
    zoom = min(max(_ZOOM_FACE_WIDTH / face.width, 1.0), _MAX_ZOOM)
    size = 1 / zoom
    x = face.x + face.width / 2 - size / 2
    y = face.y + face.height / 2 - _ZOOM_FACE_Y * size
    return Region(min(max(x, 0.0), 1 - size), min(max(y, 0.0), 1 - size), size, size)


def inside(face: Region, window: Region) -> Region:
    """Where a face lies after `window` was enlarged to the whole picture."""
    return Region(
        (face.x - window.x) / window.width,
        (face.y - window.y) / window.height,
        face.width / window.width,
        face.height / window.height,
    )


def head_pixels(face: Region) -> tuple[int, int]:
    """Top and bottom of the head in pixels, hair included."""
    top = (face.y - face.height * _FOREHEAD) * HEIGHT
    return max(0, round(top)), min(HEIGHT, round((face.y + face.height) * HEIGHT))


def text_zone(template: ThumbnailTemplate, face: Region | None) -> tuple[int, int, bool]:
    """Where text may go: `(top, bottom, stick_to_top)`, inside the safe area and off the face.

    The template says which side it prefers; the other side is taken when the face is in the way.
    """
    safe = SafeArea.of(WIDTH, HEIGHT, is_vertical=True)
    plain = int(safe.height * _PLAIN_ZONE_SHARE)
    wants_top = template is ThumbnailTemplate.BIG_TOP
    fallback = (
        (safe.top, safe.top + plain, True)
        if wants_top
        else (safe.bottom - plain, safe.bottom, False)
    )
    if face is None:
        return fallback
    head_top, head_bottom = head_pixels(face)
    above = (safe.top, min(head_top - _FACE_GAP, safe.bottom), True)
    below = (max(head_bottom + _FACE_GAP, safe.top), safe.bottom, False)
    if template is ThumbnailTemplate.BOXED:
        wants_top = above[1] - above[0] > below[1] - below[0]
    ordered = (above, below) if wants_top else (below, above)
    for zone in ordered:
        if zone[1] - zone[0] >= _GOOD_ZONE:
            return zone
    largest = max(ordered, key=lambda zone: zone[1] - zone[0])
    return largest if largest[1] - largest[0] >= _SMALL_ZONE else fallback


def layout_text(
    text: str, template: ThumbnailTemplate, face: Region | None, metrics: FontMetrics
) -> TextLayout:
    """Wrap and size the words to the free space. `face` is in the final (zoomed) picture."""
    safe = SafeArea.of(WIDTH, HEIGHT, is_vertical=True)
    top, bottom, stick_to_top = text_zone(template, face)
    boxed = template is ThumbnailTemplate.BOXED
    padding = BOX_PADDING if boxed else 0
    height = min(bottom - top, int(safe.height * _PLAIN_ZONE_SHARE) + 2 * padding)
    # Capitals read better on a phone; Urdu and Hindi letters have none, so they stay as they are.
    block = fit_block(
        clean_text(text).upper(),
        Font.ANTON,
        safe.width - 2 * padding,
        height - 2 * padding,
        _BOXED_SIZE if boxed else _BIG_SIZE,
        _MIN_SIZE,
        metrics,
    )
    if block.font is Font.ANTON:
        block = replace(
            block, line_height=min(block.line_height, int(block.size * _LATIN_LINE_PITCH))
        )
    # The last row still needs its whole line box.
    block_height = (
        block.height - block.line_height + math.ceil(metrics.line_height(block.font, block.size))
    )
    block_top = top + padding if stick_to_top else bottom - padding - block_height
    if not boxed:
        return TextLayout(block, block_top)
    widest = max(metrics.width(block.font, line, block.size) for line in block.lines)
    width = min(math.ceil(widest) + 2 * padding, safe.width)
    box = ((WIDTH - width) // 2, block_top - padding, width, block_height + 2 * padding)
    return TextLayout(block, block_top, box)


def with_error(record: ThumbnailRecord, code: ThumbnailErrorCode) -> ThumbnailRecord:
    """The record after a failed attempt; what was made before stays."""
    return replace(record, error=code.value)
