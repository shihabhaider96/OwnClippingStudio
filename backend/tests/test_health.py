"""Tests for the /api/health endpoint and app start-up."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import HOST, Settings
from app.main import create_app


def test_health_reports_tools_and_prepares_data_folder(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/health")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ok"
    assert set(body["tools"]) == {"ffmpeg", "ffprobe", "yt-dlp", "deno"}
    for tool in body["tools"].values():
        assert set(tool) == {"available", "version", "path"}
    assert settings.db_path.exists()
    assert settings.temp_dir.is_dir()


def test_server_host_is_loopback_only() -> None:
    assert HOST == "127.0.0.1"
