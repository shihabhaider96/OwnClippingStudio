"""First half of a search: the sound of the whole video becomes a saved transcript.

Only the sound is downloaded. It is transcribed in pieces of about ten minutes, cut where it is
quiet, and every finished piece is saved, so a restart continues where it stopped.
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from app.application.caption_ports import AudioExtractor
from app.application.job_ports import CancelToken, JobFolders, StepFailedError
from app.application.job_runner import find_cached
from app.application.moment_ports import (
    AudioDownloader,
    Listener,
    ListeningSession,
    Recordings,
    TranscriptRepository,
)
from app.application.source_ports import MediaProbe
from app.domain.captions import CaptionWord
from app.domain.download_plan import cache_key
from app.domain.moment_job import MomentStage, Transcript
from app.domain.moment_signals import (
    LANGUAGE_SAMPLE_SECONDS,
    language_sample_offsets,
    quietest_cut,
    vote_language,
)
from app.domain.sentences import tidy_words
from app.domain.source import Source, SourceKind

# Length of one piece, and how far from that a quieter place is looked for.
PIECE_SECONDS = 600
_CUT_RADIUS_SECONDS = 15
_LEVELS_PER_SECOND = 10
# A last piece shorter than this is joined to the one before it.
_SHORTEST_PIECE_SECONDS = 60
# Share of each stage's progress, for the sound: download against conversion.
_DOWNLOAD_SHARE = 0.8

# Reports a stage and how far it is (0..1).
StageReport = Callable[[MomentStage, float], None]


def piece_cuts(levels: list[float], duration: float) -> tuple[float, ...]:
    """Where each piece of a recording ends, in seconds; the last one ends with the video."""
    cuts: list[float] = []
    at = 0.0
    while duration - at > PIECE_SECONDS + _SHORTEST_PIECE_SECONDS:
        target = round((at + PIECE_SECONDS) * _LEVELS_PER_SECOND)
        index = quietest_cut(levels, target, _CUT_RADIUS_SECONDS * _LEVELS_PER_SECOND)
        at = index / _LEVELS_PER_SECOND
        cuts.append(at)
    return (*cuts, duration)


def video_folder(folders: JobFolders, video: str) -> Path:
    """Where the sound of one video lives while it is searched."""
    return folders.moments / hashlib.sha256(video.encode()).hexdigest()[:16]


@dataclass(slots=True)
class Listening:
    """Makes the transcript of a video."""

    transcripts: TranscriptRepository
    downloader: AudioDownloader
    probe: MediaProbe
    audio: AudioExtractor
    recordings: Recordings
    listener: Listener
    folders: JobFolders

    def run(
        self,
        source: Source,
        transcript: Transcript,
        speech_model: Path,
        sound_model: Path,
        report: StageReport,
        cancel: CancelToken,
    ) -> Transcript:
        """Finish the transcript, saving after every piece.

        Raises:
            StepFailedError: a download, audio or speech code, or `no_speech`.
            Cancelled: when stopped.
        """
        if not transcript.is_complete:
            folder = video_folder(self.folders, transcript.key.video)
            folder.mkdir(parents=True, exist_ok=True)
            recording = self._recording(source, folder, report, cancel)
            duration = float(source.duration_seconds or 0)
            if not transcript.cuts:
                levels = self.recordings.levels(recording, cancel)
                transcript = replace(transcript, cuts=piece_cuts(levels, duration))
                self.transcripts.save(transcript)
            transcript = self._transcribe(
                transcript, recording, speech_model, sound_model, report, cancel
            )
            shutil.rmtree(folder, ignore_errors=True)
        if not transcript.words:
            raise StepFailedError("no_speech", "No spoken words were found.")
        return transcript

    def _recording(
        self, source: Source, folder: Path, report: StageReport, cancel: CancelToken
    ) -> Path:
        """The whole sound as a 16 kHz WAV file; made once."""
        recording = folder / "sound.wav"
        if recording.is_file():
            return recording
        report(MomentStage.GETTING_AUDIO, 0.0)
        media = self._media(source, folder, report, cancel)
        if not self.probe.probe(str(media)).has_audio:
            raise StepFailedError("no_speech", "The video has no sound.")
        partial = folder / "sound.part.wav"
        self.audio.extract(media, 0.0, float(source.duration_seconds or 0), partial, cancel)
        partial.replace(recording)
        report(MomentStage.GETTING_AUDIO, 1.0)
        return recording

    def _media(
        self, source: Source, folder: Path, report: StageReport, cancel: CancelToken
    ) -> Path:
        """The file to take the sound from: the local file, a kept download, or a new download."""
        if source.kind is SourceKind.FILE and source.file_path:
            return Path(source.file_path)
        if not source.url:
            raise StepFailedError("unavailable", "The source has no link.")
        cached = find_cached(self.folders.cache, cache_key(source.youtube_video_id, source.url))
        if cached is not None:
            return cached

        def downloading(done: float | None) -> None:
            """The download is most of getting the sound."""
            report(MomentStage.GETTING_AUDIO, (done or 0.0) * _DOWNLOAD_SHARE)

        return self.downloader.download_audio(source.url, folder / "download", downloading, cancel)

    def _transcribe(
        self,
        transcript: Transcript,
        recording: Path,
        speech_model: Path,
        sound_model: Path,
        report: StageReport,
        cancel: CancelToken,
    ) -> Transcript:
        """Guess the language when needed, then transcribe the missing pieces."""
        duration = transcript.cuts[-1]
        piece = recording.with_name("piece.wav")
        starts = (0.0, *transcript.cuts[:-1])
        report(MomentStage.LISTENING, starts[transcript.pieces_done] / duration)
        with self.listener.listen(speech_model) as speech:
            if transcript.spoken is None:
                spoken = transcript.key.language.code or self._guess(
                    speech, recording, piece, duration, cancel
                )
                transcript = replace(transcript, spoken=spoken)
                self.transcripts.save(transcript)
            for number in range(transcript.pieces_done, len(transcript.cuts)):
                cancel.raise_if_cancelled()
                start, end = starts[number], transcript.cuts[number]
                self.recordings.cut(recording, start, end, piece)

                def within(done: float | None, start: float = start, end: float = end) -> None:
                    """Progress through the whole recording."""
                    at = start + (end - start) * (done or 0.0)
                    report(MomentStage.LISTENING, at / duration)

                assert transcript.spoken is not None
                words = speech.transcribe(piece, transcript.spoken, within, cancel)
                offset = round(start * 1000)
                moved = [CaptionWord(w.text, w.start_ms + offset, w.end_ms + offset) for w in words]
                sound = self.recordings.listen(piece, sound_model, cancel)
                transcript = replace(
                    transcript,
                    words=tuple(tidy_words([*transcript.words, *moved])),
                    sound=(*transcript.sound, *sound),
                    pieces_done=number + 1,
                )
                self.transcripts.save(transcript)
                within(1.0)
        return transcript

    def _guess(
        self,
        speech: ListeningSession,
        recording: Path,
        piece: Path,
        duration: float,
        cancel: CancelToken,
    ) -> str:
        """The language most places of the video are spoken in (English when nothing is heard)."""
        samples = []
        for offset in language_sample_offsets(duration):
            cancel.raise_if_cancelled()
            self.recordings.cut(
                recording, offset, min(duration, offset + LANGUAGE_SAMPLE_SECONDS), piece
            )
            samples.append(speech.detect(piece, cancel))
        return vote_language(samples) or "en"
