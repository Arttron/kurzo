"""Shared pytest fixtures and test isolation helpers."""

import pytest

from kit import providers


@pytest.fixture(autouse=True)
def _reset_providers_state(tmp_path, monkeypatch):
    """Reset providers._active_build and _cache before each test."""
    monkeypatch.setenv("KIT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(providers, "_active_build", None)
    providers._cache.clear()
