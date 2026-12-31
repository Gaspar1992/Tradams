"""Regression tests for width-12 unrolled blitters and Overlord fast-draw bypass."""

import pytest
from z80_harness import TradAmsVM

VRAM_BASE = 0xC000
VRAM_SIZE = 0x4000


def _make_12x48_pattern() -> bytes:
    return bytes(((row * 17 + col * 31 + 1) & 0xFF) for row in range(48) for col in range(12))


@pytest.mark.parametrize("x,y", [(34, 76), (34, 79), (34, 80), (40, 149)])
def test_draw_sprite_at_asm_width12_matches_cpct_across_char_rows(x: int, y: int) -> None:
    """Verify draw_sprite_at_asm matches cpct_drawSprite_asm byte-for-byte for 12x48 sprites and preserves IX/IY."""
    pattern = _make_12x48_pattern()
    spr_addr = 0x9000

    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    vm_fast.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_fast.write_bytes(spr_addr, pattern)
    vm_ref.write_bytes(spr_addr, pattern)

    t_fast = vm_fast.call(
        "draw_sprite_at_asm",
        c=x,
        b=y,
        e=12,
        d=48,
        hl=spr_addr,
        ix=0xABCD,
        iy=0x1357,
    )
    assert vm_fast.cpu.ix == 0xABCD
    assert vm_fast.cpu.iy == 0x1357

    vm_ref.call("fast_get_screen_ptr_asm", c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    t_ref = vm_ref.call("cpct_drawSprite_asm", hl=spr_addr, de=scr_ptr, bc=(48 << 8) | 12)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)
    assert t_fast < t_ref


@pytest.mark.parametrize("x,y,h", [(37, 100, 12), (39, 88, 6), (37, 103, 12), (40, 150, 6)])
def test_draw_sprite_at_asm_width6_matches_cpct_across_char_rows(x: int, y: int, h: int) -> None:
    """Verify draw_sprite_at_asm (_dsa_6) matches cpct_drawSprite_asm byte-for-byte for width-6 sprites and preserves IX/IY."""
    pattern = bytes(((row * 23 + col * 37 + 5) & 0xFF) for row in range(h) for col in range(6))
    spr_addr = 0x9400

    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()
    vm_fast.call("init_mask_lut_asm")
    vm_ref.call("init_mask_lut_asm")

    vm_fast.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_fast.write_bytes(spr_addr, pattern)
    vm_ref.write_bytes(spr_addr, pattern)

    t_fast = vm_fast.call(
        "draw_sprite_at_asm",
        c=x,
        b=y,
        e=6,
        d=h,
        hl=spr_addr,
        ix=0xABCD,
        iy=0x1357,
    )
    assert vm_fast.cpu.ix == 0xABCD
    assert vm_fast.cpu.iy == 0x1357

    t_ptr = vm_ref.call("fast_get_screen_ptr_asm", c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    t_ref = t_ptr + vm_ref.call("cpct_drawSprite_asm", hl=spr_addr, de=scr_ptr, bc=(h << 8) | 6)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)
    assert t_fast < t_ref


@pytest.mark.parametrize("x,y", [(34, 76), (34, 79), (34, 80), (40, 149)])
def test_clean_last_position_entity_width12_matches_cpct_across_char_rows(x: int, y: int) -> None:
    """Verify clean_last_position_entity matches cpct_drawSolidBox_asm byte-for-byte for 12x48 boxes and preserves IX/IY."""
    ent_addr = 0x9000

    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    vm_fast.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)
    vm_fast.write_entity(ent_addr, x=x, w=12, y=y, h=48, lx=x, ly=y)

    vm_fast.call("clean_last_position_entity", hl=ent_addr, ix=0xBEEF, iy=0xCAFE)
    assert vm_fast.cpu.ix == 0xBEEF
    assert vm_fast.cpu.iy == 0xCAFE

    vm_ref.call("fast_get_screen_ptr_asm", c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=0, bc=(48 << 8) | 12)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


def _make_12x48_masked_pattern() -> bytes:
    """Create a 12x48 Mode 1 test sprite with transparent (0x00), partial, and opaque (0xFF) bytes."""
    data = bytearray()
    for row in range(48):
        for col in range(12):
            idx = row * 12 + col
            if idx % 7 == 0:
                data.append(0x00)
            elif idx % 11 == 0:
                data.append(0xFF)
            else:
                data.append(((row * 29 + col * 53 + 3) & 0xFE) | 0x01)
    return bytes(data)


