"""Regression tests for width-12 unrolled blitters and Overlord fast-draw bypass."""

import pytest
from z80_harness import TradAmsVM

VRAM_BASE = 0xC000
VRAM_SIZE = 0x4000


def _cpc_vram_addr(x: int, y: int) -> int:
    return VRAM_BASE + (y >> 3) * 80 + (y & 7) * 0x800 + x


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


def test_overlord_fast_unmasked_draw_over_center_emblem_and_masked_on_player_overlap(vm: TradAmsVM) -> None:
    """Verify Overlord uses fast unmasked draw over center emblem when clear of player, and masked draw on player overlap."""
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
    zero_vram = _cpc_vram_addr(zero_x, zero_y)

    # Case 1: Player clear of Overlord -> fast unmasked draw overwrites 0xFF with 0x00
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_unmasked = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0x00
    assert t_unmasked < 20_000

    # Case 2: Player overlaps Overlord -> masked draw preserves 0xFF under transparent 0x00 sprite byte
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_masked = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0xFF
    assert t_masked > t_unmasked


def _mode1_mask(byte: int) -> int:
    return (~(byte | ((byte >> 4) | ((byte & 0x0F) << 4)))) & 0xFF


def _make_12x48_masked_pattern() -> bytes:
    """Build deterministic 12x48 sprite data mixing transparent 0x00, partial, and solid Mode 1 bytes."""
    data = bytearray()
    for row in range(48):
        for col in range(12):
            idx = row * 12 + col
            if idx % 5 == 0:
                data.append(0x00)
            elif idx % 3 == 0:
                data.append(0x88 if (row & 1) == 0 else 0x55)
            else:
                val = (row * 29 + col * 43 + 7) & 0xFF
                data.append(val if val != 0 else 0x0F)
    return bytes(data)


def _reference_masked_blit_12x48(vram_init: bytes, sprite: bytes, x: int, y: int) -> bytes:
    out = bytearray(vram_init)
    pos = 0
    for row in range(48):
        row_y = y + row
        for col in range(12):
            s = sprite[pos]
            pos += 1
            if s != 0:
                offset = _cpc_vram_addr(x + col, row_y) - VRAM_BASE
                out[offset] = (out[offset] & _mode1_mask(s)) | s
    return bytes(out)


@pytest.mark.parametrize("x,y", [(34, 76), (34, 79), (34, 80), (40, 149), (12, 24), (12, 31)])
def test_draw_sprite_masked_at_asm_width12_parity_and_cycles(x: int, y: int) -> None:
    """Verify _dsm_row_exact12 matches Mode 1 masked reference across char wraps and page crossings, preserves IX/IY, and meets T-state budget."""
    pattern = _make_12x48_masked_pattern()
    spr_addr = 0xB400
    bg = bytes(((i * 37 + 0x5A) & 0xFF) for i in range(VRAM_SIZE))

    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    vm.write_bytes(VRAM_BASE, bg)
    vm.write_bytes(spr_addr, pattern)

    t_states = vm.call(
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
    expected = _reference_masked_blit_12x48(bg, pattern, x, y)
    assert vm.read_bytes(VRAM_BASE, VRAM_SIZE) == expected
    assert t_states < 36_000


def test_moved_boss_odd_hit_flash_skips_duplicate_clean_while_stationary_erases(vm: TradAmsVM) -> None:
    """Verify odd hit-flash ticks skip a second clean_last_position_entity for moved bosses while still erasing stationary bosses."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl

    # Case 1: Moved boss on odd hit-flash tick (6 & 2 != 0)
    # Old pos (34, 76) has sprite bytes; new pos (36, 76) has sentinel floor byte at col 11 (x=47, y=76)
    vm.write_entity(pos_addr, x=36, w=12, lx=34, y=76, h=48, ly=76)
    old_vram = _cpc_vram_addr(34, 76)
    new_sentinel_vram = _cpc_vram_addr(47, 76)
    vm.write_u8(old_vram, 0xAA)
    vm.write_u8(new_sentinel_vram, 0x55)
    vm.write_u8(vm.addr("enemy_hit_flash"), 6)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)

    vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(old_vram) == 0x00
    assert vm.read_u8(new_sentinel_vram) == 0x55
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Even if another entity re-dirties slot 0 before draw_all_enemies_asm, no duplicate clean occurs
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_draw = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(new_sentinel_vram) == 0x55
    assert t_draw < 2_000

    # Case 2: Stationary boss on odd hit-flash tick (6 & 2 != 0) still erases in draw_all_enemies_asm
    vm.write_entity(pos_addr, x=36, w=12, lx=36, y=76, h=48, ly=76)
    vm.write_u8(new_sentinel_vram, 0x55)
    vm.write_u8(vm.addr("enemy_hit_flash"), 6)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("clean_moved_enemies_asm")
    vm.call("draw_all_enemies_asm")
    assert vm.read_u8(new_sentinel_vram) == 0x00


def test_moved_boss_even_hit_flash_uses_fast_draw_when_clear_and_defers_on_overlap(vm: TradAmsVM) -> None:
    """Verify moved boss on even hit-flash tick uses _cme_fast_draw (_dsa_12) when non-overlapping and defers to masked draw on overlap."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    def_addr = vm.addr("all_defined_enemies")
    spr_ptr = (vm.read_u8(def_addr + 1) << 8) | vm.read_u8(def_addr + 2)
    spr_bytes = vm.read_bytes(spr_ptr, 12 * 48)
    zero_idx = spr_bytes.index(0x00)
    zero_col = zero_idx % 12
    zero_row = zero_idx // 12

    # Case 1: Clear of player, even hit-flash tick (5 & 2 == 0) -> fast unmasked draw in clean_moved_enemies_asm
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.write_entity(pos_addr, x=36, w=12, lx=34, y=76, h=48, ly=76)
    zero_vram = _cpc_vram_addr(36 + zero_col, 76 + zero_row)
    vm.write_u8(zero_vram, 0xFF)
    vm.write_u8(vm.addr("enemy_hit_flash"), 5)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)

    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert vm.read_u8(zero_vram) == 0x00
    t_draw_idle = vm.call("draw_all_enemies_asm")
    assert t_draw_idle < 500

    # Case 2: Overlapping player, even hit-flash tick (5 & 2 == 0) -> deferred to draw_all_enemies_asm masked draw
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=100, h=16, lx=40, ly=100)
    vm.write_entity(pos_addr, x=36, w=12, lx=34, y=76, h=48, ly=76)
    vm.write_u8(vm.addr("enemy_hit_flash"), 5)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)

    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0x01
    # Simulate background/floor repaint between clean_moved_enemies_asm and draw_all_enemies_asm
    vm.write_u8(zero_vram, 0xFF)
    vm.call("draw_all_enemies_asm")
    assert vm.read_u8(zero_vram) == 0xFF

