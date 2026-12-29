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
