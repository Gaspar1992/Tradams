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


_ROOM_RESET_ROUTINES = [
    "reset_objects_asm",
    "reset_enemies_room_asm",
    "reset_enemy_hazards_asm",
    "reset_player_mines_asm",
    "reset_attacks_asm",
    "reset_blast_fx_asm",
    "clear_room_obstacles_asm",
    "reset_special_room_asm",
]

_OPTIONAL_INIT_ROUTINES = [
    "init_mask_lut_asm",
    "init_world_sprites_asm",
    "init_core_sprites_asm",
    "initialize_player_asm",
    "initialize_player_hud_asm",
]


def _make_reset_stub_vm(tmp_path: Path) -> tuple[TradAmsVM, list[str]]:
    """Create a stub TradAmsVM with RET stubs for all reset_playfield routines and record call order."""
    all_syms = _OPTIONAL_INIT_ROUTINES + _ROOM_RESET_ROUTINES
    bin_path = tmp_path / "reset_stub.bin"
    noi_path = tmp_path / "reset_stub.noi"
    # One RET (0xC9) per symbol at consecutive addresses starting at LOAD_ADDR
    bin_path.write_bytes(bytes([0xC9] * len(all_syms)))
    noi_lines = [f"DEF {sym} 0x{LOAD_ADDR + idx:04X}" for idx, sym in enumerate(all_syms)]
    noi_path.write_text("\n".join(noi_lines) + "\n", encoding="utf-8")

    vm = TradAmsVM(bin_path=bin_path, noi_path=noi_path)
    calls: list[str] = []
    orig_call = vm.call

    def recording_call(symbol: str, max_ticks: int = 2_000_000, **regs: int) -> int:
        calls.append(symbol)
        return orig_call(symbol, max_ticks=max_ticks, **regs)

    vm.call = recording_call  # type: ignore[method-assign]
    return vm, calls


def test_reset_playfield_default_flags(tmp_path: Path) -> None:
    """Verify reset_playfield() calls initialize_player_asm followed by the 8 room resets."""
    vm, calls = _make_reset_stub_vm(tmp_path)
    vm.reset_playfield()
    assert calls == ["initialize_player_asm", *_ROOM_RESET_ROUTINES]


def test_reset_playfield_without_player_init(tmp_path: Path) -> None:
    """Verify reset_playfield(init_player=False) omits initialize_player_asm and runs only the 8 room resets."""
    vm, calls = _make_reset_stub_vm(tmp_path)
    vm.reset_playfield(init_player=False)
    assert calls == _ROOM_RESET_ROUTINES


def test_reset_playfield_optional_init_flags(tmp_path: Path) -> None:
    """Verify each optional init flag and full combination invoke the exact expected routine sequence."""
    cases = [
        ({"init_mask_lut": True}, ["init_mask_lut_asm", "initialize_player_asm", *_ROOM_RESET_ROUTINES]),
        ({"init_world_sprites": True}, ["init_world_sprites_asm", "initialize_player_asm", *_ROOM_RESET_ROUTINES]),
        ({"init_core_sprites": True}, ["init_core_sprites_asm", "initialize_player_asm", *_ROOM_RESET_ROUTINES]),
        ({"init_hud": True}, ["initialize_player_asm", "initialize_player_hud_asm", *_ROOM_RESET_ROUTINES]),
        (
            {"init_mask_lut": True, "init_player": False},
            ["init_mask_lut_asm", *_ROOM_RESET_ROUTINES],
        ),
        (
            {"init_mask_lut": True, "init_world_sprites": True, "init_core_sprites": True, "init_hud": True},
            [
                "init_mask_lut_asm",
                "init_world_sprites_asm",
                "init_core_sprites_asm",
                "initialize_player_asm",
                "initialize_player_hud_asm",
                *_ROOM_RESET_ROUTINES,
            ],
        ),
    ]
    for kwargs, expected in cases:
        vm, calls = _make_reset_stub_vm(tmp_path)
        vm.reset_playfield(**kwargs)
        assert calls == expected, f"Mismatch for kwargs={kwargs}: got {calls}"

