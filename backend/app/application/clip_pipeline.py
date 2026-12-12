"""The steps one clip goes through.

A step is any object with a `step` name, an `applies` check and a `run`. `ClipPipeline` runs the
applicable steps in order. The style and the captions are not steps of their own: `RenderClip`
hands them to FFmpeg, so a styled clip is encoded only once. Nothing is transcribed here: the job
carries the lines the person saw in the caption editor.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

from app.application.cold_open_request import with_cold_open
from app.application.job_ports import (
    CancelToken,
    ClipRenderer,
    ColdOpen,
    JobFolders,
    MediaDownloader,
    ProgressCallback,
    RenderRequest,
    StepFailedError,
    SubjectFinder,
)
from app.application.source_ports import MediaFileInfo, MediaProbe
from app.domain.clip_naming import file_name
from app.domain.clip_settings import OutputMode, whole_seconds
from app.domain.crop_path import CropPath, plan_crop_path
from app.domain.download_plan import padded_range
from app.domain.job import ClipJob, Job, JobStep
from app.domain.part_numbering import PartNumbering
from app.domain.source import SourceError
from app.domain.srt import write_srt
from app.domain.style_timeline import StyleTimeline
from app.domain.vertical_framing import crop_window_fraction, position_to_offset

# A video may end this much before the clip does (rounded durations) before it counts as cut off.
_SHORT_TOLERANCE_SECONDS = 3.0


@dataclass(slots=True)
class ClipContext:
    """What the steps of one clip share."""

    job: Job
    clip: ClipJob
    folders: JobFolders
    # The whole video when it is already on this PC (local file, kept download, up-front download).
    full_media: Path | None
    input_path: Path | None = None
    start_offset: float = 0.0
    size: tuple[int, int] = (0, 0)
    has_audio: bool = True
    frame_rate: float | None = None
    crop_path: CropPath | None = None
    temp_files: list[Path] = field(default_factory=list)
    output_path: Path | None = None
    # How the clip itself was framed (without a cold open), for the thumbnail's frames.
    request: RenderRequest | None = None


class ClipStep(Protocol):
    """One step of the pipeline."""

    step: JobStep

    def applies(self, context: ClipContext) -> bool:
        """True when this clip needs the step."""

    def run(self, context: ClipContext, progress: ProgressCallback, cancel: CancelToken) -> None:
        """Do the work, reporting how far it is.

        Raises:
            StepFailedError: when the clip cannot be made.
            Cancelled: when the job was cancelled.
        """


class AcquireMedia:
    """Gets the pictures of the clip: reads a file in place or downloads only the clip's section."""

    step = JobStep.DOWNLOADING

    def __init__(self, downloader: MediaDownloader, probe: MediaProbe) -> None:
        """Wire yt-dlp and ffprobe."""
        self._downloader = downloader
        self._probe = probe

    def applies(self, context: ClipContext) -> bool:
        """Every clip needs its media."""
        return True

    def run(self, context: ClipContext, progress: ProgressCallback, cancel: CancelToken) -> None:
        """Point the context at the media and measure its picture size."""
        clip = context.clip.clip
        if context.full_media is not None:
            if not context.full_media.is_file():
                raise StepFailedError("file_missing", str(context.full_media))
            context.input_path = context.full_media
            context.start_offset = float(clip.start)
        else:
            url = context.job.source.url
            if not url:
                raise StepFailedError("unavailable", "The source has no link.")
            total = whole_seconds(context.job.source.duration_seconds or 0)
            section = padded_range(clip, total)
            stem = context.folders.temp / f"{context.job.id}_clip{context.clip.position}"
            path = self._downloader.download_section(url, section, stem, progress, cancel)
            context.temp_files.append(path)
            context.input_path = path
            # The section starts exactly at `section[0]` (yt-dlp cuts at the requested time).
            context.start_offset = float(clip.start - section[0])
        info = self._inspect(context.input_path)
        needed = context.start_offset + clip.length
        # A connection lost halfway can leave a download that ends too early, sometimes before its
        # first picture. A file from this PC with an unknown length (zero) is given a chance.
        fresh = context.full_media is None
        if info.duration_seconds < needed - _SHORT_TOLERANCE_SECONDS and (
            fresh or info.duration_seconds > 0
        ):
            detail = f"{info.duration_seconds:.1f} s of {needed:.1f} s: {context.input_path}"
            raise StepFailedError("video_too_short", detail)
        if not info.has_video or not info.width or not info.height:
            raise StepFailedError("no_video", str(context.input_path))
        context.size = (info.width, info.height)
        context.has_audio, context.frame_rate = info.has_audio, info.frame_rate
        progress(1.0)

    def _inspect(self, path: Path) -> MediaFileInfo:
        """Look inside the media.

        Raises:
            StepFailedError: `no_video` when it cannot be read at all.
        """
        try:
            return self._probe.probe(str(path))
        except SourceError as error:
            raise StepFailedError("no_video", error.detail) from error


