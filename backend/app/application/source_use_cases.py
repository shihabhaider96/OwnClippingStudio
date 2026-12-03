"""Use cases of the Source step: read a link, register a file, get/clear/update."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.application.source_ports import (
    MediaProbe,
    MetadataReader,
    SourceRepository,
    YtDlpUpdater,
)
from app.domain.source import (
    Source,
    SourceError,
    SourceErrorCode,
    SourceKind,
    normalize_link,
    source_from_info,
)


class ReadLinkMetadata:
    """Read title, channel, duration, thumbnail and live state of a link. Downloads nothing."""

    def __init__(self, reader: MetadataReader, repository: SourceRepository) -> None:
        """Wire the metadata reader and the session store."""
        self._reader = reader
        self._repository = repository

    def execute(self, text: str) -> Source:
        """Validate the pasted text, read its metadata and make it the current source.

        Raises:
            SourceError: for an invalid link or any problem the reader reports.
        """
        url = normalize_link(text)
        info = self._reader.read(url)
        source = source_from_info(uuid.uuid4().hex, url, info)
        self._repository.save(source)
        return source


class RegisterLocalFile:
    """Use a video file from this PC. The file is never copied."""

    def __init__(self, probe: MediaProbe, repository: SourceRepository) -> None:
        """Wire the file probe and the session store."""
        self._probe = probe
        self._repository = repository

    def execute(self, path_text: str) -> Source:
        """Check the file exists and holds a video, then make it the current source.

        Raises:
            SourceError: `FILE_NOT_FOUND` or `NOT_A_VIDEO`.
        """
        path = Path(path_text.strip().strip('"'))
        if not path.is_file():
            raise SourceError(SourceErrorCode.FILE_NOT_FOUND, str(path))
        info = self._probe.probe(str(path))
        if not info.has_video or info.duration_seconds <= 0:
            raise SourceError(SourceErrorCode.NOT_A_VIDEO, str(path))
        source = Source(
            id=uuid.uuid4().hex,
            kind=SourceKind.FILE,
            title=path.stem,
            duration_seconds=info.duration_seconds,
            file_path=str(path),
            width=info.width,
            height=info.height,
        )
        self._repository.save(source)
        return source


class GetCurrentSource:
    """Return the source kept by the session (survives a page reload and a restart)."""

    def __init__(self, repository: SourceRepository) -> None:
        """Wire the session store."""
        self._repository = repository

    def execute(self) -> Source | None:
        """Return the current source or `None`."""
        return self._repository.current()


class ClearSource:
    """Forget the chosen source so the person can start with another video."""

    def __init__(self, repository: SourceRepository) -> None:
        """Wire the session store."""
        self._repository = repository

    def execute(self) -> None:
        """Delete the current source."""
        self._repository.clear()


class UpdateYtDlp:
    """Update yt-dlp, the usual fix when a site changed and reading links stopped working."""

    def __init__(self, updater: YtDlpUpdater) -> None:
        """Wire the updater."""
        self._updater = updater

    def execute(self) -> str:
        """Run the update and return the installed version."""
        return self._updater.update()
