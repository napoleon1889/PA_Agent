"""Tests for settings API."""
from __future__ import annotations

from fastapi.testclient import TestClient

from pa_agent.web.server import create_app


class TestSettingsApi:
    def test_get_settings(self) -> None:
        """GET /api/settings returns settings without api_key."""
        app = create_app()
        client = TestClient(app)
        response = client.get("/api/settings")
        assert response.status_code == 200
        data = response.json()
        assert "provider" in data
        assert "general" in data
        assert "api_key" not in data["provider"]

    def test_update_settings(self) -> None:
        """POST /api/settings updates general settings and persists them."""
        app = create_app()
        client = TestClient(app)
        response = client.post("/api/settings", json={"general": {"analysis_bar_count": 100}})
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

        # Verify the change was persisted
        response = client.get("/api/settings")
        assert response.json()["general"]["analysis_bar_count"] == 100

    def test_update_settings_ignores_unknown_fields(self) -> None:
        """POST /api/settings ignores unknown fields in the payload."""
        app = create_app()
        client = TestClient(app)
        response = client.post(
            "/api/settings",
            json={"general": {"unknown_field_xyz": 42, "analysis_bar_count": 60}},
        )
        assert response.status_code == 200
        data = client.get("/api/settings").json()
        assert "unknown_field_xyz" not in data["general"]
        assert data["general"]["analysis_bar_count"] == 60
