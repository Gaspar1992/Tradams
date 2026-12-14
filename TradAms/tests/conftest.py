import sys
from pathlib import Path
import pytest

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from z80_harness import TradAmsVM  # noqa: E402


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()
