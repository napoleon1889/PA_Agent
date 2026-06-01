"""Tests for PA Agent Web server."""
from __future__ import annotations

from fastapi.testclient import TestClient

from pa_agent.web.server import create_app


class TestWebServer:
    def test_root_returns_message(self) -> None:
        """The root endpoint returns the expected welcome message."""
        app = create_app()
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        assert response.json() == {"message": "PA Agent Web UI"}

    def test_static_files_served(self) -> None:
        """Static files under /static are served correctly."""
        app = create_app()
        client = TestClient(app)
        response = client.get("/static/css/app.css")
        assert response.status_code == 200
        assert "#0d1117" in response.text
