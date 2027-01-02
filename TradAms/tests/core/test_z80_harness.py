"""Unit tests for TradAmsVM Gate Array capture and composable I/O hooks."""

from pathlib import Path

import pytest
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


def test_ay_capture_records_register_writes_and_ignores_other_ports(tmp_path: Path) -> None:
    """Verify attach_ay_capture decodes 0xF4/0xF6 AY latch and write sequences and ignores other I/O."""
    vm = _make_stub_vm(tmp_path)
    writes = vm.attach_ay_capture()

    # Latch register 8 and write volume 13
    vm.call("do_out", bc=0xF400, a=8)
    vm.call("do_out", bc=0xF600, a=0xC0)
    vm.call("do_out", bc=0xF600, a=0x00)  # inactive control byte ignored
    vm.call("do_out", bc=0xF400, a=13)
    vm.call("do_out", bc=0xF600, a=0x80)
    vm.call("do_out", bc=0xF600, a=0x00)

    # Non-AY control values (e.g. keyboard row select 0x45) and unrelated ports (0x7F) are ignored
    vm.call("do_out", bc=0xF600, a=0x45)
    vm.call("do_out", bc=0x7F00, a=0x80)

    # Latch register 7 and write mixer 0x39
    vm.call("do_out", bc=0xF400, a=7)
    vm.call("do_out", bc=0xF600, a=0xC0)
    vm.call("do_out", bc=0xF400, a=0x39)
    vm.call("do_out", bc=0xF600, a=0x80)

    assert writes == [(8, 13), (7, 0x39)]


def test_ay_capture_composes_with_keyboard_and_gate_array_in_both_orders(tmp_path: Path) -> None:
    """Verify attach_ay_capture composes cleanly with attach_keyboard and attach_gate_array in both orders."""
    for ay_first in (True, False):
        vm = _make_stub_vm(tmp_path)
        selected_rows: list[int] = []
        if ay_first:
            writes = vm.attach_ay_capture()
            kbd = vm.attach_keyboard(on_row_select=selected_rows.append)
            ga = vm.attach_gate_array()
        else:
            ga = vm.attach_gate_array()
            kbd = vm.attach_keyboard(on_row_select=selected_rows.append)
            writes = vm.attach_ay_capture()

        # PPI port 0xF6 row select reaches keyboard hook only
        vm.call("do_out", bc=0xF600, a=0x46)
        assert kbd.selected_row == 6
        assert selected_rows == [6]
        assert writes == []

        # Gate Array port 0x7F pen + color reaches Gate Array hook only
        vm.call("do_out", bc=0x7F00, a=0x03)
        vm.call("do_out", bc=0x7F00, a=0x40)
        assert ga.pens == {3: 0x40}
        assert ga.writes == [(3, 0x40)]

        # AY-3-8912 latch + write via ports 0xF4/0xF6 reaches AY capture hook without changing keyboard row
        vm.call("do_out", bc=0xF400, a=9)
        vm.call("do_out", bc=0xF600, a=0xC0)
        vm.call("do_out", bc=0xF400, a=11)
        vm.call("do_out", bc=0xF600, a=0x80)
        assert writes == [(9, 11)]
        assert kbd.selected_row == 6
        assert selected_rows == [6]


def test_reattaching_ay_capture_replaces_slot_without_duplicating_events(tmp_path: Path) -> None:
    """Verify calling attach_ay_capture twice replaces the ay_capture slot cleanly."""
    vm = _make_stub_vm(tmp_path)
    writes1 = vm.attach_ay_capture()
    writes2 = vm.attach_ay_capture()

    vm.call("do_out", bc=0xF400, a=10)
    vm.call("do_out", bc=0xF600, a=0xC0)
    vm.call("do_out", bc=0xF400, a=5)
    vm.call("do_out", bc=0xF600, a=0x80)

    assert writes1 == []
    assert writes2 == [(10, 5)]


