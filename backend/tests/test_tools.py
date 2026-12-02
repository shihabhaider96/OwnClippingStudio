"""Tests for tool-version parsing and the check-tools use case."""

from app.application.check_tools import TOOL_NAMES, check_tools
from app.domain.tools import ToolStatus, parse_ffmpeg_version


def test_parse_ffmpeg_version_release_build() -> None:
    output = "ffmpeg version 7.1-essentials_build-www.gyan.dev Copyright (c) 2000-2024\nbuilt with"
    assert parse_ffmpeg_version(output) == "7.1-essentials_build-www.gyan.dev"


def test_parse_ffprobe_version() -> None:
    assert parse_ffmpeg_version("ffprobe version N-117000-gabc123 Copyright") == "N-117000-gabc123"


def test_parse_version_returns_none_for_garbage() -> None:
    assert parse_ffmpeg_version("") is None
    assert parse_ffmpeg_version("command not found") is None


def test_check_tools_probes_every_tool_in_order() -> None:
    seen: list[str] = []

    def probe(name: str) -> ToolStatus:
        seen.append(name)
        return ToolStatus(name=name, available=True, version="1")

    result = check_tools(probe)
    assert seen == list(TOOL_NAMES)
    assert [s.name for s in result] == list(TOOL_NAMES)
