"""Unit tests for shared draw_solid_box_at_asm and clear_solid_box_at_asm helpers in core/Tools.s."""

import pytest

from z80_harness import TradAmsVM

VRAM_BASE = 0xC000
VRAM_SIZE = 0x4000


def test_clear_solid_box_is_one_byte_fallthrough_into_draw() -> None:
    """Verify clear_solid_box_at_asm is a 1-byte `xor a` entry point falling through to draw_solid_box_at_asm."""
    vm = TradAmsVM()
    clear_addr = vm.addr("clear_solid_box_at_asm")
    draw_addr = vm.addr("draw_solid_box_at_asm")
    assert draw_addr - clear_addr == 1
    assert vm.read_u8(clear_addr) == 0xAF  # Z80 opcode for `xor a`


@pytest.mark.parametrize(
    "x,y,w,h,color",
    [
        (10, 112, 62, 66, 0x0F),
        (24, 13, 17, 4, 0xFF),
        (39, 46, 1, 14, 0x80),
        (34, 94, 12, 10, 0xF0),
    ],
)
def test_draw_solid_box_at_asm_matches_cpct_and_preserves_ix_iy(
    x: int, y: int, w: int, h: int, color: int
) -> None:
    """Verify draw_solid_box_at_asm matches cpct_getScreenPtr_asm + cpct_drawSolidBox_asm and preserves IX/IY."""
    vm_helper = TradAmsVM()
    vm_ref = TradAmsVM()

    vm_helper.write_bytes(VRAM_BASE, b"\x55" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x55" * VRAM_SIZE)

    vm_helper.call(
        "draw_solid_box_at_asm",
        c=x,
        b=y,
        e=w,
        d=h,
        a=color,
        ix=0x1234,
        iy=0x5678,
    )
    assert vm_helper.cpu.ix == 0x1234
    assert vm_helper.cpu.iy == 0x5678

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=color, bc=(h << 8) | w)

    assert vm_helper.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


@pytest.mark.parametrize(
    "x,y,w,h",
    [
        (2, 12, 38, 6),
        (24, 58, 32, 84),
        (40, 0, 2, 8),
    ],
)
def test_clear_solid_box_at_asm_clears_regardless_of_a_and_preserves_ix_iy(
    x: int, y: int, w: int, h: int
) -> None:
    """Verify clear_solid_box_at_asm clears with 0x00 regardless of initial A and preserves IX/IY."""
    vm_helper = TradAmsVM()
    vm_ref = TradAmsVM()

    vm_helper.write_bytes(VRAM_BASE, b"\xAA" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\xAA" * VRAM_SIZE)

    vm_helper.call(
        "clear_solid_box_at_asm",
        c=x,
        b=y,
        e=w,
        d=h,
        a=0xFF,
        ix=0xBEEF,
        iy=0xCAFE,
    )
    assert vm_helper.cpu.ix == 0xBEEF
    assert vm_helper.cpu.iy == 0xCAFE

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=0, bc=(h << 8) | w)

    assert vm_helper.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


@pytest.mark.parametrize("use_lut", [False, True])
@pytest.mark.parametrize(
    "x,y,w,h,color",
    [
        (48, 0, 1, 8, 0xFF),       # width 1, top band
        (79, 7, 1, 2, 0x0F),       # width 1, 8-line boundary wrap at right edge
        (40, 6, 2, 4, 0xF0),       # width 2, 8-line boundary wrap
        (43, 12, 5, 8, 0xAA),      # width 5, crosses char row 1 -> 2
        (24, 23, 32, 4, 0xFF),     # width 32, crosses char row 2 -> 3 (page boundary)
        (2, 192, 38, 8, 0x55),     # width 38, bottom character row (Y=192..199)
        (40, 188, 38, 12, 0x00),   # width 38, crosses char row 23 -> 24 to Y=199
    ],
)
def test_draw_solid_box_lut_and_fallback_parity_across_widths_and_y(
    use_lut: bool, x: int, y: int, w: int, h: int, color: int
) -> None:
    """Verify byte-identical Mode 1 VRAM across widths 1, 2, 5, 32, 38 and Y=0..199 with/without LUT."""
    vm_helper = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm_helper.call("init_mask_lut_asm")
    else:
        vm_helper.write_u8(vm_helper.addr("mask_lut_ready"), 0)

    vm_helper.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)

    vm_helper.call(
        "draw_solid_box_at_asm",
        c=x,
        b=y,
        e=w,
        d=h,
        a=color,
        ix=0x2468,
        iy=0x1357,
    )
    assert vm_helper.cpu.ix == 0x2468
    assert vm_helper.cpu.iy == 0x1357

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=color, bc=(h << 8) | w)

    assert vm_helper.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


def test_draw_solid_box_wide_over_64_bytes() -> None:
    """Verify draw_solid_box_at_asm handles width > 64 (e.g. 72-byte wall shadow) without hanging."""
    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    vm.write_bytes(VRAM_BASE, b"\x00" * VRAM_SIZE)
    vm.call("draw_solid_box_at_asm", c=4, b=40, e=72, d=2, a=0xA0, ix=0x1111, iy=0x2222)
    assert vm.cpu.ix == 0x1111
    assert vm.cpu.iy == 0x2222
    for yy in (40, 41):
        assert vm.read_bytes(vm.cpc_vram_addr(4, yy), 72) == bytes([0xA0] * 72)
        assert vm.read_u8(vm.cpc_vram_addr(3, yy)) == 0x00
        assert vm.read_u8(vm.cpc_vram_addr(76, yy)) == 0x00


def test_draw_solid_box_tstate_regression_with_lut() -> None:
    """Verify VRAM LUT draw_solid_box_at_asm avoids cpct_getScreenPtr_asm and reduces T-states."""
    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    cpct_ptr = vm.addr("cpct_getScreenPtr_asm")
    vm.cpu.set_breakpoint(cpct_ptr)
    try:
        t_1x8 = vm.call("draw_solid_box_at_asm", c=48, b=0, e=1, d=8, a=0x00)
        t_2x8 = vm.call("draw_solid_box_at_asm", c=40, b=0, e=2, d=8, a=0x00)
        t_5x8 = vm.call("draw_solid_box_at_asm", c=43, b=0, e=5, d=8, a=0x00)
        t_32x4 = vm.call("draw_solid_box_at_asm", c=24, b=13, e=32, d=4, a=0xFF)
        t_38x6 = vm.call("draw_solid_box_at_asm", c=2, b=12, e=38, d=6, a=0x00)
    finally:
        vm.cpu.clear_breakpoint(cpct_ptr)

    assert t_1x8 < 600, f"1x8 solid box took {t_1x8}T (expected <600T)"
    assert t_2x8 < 750, f"2x8 solid box took {t_2x8}T (expected <750T)"
    assert t_5x8 < 1_250, f"5x8 solid box took {t_5x8}T (expected <1250T)"
    assert t_32x4 < 2_150, f"32x4 solid box took {t_32x4}T (expected <2150T)"
    assert t_38x6 < 3_600, f"38x6 solid box took {t_38x6}T (expected <3600T)"