@pytest.mark.parametrize("x,y", [(34, 76), (34, 79), (34, 80), (40, 149)])
def test_draw_sprite_masked_at_asm_width12_matches_reference_and_preserves_ix_iy(x: int, y: int) -> None:
    """Verify _dsm_row_exact12 matches Mode 1 masked composition byte-for-byte across scanline wraps and preserves IX/IY."""
    pattern = _make_12x48_masked_pattern()
    spr_addr = 0xB900

    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    lut = vm.read_bytes(0x9700, 256)

    # Seed VRAM with a varying non-zero background pattern across all 16 KB
    bg = bytearray((i * 37 + 0x5A) & 0xFF for i in range(VRAM_SIZE))
    vm.write_bytes(VRAM_BASE, bytes(bg))
    vm.write_bytes(spr_addr, pattern)

    # Compute exact reference Mode 1 masked composition (identical to _dsm_row_4)
    expected = bytearray(bg)
    for row in range(48):
        row_vram = TradAmsVM.cpc_vram_addr(x, y + row) - VRAM_BASE
        for col in range(12):
            s = pattern[row * 12 + col]
            if s != 0:
                expected[row_vram + col] = (expected[row_vram + col] & lut[s]) | s

    t_exact12 = vm.call(
        "draw_sprite_masked_at_asm",
        c=x,
        b=y,
        e=12,
        d=48,
        hl=spr_addr,
        ix=0xABCD,
        iy=0x1357,
    )
    assert vm.cpu.ix == 0xABCD
    assert vm.cpu.iy == 0x1357
    assert vm.read_bytes(VRAM_BASE, VRAM_SIZE) == bytes(expected)
    # Must run significantly faster than the ~42,500T _dsm_row_4 cost on the same dense pattern
    assert t_exact12 < 35_800, f"_dsm_row_exact12 took {t_exact12:,}T (expected < 35,800T)"


def test_draw_sprite_masked_at_asm_width12_beats_baseline_on_jumper(vm: TradAmsVM) -> None:
    """Verify _dsm_row_exact12 beats the ~39,745T _dsm_row_4 baseline on Jumper 12x48 sprite."""
    vm.call("init_mask_lut_asm")
    vm.call("set_jumper_boss_asm")
    t_exact12 = vm.call(
        "draw_sprite_masked_at_asm",
        hl=vm.addr("JUMPER_SPRITE_NORMAL"),
        bc=(60 << 8) | 34,
        de=(48 << 8) | 12,
    )
    assert t_exact12 < 33_500, f"Width-12 masked Jumper draw took {t_exact12:,}T (baseline 39,745T)"