def test_attach_ay_capture_preserves_input_callback(tmp_path: Path) -> None:
    """Verify attach_ay_capture does not overwrite an existing CPU input callback."""
    vm = _make_stub_vm(tmp_path)
    vm.cpu.set_input_callback(lambda port: 0x5A if (port >> 8) == 0xF4 else 0xFF)

    vm.attach_ay_capture()
    vm.call("do_in", bc=0xF400)
    assert vm.cpu.a == 0x5A


def _make_bullet_stub_vm(tmp_path: Path) -> TradAmsVM:
    """Create a minimal TradAmsVM with bullet table symbols and a reset_attacks_asm stub."""
    # reset_attacks_asm at LOAD_ADDR:
    #   3E 00       ld a, 0
    #   32 00 21    ld (0x2100), a   ; active_attack_count = 0
    #   32 00 20    ld (0x2000), a   ; all_attacks[0].active = 0
    #   C9          ret
    code = bytes([0x3E, 0x00, 0x32, 0x00, 0x21, 0x32, 0x00, 0x20, 0xC9])
    bin_path = tmp_path / "bullet_stub.bin"
    noi_path = tmp_path / "bullet_stub.noi"
    bin_path.write_bytes(code)
    noi_path.write_text(
        "\n".join(
            [
                f"DEF reset_attacks_asm 0x{LOAD_ADDR:04X}",
                "DEF all_attacks 0x2000",
                "DEF all_attack_position 0x2040",
                "DEF active_attack_count 0x2100",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return TradAmsVM(bin_path=bin_path, noi_path=noi_path)


def test_spawn_player_bullet_writes_attack_position_and_count(tmp_path: Path) -> None:
    """Verify spawn_player_bullet writes all_attacks, all_attack_position, and active_attack_count."""
    vm = _make_bullet_stub_vm(tmp_path)

    pos0 = vm.spawn_player_bullet(x=36, y=84, w=2, h=4, speed=0xFE, life=15, direction=3, damage=7)
    assert pos0 == 0x2040
    assert list(vm.read_bytes(0x2000, 5)) == [1, 0xFE, 15, 3, 7]
    assert list(vm.read_bytes(pos0, 6)) == [36, 2, 36, 84, 4, 84]
    assert vm.read_u8(0x2100) == 1

    # Slot 9 with explicit lx/ly and active_count=None preserves existing active_attack_count
    pos9 = vm.spawn_player_bullet(
        x=40,
        y=90,
        w=2,
        h=6,
        lx=38,
        ly=88,
        speed=1,
        life=5,
        direction=0,
        damage=4,
        slot=9,
        active_count=None,
    )
    assert pos9 == 0x2040 + 9 * 6
    assert list(vm.read_bytes(0x2000 + 9 * 5, 5)) == [1, 1, 5, 0, 4]
    assert list(vm.read_bytes(pos9, 6)) == [40, 2, 38, 90, 6, 88]
    assert vm.read_u8(0x2100) == 1


def test_spawn_player_bullet_reset_and_slot_validation(tmp_path: Path) -> None:
    """Verify reset=True calls reset_attacks_asm first and invalid slots raise ValueError."""
    vm = _make_bullet_stub_vm(tmp_path)

    vm.write_u8(0x2000, 1)
    vm.write_u8(0x2100, 3)
    pos1 = vm.spawn_player_bullet(x=12, y=60, slot=1, active_count=1, reset=True)
    assert pos1 == 0x2040 + 6
    assert vm.read_u8(0x2000) == 0  # cleared by reset_attacks_asm
    assert list(vm.read_bytes(0x2000 + 5, 5)) == [1, 2, 10, 2, 5]
    assert vm.read_u8(0x2100) == 1

    for bad_slot in (-1, 10, 11):
        with pytest.raises(ValueError, match="slot must be in 0..9"):
            vm.spawn_player_bullet(x=10, y=50, slot=bad_slot)
