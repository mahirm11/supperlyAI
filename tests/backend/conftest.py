import json
from pathlib import Path

import pytest

USDA_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "usda"


@pytest.fixture
def anyio_backend():
    """Run @pytest.mark.anyio tests on asyncio only (anyio ships with httpx)."""
    return "asyncio"


@pytest.fixture
def usda_fixture_dir() -> Path:
    return USDA_FIXTURES


@pytest.fixture
def load_fixture():
    """Load a USDA fixture by file name. Each call returns a fresh object,
    so tests can mutate it freely."""

    def load(name: str):
        return json.loads((USDA_FIXTURES / name).read_text(encoding="utf-8"))

    return load
