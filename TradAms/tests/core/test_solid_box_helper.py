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


@pytest.mark.parametrize("use_lut", [False, True])
def test_draw_solid_box_boss_bar_widths_and_wide_72_parity(use_lut: bool) -> None:
    """Verify boss-bar widths (w=1..32, h=4) and wide (w=72) char-row wrap match CPCtelera byte-for-byte."""
    vm_helper = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm_helper.call("init_mask_lut_asm")
    else:
        vm_helper.write_u8(vm_helper.addr("mask_lut_ready"), 0)

    # Sweep all boss HP bar widths w=1..32, h=4 at (24, 13)
    for w in range(1, 33):
        color = 0xFF if (w & 1) else 0xF0
        vm_helper.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
        vm_ref.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
        vm_helper.call("draw_solid_box_at_asm", c=24, b=13, e=w, d=4, a=color, ix=0x1122, iy=0x3344)
        assert vm_helper.cpu.ix == 0x1122
        assert vm_helper.cpu.iy == 0x3344
        vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=24, b=13)
        vm_ref.call("cpct_drawSolidBox_asm", de=vm_ref.cpu.hl, a=color, bc=(4 << 8) | w)
        assert vm_helper.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE), (
            f"Boss-bar solid box mismatch for w={w}, use_lut={use_lut}"
        )

    # Wide 72-byte box crossing an 8-line character-row boundary (y=46..49).
    # CPCtelera's cpct_drawSolidBox_asm only supports width <= 64, so split the reference into 36 + 36.
    vm_helper.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)
    vm_helper.call("draw_solid_box_at_asm", c=4, b=46, e=72, d=4, a=0xA0, ix=0x5566, iy=0x7788)
    assert vm_helper.cpu.ix == 0x5566
    assert vm_helper.cpu.iy == 0x7788
    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=4, b=46)
    vm_ref.call("cpct_drawSolidBox_asm", de=vm_ref.cpu.hl, a=0xA0, bc=(4 << 8) | 36)
    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=40, b=46)
    vm_ref.call("cpct_drawSolidBox_asm", de=vm_ref.cpu.hl, a=0xA0, bc=(4 << 8) | 36)
    assert vm_helper.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


@pytest.mark.parametrize(
    "x,y,h",
    [
        (38, 96, 16),   # standard aligned exit-stairs slot
        (38, 92, 16),   # crosses two 8-line character-row boundaries
        (28, 99, 16),   # unaligned Y crossing char rows
        (76, 184, 16),  # right edge & bottom band wrap
        (0, 7, 2),      # minimal wrap across char row 0 -> 1
    ],
)
def test_draw_sprite_4w_vram_asm_matches_cpct_and_preserves_ix_iy(x: int, y: int, h: int) -> None:
    """Verify exported draw_sprite_4w_vram_asm matches cpct_drawSprite_asm byte-for-byte."""
    sprite_bytes = bytes(((i * 37 + 13) & 0xFF) for i in range(4 * h))
    sprite_addr = 0xB900  # High-RAM scratch above WORLD_SPRITES_END (0xB85C), below stack reserve (0xBE00)

    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()
    vm_fast.write_bytes(VRAM_BASE, b"\x55" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x55" * VRAM_SIZE)
    vm_fast.write_bytes(sprite_addr, sprite_bytes)
    vm_ref.write_bytes(sprite_addr, sprite_bytes)

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=x, b=y)
    scr_ptr = vm_ref.cpu.hl

    t_fast = vm_fast.call(
        "draw_sprite_4w_vram_asm",
        de=scr_ptr,
        hl=sprite_addr,
        b=h,
        ix=0xABCD,
        iy=0xEF01,
    )
    assert vm_fast.cpu.ix == 0xABCD
    assert vm_fast.cpu.iy == 0xEF01

    t_ref = vm_ref.call("cpct_drawSprite_asm", de=scr_ptr, hl=sprite_addr, bc=(h << 8) | 4)
    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)
    assert t_fast < t_ref, f"draw_sprite_4w_vram_asm ({t_fast}T) was not faster than cpct_drawSprite_asm ({t_ref}T)"


def _parse_stairs_sprite_bytes() -> bytes:
    """Extract the 64-byte 4x16 Stairs sprite definition from TradAms/src/world/exitlevel.s."""
    import re
    from z80_harness import ROOT_DIR

    src = (ROOT_DIR / "src" / "world" / "exitlevel.s").read_text(encoding="utf-8")
    m = re.search(r"Stairs:\s*(.*?)\nset_stairs::", src, re.DOTALL)
    assert m is not None, "Stairs sprite label not found in src/world/exitlevel.s"
    vals = [int(tok, 16) for tok in re.findall(r"#0x([0-9A-Fa-f]{2})", m.group(1))]
    assert len(vals) == 64, f"Expected 64 bytes for 4x16 Stairs sprite, found {len(vals)}"
    return bytes(vals)


@pytest.mark.parametrize("use_lut", [False, True])
@pytest.mark.parametrize(
    "x,y",
    [
        (38, 96),   # aligned candidate slot
        (38, 92),   # crosses char-row boundaries at Y=96 and Y=104
        (28, 99),   # unaligned Y crossing char rows
        (48, 184),  # bottom band boundary wrap
    ],
)
def test_draw_stairs_asm_matches_cpct_and_avoids_cpct_draw_sprite(
    use_lut: bool, x: int, y: int
) -> None:
    """Verify draw_stairs_asm matches cpct_drawSprite_asm byte-for-byte, skips cpct_drawSprite_asm, and saves T-states."""
    stairs_bytes = _parse_stairs_sprite_bytes()
    sprite_scratch = 0xB900

    vm = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm.call("init_mask_lut_asm")
    else:
        vm.write_u8(vm.addr("mask_lut_ready"), 0)

    vm.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_ref.write_bytes(sprite_scratch, stairs_bytes)

    exit_addr = vm.addr("exit_position")
    vm.write_bytes(exit_addr, [x, 4, x, y, 16, y])
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_u8(vm.addr("dirty_groups"), 0x08)

    cpct_draw_sprite = vm.addr("cpct_drawSprite_asm")
    vm.cpu.set_breakpoint(cpct_draw_sprite)
    try:
        t_stairs = vm.call("draw_stairs_asm", ix=0x1357, iy=0x2468)
    finally:
        vm.cpu.clear_breakpoint(cpct_draw_sprite)

    assert vm.cpu.ix == 0x1357
    assert vm.cpu.iy == 0x2468
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x08) == 0

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, c=x, b=y)
    scr_ptr = vm_ref.cpu.hl
    t_cpct_sprite = vm_ref.call("cpct_drawSprite_asm", de=scr_ptr, hl=sprite_scratch, bc=0x1004)

    assert vm.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)
    if use_lut:
        assert t_stairs < t_cpct_sprite, (
            f"draw_stairs_asm with LUT ({t_stairs}T) should beat bare cpct_drawSprite_asm ({t_cpct_sprite}T)"
        )


