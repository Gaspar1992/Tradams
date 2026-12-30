"""Unit tests for TradAmsVM Gate Array capture and composable I/O hooks."""

from pathlib import Path

from z80_harness import LOAD_ADDR, TradAmsVM


def _make_stub_vm(tmp_path: Path) -> TradAmsVM:
    """Create a minimal TradAmsVM with Z80 OUT (C), A and IN A, (C) test stubs."""
    # 0x0100 (do_out): ED 79 (out (c), a), C9 (ret)
    # 0x0103 (do_in):  ED 78 (in a, (c)),  C9 (ret)
    bin_path = tmp_path / "stub.bin"
    noi_path = tmp_path / "stub.noi"
    bin_path.write_bytes(bytes([0xED, 0x79, 0xC9, 0xED, 0x78, 0xC9]))
    noi_path.write_text(
        f"DEF do_out 0x{LOAD_ADDR:04X}\nDEF do_in 0x{LOAD_ADDR + 3:04X}\n",
        encoding="utf-8",
    )
    return TradAmsVM(bin_path=bin_path, noi_path=noi_path)


def test_gate_array_ignores_color_before_pen_select_and_clears(tmp_path: Path) -> None:
    """Verify ink writes before pen selection are ignored and clear() empties pens and writes."""
    vm = _make_stub_vm(tmp_path)
    ga = vm.attach_gate_array()

    assert ga.selected_pen == -1

    # Ink write before any pen selection is ignored
    vm.call("do_out", bc=0x7F00, a=0x4C)
    assert ga.pens == {}
    assert ga.writes == []

    # Select pen 0x10 (border) and write bright red (0x4C)
    vm.call("do_out", bc=0x7F00, a=0x10)
    assert ga.selected_pen == 0x10
    vm.call("do_out", bc=0x7F00, a=0x4C)
    assert ga.pens == {0x10: 0x4C}
    assert ga.writes == [(0x10, 0x4C)]

    # Non-Gate Array port writes are ignored
    vm.call("do_out", bc=0xF600, a=0x42)
    assert ga.writes == [(0x10, 0x4C)]

    # clear() empties pens and writes
    ga.clear()
    assert ga.pens == {}
    assert ga.writes == []


def test_gate_array_and_keyboard_compose_in_both_orders(tmp_path: Path) -> None:
    """Verify attach_gate_array and attach_keyboard both receive output events regardless of order."""
    for ga_first in (True, False):
        vm = _make_stub_vm(tmp_path)
        selected_rows: list[int] = []
        if ga_first:
            ga = vm.attach_gate_array()
            kbd = vm.attach_keyboard(on_row_select=selected_rows.append)
        else:
            kbd = vm.attach_keyboard(on_row_select=selected_rows.append)
            ga = vm.attach_gate_array()

        # PPI port 0xF6 row select reaches keyboard hook
        vm.call("do_out", bc=0xF600, a=0x45)
        assert kbd.selected_row == 5
        assert selected_rows == [5]

        # Gate Array port 0x7F pen + color reaches Gate Array hook
        vm.call("do_out", bc=0x7F00, a=0x02)
        vm.call("do_out", bc=0x7F00, a=0x52)
        assert ga.pens == {2: 0x52}
        assert ga.writes == [(2, 0x52)]


def test_reattaching_hooks_replaces_slot_without_duplicating_events(tmp_path: Path) -> None:
    """Verify calling attach_gate_array or attach_keyboard twice replaces its own slot cleanly."""
    vm = _make_stub_vm(tmp_path)
    ga1 = vm.attach_gate_array()
    ga2 = vm.attach_gate_array()

    vm.call("do_out", bc=0x7F00, a=0x01)
    vm.call("do_out", bc=0x7F00, a=0x44)
    assert ga1.writes == []
    assert ga2.writes == [(1, 0x44)]

    rows1: list[int] = []
    rows2: list[int] = []
    vm.attach_keyboard(on_row_select=rows1.append)
    vm.attach_keyboard(on_row_select=rows2.append)

    vm.call("do_out", bc=0xF600, a=0x43)
    assert rows1 == []
    assert rows2 == [3]


def test_attach_gate_array_preserves_input_callback(tmp_path: Path) -> None:
    """Verify attach_gate_array does not overwrite an existing CPU input callback."""
    vm = _make_stub_vm(tmp_path)
    vm.cpu.set_input_callback(lambda port: 0xA5 if (port >> 8) == 0xF4 else 0xFF)

    vm.attach_gate_array()
    vm.call("do_in", bc=0xF400)
    assert vm.cpu.a == 0xA5
