"""Pytest session setup ensuring deterministic fixtures exist on fresh clones."""

from __future__ import annotations

import pytest

from fixtures.generate_fixtures import ensure_fixtures


@pytest.fixture(scope="session", autouse=True)
def _ensure_deterministic_fixtures() -> None:
    ensure_fixtures()
