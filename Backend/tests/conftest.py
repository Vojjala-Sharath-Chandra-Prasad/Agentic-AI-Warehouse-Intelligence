"""Shared pytest configuration keeping automated tests deterministic and offline."""

import pytest

from tests import bootstrap  # noqa: F401 - configure MySQL before app imports

# isort: split
from app.config import settings
from app.services import google_maps


@pytest.fixture(autouse=True)
def _disable_live_google_maps(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_MAPS_SERVER_API_KEY", "")
    monkeypatch.setattr(settings, "GOOGLE_MAPS_PLATFORM_API", "")
    monkeypatch.setattr(settings, "GOOGLE_MAPS_API_KEY", "")
    google_maps.clear_caches()
