"""Tests for PA Agent Web server."""
from __future__ import annotations

from fastapi.testclient import TestClient

from pa_agent.web.server import create_app


class TestWebServer:
    def test_root_returns_message(self):
        app = create_app()
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        assert response.json() == {"message": "PA Agent Web UI"}

    def test_static_files_served(self):
        app = create_app()
        client = TestClient(app)
        response = client.get("/static/css/app.css")
        assert response.status_code == 200
        assert "background: #0d1117" in response.text
