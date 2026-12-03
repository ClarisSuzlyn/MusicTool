"""Model catalog is what keeps the UI from silently downloading gigabytes."""
from __future__ import annotations

import pytest

from app.services import models


def test_catalog_has_recommended_models() -> None:
    items = models.catalog()
    names = {item["name"] for item in items}
    assert {"tiny", "base", "small", "medium", "large-v3"} <= names
    assert all(isinstance(item["downloaded"], bool) for item in items)
    assert all(item["size_mb"] > 0 for item in items)


def test_download_rejects_unknown_model() -> None:
    with pytest.raises(ValueError):
        models.download({}, "not-a-model", lambda _message: None)