def test_overlord_fast_unmasked_draw_on_center_and_player_overlap_masked_on_minion(vm: TradAmsVM) -> None:
    """Verify Overlord uses unmasked draw over center emblem & player overlap, and masked draw on minion overlap."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")

    # Overlord spawns at (34, 76), size 12x48 -> overlaps center emblem (X=35..45, Y=86..114)
    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    ex, ew, _, ey, eh, _ = vm.read_bytes(pos_addr, 6)
    assert (ex, ey, ew, eh) == (34, 76, 12, 48)

    # Locate a transparent (0x00) byte in the active Overlord sprite so we can distinguish unmasked vs masked blits
    def_addr = vm.addr("all_defined_enemies")
    spr_ptr = (vm.read_u8(def_addr + 1) << 8) | vm.read_u8(def_addr + 2)
    spr_bytes = vm.read_bytes(spr_ptr, ew * eh)
    zero_idx = spr_bytes.index(0x00)
    zero_x = ex + (zero_idx % ew)
    zero_y = ey + (zero_idx // ew)
    zero_vram = TradAmsVM.cpc_vram_addr(zero_x, zero_y)

    # Case 1: Player clear of Overlord -> fast unmasked draw overwrites 0xFF with 0x00
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_unmasked = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0x00
    assert t_unmasked < 20_000

    # Case 2: Player overlaps Overlord -> still uses fast unmasked draw; redraw_player_if_enemy_overlap_asm repaints player on top
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_player_ovl = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0x00
    assert t_player_ovl < 20_000

    # Case 3: Summoned Robot minion in slot 1 overlaps Overlord -> masked draw preserves 0xFF under transparent 0x00 sprite byte
    robot_spr = vm.addr("Tradams_Robot_0")
    vm.write_bytes(def_addr + 5, [1, (robot_spr >> 8) & 0xFF, robot_spr & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=38, w=4, y=100, h=16, lx=38, ly=100)
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_masked = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0xFF
    assert t_masked > t_unmasked


@pytest.mark.parametrize("boss_setup", ["set_burrower_boss_asm", "set_jumper_boss_asm"])
def test_burrower_and_jumper_unmasked_over_center_emblem_and_player_intact(
    vm: TradAmsVM, boss_setup: str
) -> None:
    """Verify Burrower and Jumper take unmasked fast draw over center emblem, suppress emblem heal, and keep player intact."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call(boss_setup)

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    vm.write_entity(pos_addr, x=34, w=12, y=76, h=48, lx=34, ly=76)

    def_addr = vm.addr("all_defined_enemies")
    spr_ptr = (vm.read_u8(def_addr + 1) << 8) | vm.read_u8(def_addr + 2)
    spr_bytes = vm.read_bytes(spr_ptr, 12 * 48)
    zero_idx = spr_bytes.index(0x00)
    zero_vram = TradAmsVM.cpc_vram_addr(34 + (zero_idx % 12), 76 + (zero_idx // 12))

    # 1. Visible boss over center emblem takes fast unmasked draw in draw_all_enemies_asm
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_unmasked = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0x00
    assert t_unmasked < 20_000

    # 2. Moving 1px over center emblem while overlapping player takes _cme_fast_draw (not deferred)
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=96, h=16, lx=38, ly=96)
    vm.write_entity(pos_addr, x=35, w=12, y=76, h=48, lx=34, ly=76)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # 3. redraw_room_floor_art_asm suppresses bit-6 center-emblem heal while boss is visible
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    t_suppressed = vm.call("redraw_room_floor_art_asm")
    assert t_suppressed < 220
    assert vm.read_box_nonzero_count(38, 100, 4, 12) == 0

    # 4. Player sprite stays intact on top of boss after redraw_player_if_enemy_overlap_asm
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    boss_only_snap = [vm.read_bytes(TradAmsVM.cpc_vram_addr(38, 96 + r), 4) for r in range(16)]
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    expected_overlap = [vm.read_bytes(TradAmsVM.cpc_vram_addr(38, 96 + r), 4) for r in range(16)]
    assert expected_overlap != boss_only_snap

    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert [vm.read_bytes(TradAmsVM.cpc_vram_addr(38, 96 + r), 4) for r in range(16)] == expected_overlap

    # 5. Player invulnerability blink-off frame (cooldown & 2 != 0) leaves boss intact with zero player ghost
    vm.write_u8(vm.addr("player_damage_cooldown"), 2)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    boss_snap = [vm.read_bytes(TradAmsVM.cpc_vram_addr(38, 96 + r), 4) for r in range(16)]
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert [vm.read_bytes(TradAmsVM.cpc_vram_addr(38, 96 + r), 4) for r in range(16)] == boss_snap

    # 6. After boss defeat (slot 0 inactive), bit-6 center-emblem healing is restored
    vm.clear_playfield_vram()
    vm.write_u8(def_addr, 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_box_nonzero_count(38, 100, 4, 12) > 0


def test_burrower_hidden_underground_restores_center_emblem_healing(vm: TradAmsVM) -> None:
    """Verify center-emblem healing is preserved when Burrower is hidden underground (burrower_hidden != 0)."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_burrower_boss_asm")

    # Visible -> suppressed
    vm.write_u8(vm.addr("burrower_hidden"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_box_nonzero_count(38, 100, 4, 12) == 0

    # Hidden underground -> center emblem heals cleanly
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_box_nonzero_count(38, 100, 4, 12) > 0


def test_overlord_fast_unmasked_draw_over_bit4_trace_and_suppresses_floor_heal(vm: TradAmsVM) -> None:
    """Verify Overlord at X=50, Y=76 (bit-4 trace) uses fast unmasked draw and suppresses floor-decor heals."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    # X=50, Y=76 spans X=[50,62), Y=[76,124) -> overlaps right horizontal PCB trace (bit 4: X=[60,70), Y=[108,109))
    vm.write_entity(pos_addr, x=50, w=12, y=76, h=48, lx=50, ly=76)
    vm.call("check_floor_decor_overlap_asm", hl=pos_addr)
    assert (vm.cpu.a & 0x10) != 0

    def_addr = vm.addr("all_defined_enemies")
    spr_ptr = (vm.read_u8(def_addr + 1) << 8) | vm.read_u8(def_addr + 2)
    spr_bytes = vm.read_bytes(spr_ptr, 12 * 48)
    zero_idx = spr_bytes.index(0x00)
    zero_vram = TradAmsVM.cpc_vram_addr(50 + (zero_idx % 12), 76 + (zero_idx // 12))

    # 1. draw_all_enemies_asm takes fast unmasked draw over bit-4 trace
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_draw = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0x00
    assert t_draw < 20_000, f"Overlord draw_all_enemies_asm over bit-4 trace took {t_draw:,}T"

    # 2. clean_moved_enemies_asm (X=49 -> X=50) takes _cme_fast_draw (erase + unmasked blit)
    vm.write_entity(pos_addr, x=50, w=12, y=76, h=48, lx=49, ly=76)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x00)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    t_move = vm.call("clean_moved_enemies_asm")
    assert t_move < 28_000, f"Overlord clean_moved_enemies_asm over bit-4 trace took {t_move:,}T"
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert (vm.read_u8(vm.addr("floor_heal_needed")) & 0x10) != 0

    # 3. redraw_room_floor_art_asm suppresses bit-4 trace heal under 150T without re-dirtying slot 0
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("floor_heal_needed"), 0x10)
    t_floor = vm.call("redraw_room_floor_art_asm")
    assert t_floor < 150, f"Overlord bit-4 floor heal suppression took {t_floor}T"
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert vm.read_box_nonzero_count(60, 108, 10, 1) == 0
    t_post_draw = vm.call("draw_all_enemies_asm")
    assert t_post_draw < 200, f"Overlord triggered redundant draw_all_enemies_asm ({t_post_draw}T)"


@pytest.mark.parametrize("boss_setup", ["set_burrower_boss_asm", "set_jumper_boss_asm"])
def test_burrower_and_jumper_unmasked_over_corners_and_traces(
    vm: TradAmsVM, boss_setup: str
) -> None:
    """Verify Burrower and Jumper take fast unmasked draws and suppress heals over corners and PCB traces."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call(boss_setup)
    vm.write_entity(vm.addr("player_position"), x=64, w=4, y=156, h=16, lx=64, ly=156)

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    def_addr = vm.addr("all_defined_enemies")
    spr_ptr = (vm.read_u8(def_addr + 1) << 8) | vm.read_u8(def_addr + 2)
    spr_bytes = vm.read_bytes(spr_ptr, 12 * 48)
    zero_idx = spr_bytes.index(0x00)

    # (x, y, lx, expected_bit): top-left corner (bit 0), left H-trace (bit 4), top V-trace (bit 5)
    positions = (
        (6, 44, 7, 0x01),
        (10, 76, 11, 0x10),
        (34, 46, 35, 0x20),
    )
    for x, y, lx, expected_bit in positions:
        vm.write_entity(pos_addr, x=x, w=12, y=y, h=48, lx=x, ly=y)
        vm.call("check_floor_decor_overlap_asm", hl=pos_addr)
        assert (vm.cpu.a & expected_bit) != 0

        # Fast unmasked draw in draw_all_enemies_asm
        zero_vram = TradAmsVM.cpc_vram_addr(x + (zero_idx % 12), y + (zero_idx // 12))
        vm.write_u8(zero_vram, 0xFF)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
        vm.write_u8(vm.addr("dirty_groups"), 0x04)
        t_draw = vm.call("draw_all_enemies_asm")
        assert vm.read_u8(zero_vram) == 0x00
        assert t_draw < 20_000

        # Fast path _cme_fast_draw (erase + unmasked blit) in clean_moved_enemies_asm
        vm.write_entity(pos_addr, x=x, w=12, y=y, h=48, lx=lx, ly=y)
        vm.write_u8(vm.addr("floor_heal_needed"), 0x00)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
        vm.write_u8(vm.addr("dirty_groups"), 0x00)
        t_move = vm.call("clean_moved_enemies_asm")
        assert t_move < 28_000
        assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

        # Suppresses floor heal without re-dirtying slot 0
        vm.clear_playfield_vram()
        vm.write_u8(vm.addr("floor_heal_needed"), expected_bit)
        t_floor = vm.call("redraw_room_floor_art_asm")
        assert t_floor < 150
        assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
        assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # All bits 0..6 suppressed while visible
    vm.clear_playfield_vram()
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    t_all = vm.call("redraw_room_floor_art_asm")
    assert t_all < 150
    assert vm.read_box_nonzero_count(6, 44, 4, 8) == 0
    assert vm.read_box_nonzero_count(10, 108, 10, 1) == 0

    # Burrower hidden underground restores corner & trace healing
    if boss_setup == "set_burrower_boss_asm":
        vm.write_u8(vm.addr("burrower_hidden"), 1)
        vm.write_u8(vm.addr("floor_heal_needed"), 0x11)  # bit 0 corner + bit 4 H-trace
        vm.call("redraw_room_floor_art_asm")
        assert vm.read_box_nonzero_count(6, 44, 4, 8) > 0
        assert vm.read_box_nonzero_count(10, 108, 10, 1) > 0
        vm.write_u8(vm.addr("burrower_hidden"), 0)

    # After boss defeat (slot 0 inactive), corner & trace healing is restored
    vm.clear_playfield_vram()
    vm.write_u8(def_addr, 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x11)
    vm.call("redraw_room_floor_art_asm")
    assert vm.read_box_nonzero_count(6, 44, 4, 8) > 0
    assert vm.read_box_nonzero_count(10, 108, 10, 1) > 0


