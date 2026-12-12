"""Request and response shapes of "Find moments"."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.application.moment_use_cases import MomentsView
from app.domain.caption_settings import CaptionLanguage, CaptionQuality
from app.domain.moments import Moment, MomentCategory
from app.domain.sentences import Sentence

# Longer than any hook that is kept; only stops absurd requests.
_MAX_HOOK_INPUT = 200
_MAX_IDS = 100


class MomentModel(BaseModel):
    """One found moment; times are milliseconds from the start of the video."""

    id: str
    first: int
    last: int
    start_ms: int
    end_ms: int
    category: MomentCategory
    score: int
    title: str
    hook: str
    first_words: str
    selected: bool
    has_cold_open: bool
    # Listed only because nothing reached the score limit.
    lower_confidence: bool

    @classmethod
    def from_domain(cls, moment: Moment) -> MomentModel:
        """Convert the domain object into its API shape."""
        return cls(
            id=moment.id,
            first=moment.first,
            last=moment.last,
            start_ms=moment.start_ms,
            end_ms=moment.end_ms,
            category=moment.category,
            score=moment.score,
            title=moment.title,
            hook=moment.hook,
            first_words=moment.first_words,
            selected=moment.selected,
            has_cold_open=moment.cold_open is not None,
            lower_confidence=moment.lower_confidence,
        )


class MomentProgressModel(BaseModel):
    """How far a running search is."""

    stage: str
    percent: float


class DownloadModel(BaseModel):
    """Something that is downloaded before the first search."""

    name: str
    size_bytes: int


class MomentsResponse(BaseModel):
    """Everything the Find moments screen shows (also the payload of its event stream)."""

    # `null` while this video was never searched.
    status: str | None
    error: str | None
    progress: MomentProgressModel | None
    revision: int
    language: CaptionLanguage
    quality: CaptionQuality
    spoken: str | None
    moments: list[MomentModel]
    estimate_seconds: int
    downloads: list[DownloadModel]
    on_card: bool
    show_more: bool

    @classmethod
    def from_domain(cls, view: MomentsView) -> MomentsResponse:
        """Convert the application object into its API shape."""
        progress = view.progress
        return cls(
            status=view.status.value if view.status else None,
            error=view.error,
            progress=None
            if progress is None
            else MomentProgressModel(stage=progress.stage.value, percent=progress.percent),
            revision=view.revision,
            language=view.language,
            quality=view.quality,
            spoken=view.spoken,
            moments=[MomentModel.from_domain(moment) for moment in view.moments],
            estimate_seconds=view.estimate_seconds,
            downloads=[DownloadModel(name=d.name, size_bytes=d.size) for d in view.downloads],
            on_card=view.on_card,
            show_more=view.show_more,
        )


class FindMomentsBody(BaseModel):
    """Body of `POST /api/moments/find`."""

    language: CaptionLanguage
    quality: CaptionQuality
    # The person agreed to download the missing models.
    allow_download: bool = False
    # "Search again": ignore the kept result and ask the model for another variation.
    fresh: bool = False


class ShowMoreBody(BaseModel):
    """Body of `PUT /api/moments/show-more`."""

    enabled: bool


class MomentEditBody(BaseModel):
    """Body of `PATCH /api/moments/{id}`; only what is present changes."""

    selected: bool | None = None
    first: int | None = None
    last: int | None = None
    hook: str | None = Field(default=None, max_length=_MAX_HOOK_INPUT)


class SelectMomentsBody(BaseModel):
    """Body of `POST /api/moments/select`; `ids` of `null` means every moment."""

    ids: list[str] | None = Field(default=None, max_length=_MAX_IDS)
    selected: bool


class SentenceModel(BaseModel):
    """A sentence of the searched video."""

    index: int
    start_ms: int
    end_ms: int
    text: str


class SentencesResponse(BaseModel):
    """Where moments may start and end."""

    sentences: list[SentenceModel]

    @classmethod
    def from_domain(cls, sentences: list[Sentence]) -> SentencesResponse:
        """Convert the domain objects into their API shape."""
        return cls(
            sentences=[
                SentenceModel(index=s.index, start_ms=s.start_ms, end_ms=s.end_ms, text=s.text)
                for s in sentences
            ]
        )
