"""Puts a cold open in front of a clip that is about to be rendered."""

from __future__ import annotations

from dataclasses import replace

from app.application.job_ports import ColdOpen, RenderRequest
from app.domain.cold_open import lines_with_cold_open, path_with_cold_open


def with_cold_open(request: RenderRequest, opening: ColdOpen, offset_ms: int) -> RenderRequest:
    """The request for a clip that first plays `opening`.

    `offset_ms` is where the opening lies inside the clip. The length, the captions and the camera
    path all take the extra seconds at the front into account.
    """
    length_ms = round(opening.length * 1000)
    captions = request.captions
    if captions:
        captions = lines_with_cold_open(captions, offset_ms, length_ms)
    path = request.crop_path
    if path is not None:
        path = path_with_cold_open(path, offset_ms, length_ms)
    return replace(
        request,
        length=request.length + opening.length,
        captions=captions,
        crop_path=path,
        cold_open=opening,
    )
