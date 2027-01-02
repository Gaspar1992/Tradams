"""Unit tests for tests/scripts/module_loader.py."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from module_loader import load_script_module


def test_load_script_module_loads_and_registers_in_sys_modules(tmp_path: Path) -> None:
    module_name = "_test_loaded_script_ok"
    script = tmp_path / "sample_script.py"
    script.write_text("VALUE = 42\n", encoding="utf-8")

    try:
        loaded = load_script_module(module_name, script)
        assert loaded.VALUE == 42
        assert sys.modules[module_name] is loaded
    finally:
        sys.modules.pop(module_name, None)


def test_load_script_module_cleans_up_sys_modules_on_exec_error(tmp_path: Path) -> None:
    module_name = "_test_loaded_script_boom"
    script = tmp_path / "broken_script.py"
    script.write_text("raise RuntimeError('boom')\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="boom"):
        load_script_module(module_name, script)

    assert module_name not in sys.modules
