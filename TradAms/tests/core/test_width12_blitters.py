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
