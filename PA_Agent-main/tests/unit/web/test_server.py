"""Tests for PA Agent Web server."""
from __future__ import annotations

from fastapi.testclient import TestClient

from pa_agent.web.server import create_app


class TestWebServer:
    def test_root_returns_html(self) -> None:
        """The root endpoint returns the main HTML page."""
        app = create_app()
        client = TestClient(app)
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "<!DOCTYPE html>" in response.text

    def test_static_files_served(self) -> None:
        """Static files under /static are served correctly."""
        app = create_app()
        client = TestClient(app)
        response = client.get("/static/css/app.css")
        assert response.status_code == 200
        assert "text/css" in response.headers["content-type"]
        assert "oklch" in response.text