class FindSpeaker:
    """For "Follow the person": finds the speaker over time and plans a calm camera path."""

    step = JobStep.FINDING_SPEAKER

    def __init__(self, finder: SubjectFinder) -> None:
        """Wire the face finder."""
        self._finder = finder

    def applies(self, context: ClipContext) -> bool:
        """Only the Follow the person mode needs it."""
        return context.job.settings.output_mode is OutputMode.FOLLOW_PERSON

    def run(self, context: ClipContext, progress: ProgressCallback, cancel: CancelToken) -> None:
        """No face at all leaves `crop_path` empty, which means a plain centre crop."""
        assert context.input_path is not None
        clip = context.clip.clip
        samples = self._finder.find(
            context.input_path,
            context.start_offset,
            float(clip.length),
            context.size,
            progress,
            cancel,
        )
        window = crop_window_fraction(*context.size)
        offset = position_to_offset(context.job.settings.crop_position)
        context.crop_path = plan_crop_path(samples, window, offset)
        progress(1.0)


class RenderClip:
    """Cuts, frames and styles the clip with FFmpeg, then moves the finished file into place."""

    step = JobStep.CREATING

    def __init__(self, renderer: ClipRenderer) -> None:
        """Wire FFmpeg."""
        self._renderer = renderer

    def applies(self, context: ClipContext) -> bool:
        """Every clip is rendered."""
        return True

    def run(self, context: ClipContext, progress: ProgressCallback, cancel: CancelToken) -> None:
        """Write to `<name>.part` first so a crash never leaves a half clip with a real name."""
        assert context.input_path is not None
        settings = context.job.settings
        context.folders.output.mkdir(parents=True, exist_ok=True)
        final = unique_path(
            context.folders.output,
            file_name(context.job.source.title, context.clip.position, strip_extension=False),
        )
        part = final.with_name(final.name + ".part")
        context.temp_files.append(part)
        style = context.job.style
        if context.clip.hook_text:
            style = replace(style, intro_text=context.clip.hook_text)
        request = RenderRequest(
            input_path=context.input_path,
            output_path=part,
            start_offset=context.start_offset,
            length=float(context.clip.clip.length),
            mode=settings.output_mode,
            source_width=context.size[0],
            source_height=context.size[1],
            crop_path=context.crop_path,
            position_offset=position_to_offset(settings.crop_position),
            style=style,
            # Positions never change, so a retried clip keeps its part number.
            numbering=PartNumbering.of(context.clip.position, len(context.job.clips)),
            has_audio=context.has_audio,
            frame_rate=context.frame_rate,
            captions=context.clip.captions if style.captions.is_on else (),
        )
        context.request = request
        opening = context.clip.cold_open
        if opening is not None:
            offset = opening.start - context.clip.clip.start
            request = with_cold_open(
                request,
                ColdOpen(context.input_path, context.start_offset + offset, opening.length),
                round(offset * 1000),
            )
        self._renderer.render(request, progress, cancel)
        os.replace(part, final)
        context.output_path = final
        _save_subtitles(request, final)
        progress(1.0)


def subtitle_path(clip: Path) -> Path:
    """The subtitle file that belongs to a clip: the same name with `.srt`."""
    return clip.with_suffix(".srt")


def _save_subtitles(request: RenderRequest, clip: Path) -> None:
    """Write the `.srt` next to the clip when the person asked for one and the clip has lines.

    Times are shifted by an intro card, so the file matches the saved video.

    Raises:
        StepFailedError: `subtitle_failed` when the file cannot be written.
    """
    if not request.style.captions.save_subtitle_file or not request.captions:
        return
    timeline = StyleTimeline.of(request.style, round(request.length * 1000))
    try:
        subtitle_path(clip).write_text(
            write_srt(request.captions, timeline.intro_card_ms), encoding="utf-8"
        )
    except OSError as error:
        raise StepFailedError("subtitle_failed", str(error)) from error


def unique_path(folder: Path, name: str) -> Path:
    """`folder/name`, or `name (2)`, `name (3)` ... when that file already exists.

    Running the same video twice must not overwrite the clips of the first run.
    """
    candidate = folder / name
    stem, suffix = candidate.stem, candidate.suffix
    number = 2
    while candidate.exists():
        candidate = folder / f"{stem} ({number}){suffix}"
        number += 1
    return candidate


class ClipPipeline:
    """Runs the steps of one clip in order, skipping those that do not apply."""

    def __init__(self, steps: list[ClipStep]) -> None:
        """Keep the ordered steps."""
        self.steps = steps

    def steps_for(self, context: ClipContext) -> list[ClipStep]:
        """The steps this clip needs."""
        return [step for step in self.steps if step.applies(context)]
