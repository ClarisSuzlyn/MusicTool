"""Shared fixtures for MusicTool tests."""
from __future__ import annotations

import copy

import pytest

from app.config import DEFAULT_SETTINGS
from app.store import Store


@pytest.fixture()
def settings() -> dict:
    return copy.deepcopy(DEFAULT_SETTINGS)


@pytest.fixture()
def store(tmp_path) -> Store:
    value = Store(tmp_path / "music.db")
    yield value
    value.close()
