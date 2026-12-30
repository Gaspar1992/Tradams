"""Regression tests for unrolled masked blitters (widths 2, 3, 6) and width-6 fast erase."""

import pytest
from z80_harness import TradAmsVM

VRAM_BASE = 0xC000
VRAM_SIZE = 0x4000


def _cpc_vram_addr(x: int, y: int) -> int:
    return VRAM_BASE + (y >> 3) * 80 + (y & 7) * 0x800 + x


def _mode1_mask(byte: int) -> int:
    return (~(byte | ((byte >> 4) | ((byte & 0x0F) << 4)))) & 0xFF


def _make_masked_pattern(width: int, height: int) -> bytes:
    """Build deterministic sprite data mixing transparent 0x00, partial, and solid Mode 1 bytes."""
    data = bytearray()
    for row in range(height):
        for col in range(width):
            idx = row * width + col
            if idx % 5 == 0:
                data.append(0x00)
            elif idx % 3 == 0:
                data.append(0x88 if (row & 1) == 0 else 0x55)
            else:
                val = ((row * 29 + col * 43 + 7) & 0xFF)
                data.append(val if val != 0 else 0x0F)
    return bytes(data)


def _reference_masked_blit(
    vram_init: bytes, sprite: bytes, x: int, y: int, width: int, height: int
) -> bytes:
    out = bytearray(vram_init)
    pos = 0
    for row in range(height):
        row_y = y + row
        for col in range(width):
            s = sprite[pos]
            pos += 1
            if s != 0:
                offset = _cpc_vram_addr(x + col, row_y) - VRAM_BASE
                out[offset] = (out[offset] & _mode1_mask(s)) | s
    return bytes(out)


@pytest.mark.parametrize(
    "width,height,t_ceiling",
    [
        (6, 16, 6_600),
        (4, 16, 4_800),
        (3, 12, 3_000),
        (2, 8, 1_650),
    ],
)
@pytest.mark.parametrize("x,y", [(12, 76), (12, 79), (12, 80), (40, 149)])
def test_draw_sprite_masked_at_asm_unrolled_widths_parity_and_cycles(
    width: int, height: int, t_ceiling: int, x: int, y: int
) -> None:
    """Verify unrolled width-6, width-4, width-3, and width-2 masked blitters match Mode 1 reference, preserve IX/IY, and meet T-state ceilings."""
    pattern = _make_masked_pattern(width, height)
    spr_addr = 0x9000
    bg = bytes(((i * 37 + 0x5A) & 0xFF) for i in range(VRAM_SIZE))

    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    vm.write_bytes(VRAM_BASE, bg)
    vm.write_bytes(spr_addr, pattern)

    t_states = vm.call(
        "draw_sprite_masked_at_asm",
        c=x,
        b=y,
        e=width,
        d=height,
        hl=spr_addr,
        ix=0xABCD,
        iy=0x1357,
    )

    assert vm.cpu.ix == 0xABCD
    assert vm.cpu.iy == 0x1357
    expected = _reference_masked_blit(bg, pattern, x, y, width, height)
    assert vm.read_bytes(VRAM_BASE, VRAM_SIZE) == expected
    assert t_states < t_ceiling


@pytest.mark.parametrize("x,y", [(12, 76), (12, 79), (12, 80), (40, 149)])
def test_clean_last_position_vram_only_width6_matches_cpct_and_is_faster(x: int, y: int) -> None:
    """Verify width-6 fast erase matches cpct_drawSolidBox_asm byte-for-byte across char rows, preserves IX/IY, and beats fallback."""
    ent_addr = 0x9000

    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    vm_fast.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)
    vm_fast.write_entity(ent_addr, x=x, w=6, y=y, h=16, lx=x, ly=y)

    t_fast = vm_fast.call("clean_last_position_vram_only_asm", hl=ent_addr, ix=0xBEEF, iy=0xCAFE)
    assert vm_fast.cpu.ix == 0xBEEF
    assert vm_fast.cpu.iy == 0xCAFE

    vm_ref.call("fast_get_screen_ptr_asm", c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    t_ref = vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=0, bc=(16 << 8) | 6)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)
    assert t_fast < t_ref
    assert t_fast < 2_200


@pytest.mark.parametrize("width,height", [(1, 8), (5, 10), (7, 10)])
def test_draw_sprite_masked_at_asm_generic_widths_remain_intact(width: int, height: int) -> None:
    """Verify unspecialized widths (1, 5, 7) still route through _dsm_row_generic with exact VRAM parity."""
    x, y = 20, 79
    pattern = _make_masked_pattern(width, height)
    spr_addr = 0x9000
    bg = b"\x5A" * VRAM_SIZE

    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    vm.write_bytes(VRAM_BASE, bg)
    vm.write_bytes(spr_addr, pattern)

    vm.call(
        "draw_sprite_masked_at_asm",
        c=x,
        b=y,
        e=width,
        d=height,
        hl=spr_addr,
        ix=0x2468,
        iy=0x1359,
    )

    assert vm.cpu.ix == 0x2468
    assert vm.cpu.iy == 0x1359
    expected = _reference_masked_blit(bg, pattern, x, y, width, height)
    assert vm.read_bytes(VRAM_BASE, VRAM_SIZE) == expected
