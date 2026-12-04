"""Tests for reading pip's answer to "Update yt-dlp"."""

from app.infrastructure.ytdlp_update import never_reached_index

_RETRY = "WARNING: Retrying (Retry(total=0, connect=None)) after connection broken by 'Error'"
_KEPT = "Requirement already satisfied: yt-dlp in site-packages (2026.11.23)"


def test_offline_pip_that_keeps_the_installed_version_is_not_an_update() -> None:
    assert never_reached_index(f"{_KEPT}\n{_RETRY}")


def test_an_up_to_date_answer_with_a_connection_is_fine() -> None:
    assert not never_reached_index(_KEPT)


def test_a_connection_that_recovered_and_installed_is_fine() -> None:
    assert not never_reached_index(f"{_RETRY}\nSuccessfully installed yt-dlp-2026.12.1")
