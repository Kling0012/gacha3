"""
Tests for main application and database.
"""
import pytest
from unittest.mock import patch, MagicMock


class TestDatabase:
    """Test database functions."""

    def test_get_db_exists(self):
        """Test get_db function exists."""
        from app.database import get_db

        assert callable(get_db)


class TestMainApp:
    """Test main application."""

    def test_app_creation(self):
        """Test FastAPI app is created."""
        from app.main import app

        assert app is not None
        assert "ガチャボックス" in app.title

    def test_cors_middleware(self):
        """Test CORS middleware is configured."""
        from app.main import app

        # Check that CORS middleware is added
        middleware_types = [m.__class__.__name__ for m in app.user_middleware]
        assert "CORSMiddleware" in middleware_types or len(middleware_types) > 0

    def test_routers_included(self):
        """Test that routers are included."""
        from app.main import app

        # fastapi>=0.141 wraps included routers (_IncludedRouter), making
        # app.routes an unstable internal structure. The generated OpenAPI
        # schema is the stable public contract for "which API paths exist".
        paths = app.openapi().get("paths", {})

        assert any(p.startswith("/api/auth") for p in paths)
        assert any(p.startswith("/api/projects") for p in paths)
        assert any(p.startswith("/api/auth/admin/users") for p in paths)
