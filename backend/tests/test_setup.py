from dataclasses import replace

from fastapi.testclient import TestClient

from app import api
from app.config import settings
from app.main import app


def test_health_reports_key_without_leaking_it(monkeypatch):
    monkeypatch.setattr(api, "settings", replace(settings, gemini_api_key="super-secret"))
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    assert response.json()["gemini_key_configured"] is True
    assert "super-secret" not in response.text


def test_media_folders_are_created():
    folders = (settings.audio_dir, settings.visuals_dir, settings.output_dir)
    assert all(folder.is_dir() for folder in folders)
