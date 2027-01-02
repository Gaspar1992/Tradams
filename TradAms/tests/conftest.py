"""Pytest configuration and shared fixtures for the TradAms Z80 test suite."""

import sys
from pathlib import Path
import pytest

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_TESTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "scripts"
for path in (TESTS_DIR, SCRIPTS_TESTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from z80_harness import TradAmsVM  # noqa: E402


@pytest.fixture()
def vm() -> TradAmsVM:
    """Provide a fresh isolated TradAmsVM instance for each test."""
    return TradAmsVM()
