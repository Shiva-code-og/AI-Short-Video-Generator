from dataclasses import replace

from fastapi.testclient import TestClient

from app import main


def test_health_reports_key_without_leaking_it(monkeypatch, tmp_path):
    fake = replace(main.settings, gemini_api_key="super-secret", media_dir=tmp_path)
    monkeypatch.setattr(main, "settings", fake)

    with TestClient(main.app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["gemini_key_configured"] is True
    assert "super-secret" not in response.text


def test_startup_creates_media_folders(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "settings", replace(main.settings, media_dir=tmp_path))

    with TestClient(main.app):
        pass

    assert {p.name for p in tmp_path.iterdir()} == {"audio", "visuals", "output"}
