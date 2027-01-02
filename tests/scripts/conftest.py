"""Pytest configuration for root script unit tests."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_TESTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_TESTS_DIR))
