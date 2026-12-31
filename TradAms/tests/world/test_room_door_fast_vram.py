"""Unit and benchmark tests for fast VRAM helper reuse in room.s and door.s."""

import re
import pytest

from z80_harness import ROOT_DIR, TradAmsVM

VRAM_BASE = 0xC000
VRAM_SIZE = 0x4000

DOOR_POSITIONS = {
    0: (0x24, 0xB8),  # DOWN  8x16
    1: (0x24, 0x18),  # UP    8x16 (V-flipped)
    2: (0x4C, 0x58),  # RIGHT 4x32
    3: (0x00, 0x58),  # LEFT  4x32
}

DOOR_SPEC = {
    0: (8, 16, "TRADAMS_DOWN_DOOR_1", "TRADAMS_DOWN_DOOR_5", False),
    1: (8, 16, "TRADAMS_DOWN_DOOR_1", "TRADAMS_DOWN_DOOR_5", True),
    2: (4, 32, "TRADAMS_RIGHT_DOOR_1", "TRADAMS_RIGHT_DOOR_5", False),
    3: (4, 32, "TRADAMS_LEFT_DOOR_1", "TRADAMS_LEFT_DOOR_5", False),
}

CRACK_STROKES = (
    (1, 2, 2, 3, 0xFF),
    (2, 5, 2, 4, 0x00),
    (1, 9, 2, 3, 0xFF),
    (0, 6, 1, 2, 0x0F),
)


def _strip_comments(asm_text: str) -> str:
    return "\n".join(line.split(";", 1)[0] for line in asm_text.splitlines())


def test_room_and_door_sources_use_fast_vram_helpers() -> None:
    """Verify room.s and door.s removed generic CPCtelera calls and call shared fast helpers."""
    room_code = _strip_comments((ROOT_DIR / "src" / "world" / "room.s").read_text(encoding="utf-8"))
    door_code = _strip_comments((ROOT_DIR / "src" / "world" / "door.s").read_text(encoding="utf-8"))

    assert not re.search(r"\bcpct_getScreenPtr_asm\b", room_code)
    assert not re.search(r"\bcpct_drawSprite_asm\b", room_code)
    assert re.search(r"\bfast_get_screen_ptr_asm\b", room_code)
    assert re.search(r"\bdraw_sprite_4w_vram_asm\b", room_code)

    assert not re.search(r"\bcpct_getScreenPtr_asm\b", door_code)
    assert not re.search(r"\bcpct_drawSolidBox_asm\b", door_code)
    assert re.search(r"\bfast_get_screen_ptr_asm\b", door_code)
    assert re.search(r"\bdraw_sprite_4w_vram_asm\b", door_code)
    assert re.search(r"\bdraw_solid_box_at_asm\b", door_code)


@pytest.mark.parametrize("use_lut", [False, True])
@pytest.mark.parametrize(
    ("x", "y", "tile_idx"),
    [
        (0x24, 0x18, 0),  # top door wall patch slot
        (0x28, 0xB8, 1),  # bottom door wall patch slot
        (0x00, 0x58, 3),  # left vertical wall slot
        (0x4C, 0x68, 4),  # right vertical wall slot
        (0x10, 0x18, 7),  # wall LED / perimeter tile
    ],
)
def test_draw_room_tile_vram_equivalence_and_preserves_ix_iy(
    use_lut: bool, x: int, y: int, tile_idx: int
) -> None:
    """Verify draw_room_tile matches cpct_getScreenPtr_asm + cpct_drawSprite_asm byte-for-byte and preserves IX/IY."""
    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm_fast.call("init_mask_lut_asm")
    else:
        vm_fast.write_u8(vm_fast.addr("mask_lut_ready"), 0)

    tile_table = vm_fast.addr("TRADAMS_TILE_SET")
    lo = vm_fast.read_u8(tile_table + tile_idx * 2)
    hi = vm_fast.read_u8(tile_table + tile_idx * 2 + 1)
    tile_ptr = lo | (hi << 8)

    vm_fast.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x5A" * VRAM_SIZE)

    vm_fast.call("draw_room_tile", b=y, c=x, hl=tile_ptr, ix=0x1234, iy=0x5678)
    assert vm_fast.cpu.ix == 0x1234
    assert vm_fast.cpu.iy == 0x5678

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, b=y, c=x)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSprite_asm", hl=tile_ptr, de=scr_ptr, b=16, c=4)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


@pytest.mark.parametrize("use_lut", [False, True])
@pytest.mark.parametrize("door_dir", [0, 1, 2, 3])
@pytest.mark.parametrize("door_state", [0, 1])
def test_draw_door_room_vram_equivalence_and_preserves_ix_iy(
    use_lut: bool, door_dir: int, door_state: int
) -> None:
    """Verify draw_door_room matches baseline CPCtelera output for all 4 directions (open & closed) and preserves IX/IY."""
    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm_fast.call("init_mask_lut_asm")
    else:
        vm_fast.write_u8(vm_fast.addr("mask_lut_ready"), 0)

    vm_fast.call("init_doors_sprites_asm")
    vm_ref.call("init_doors_sprites_asm")

    vm_fast.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\xA5" * VRAM_SIZE)

    vm_fast.call("draw_door_room", b=door_dir, c=door_state, ix=0xBEEF, iy=0xCAFE)
    assert vm_fast.cpu.ix == 0xBEEF
    assert vm_fast.cpu.iy == 0xCAFE

    x, y = DOOR_POSITIONS[door_dir]
    w, h, closed_sym, open_sym, vflip = DOOR_SPEC[door_dir]
    spr_addr = vm_ref.addr(open_sym if door_state == 1 else closed_sym)

    if vflip:
        raw = vm_ref.read_bytes(spr_addr, w * h)
        flipped = b"".join(raw[(h - 1 - row) * w : (h - row) * w] for row in range(h))
        scratch = 0x9000
        vm_ref.write_bytes(scratch, flipped)
        spr_addr = scratch

    vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, b=y, c=x)
    scr_ptr = vm_ref.cpu.hl
    vm_ref.call("cpct_drawSprite_asm", hl=spr_addr, de=scr_ptr, b=h, c=w)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


@pytest.mark.parametrize("use_lut", [False, True])
@pytest.mark.parametrize("wall_dir", [0, 1, 2, 3])
def test_draw_secret_wall_crack_vram_equivalence_and_preserves_ix_iy(
    use_lut: bool, wall_dir: int
) -> None:
    """Verify draw_secret_wall_crack_asm matches cpct_getScreenPtr_asm + cpct_drawSolidBox_asm and preserves IX/IY."""
    vm_fast = TradAmsVM()
    vm_ref = TradAmsVM()

    if use_lut:
        vm_fast.call("init_mask_lut_asm")
    else:
        vm_fast.write_u8(vm_fast.addr("mask_lut_ready"), 0)

    vm_fast.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)
    vm_ref.write_bytes(VRAM_BASE, b"\x3C" * VRAM_SIZE)

    vm_fast.write_u8(vm_fast.addr("glitch_room_active"), 0)
    vm_fast.write_u8(vm_fast.addr("actual_room"), 7)
    vm_fast.write_u8(vm_fast.addr("secret_wall_room"), 7)
    vm_fast.write_u8(vm_fast.addr("secret_wall_opened"), 0)
    vm_fast.write_u8(vm_fast.addr("secret_wall_dir"), wall_dir)

    vm_fast.call("draw_secret_wall_crack_asm", ix=0x2468, iy=0x1357)
    assert vm_fast.cpu.ix == 0x2468
    assert vm_fast.cpu.iy == 0x1357

    base_x, base_y = DOOR_POSITIONS[wall_dir]
    for dx, dy, w, h, color in CRACK_STROKES:
        vm_ref.call("cpct_getScreenPtr_asm", de=VRAM_BASE, b=base_y + dy, c=base_x + dx)
        scr_ptr = vm_ref.cpu.hl
        vm_ref.call("cpct_drawSolidBox_asm", de=scr_ptr, a=color, b=h, c=w)

    assert vm_fast.read_bytes(VRAM_BASE, VRAM_SIZE) == vm_ref.read_bytes(VRAM_BASE, VRAM_SIZE)


def test_perf_fast_vram_helpers_regression_bounds() -> None:
    """Verify T-state budgets stay well below generic CPCtelera baselines (fails if reverted)."""
    vm = TradAmsVM()
    vm.call("init_mask_lut_asm")
    vm.call("init_doors_sprites_asm")

    # Baseline draw_room_tile (cpct_getScreenPtr + cpct_drawSprite): 2,521 T
    # Fast helper (fast_get_screen_ptr_asm + draw_sprite_4w_vram_asm): ~2,128 T
    t_tile = vm.call("draw_room_tile", b=0x18, c=0x24, hl=vm.addr("TRADAMS_TILE_4"))
    assert t_tile < 2_200, f"draw_room_tile regressed to {t_tile} T (baseline 2,521 T)"

    # Baseline 4x32 side doors (RIGHT/LEFT): 5,512..5,583 T
    # Fast helper (fast_get_screen_ptr_asm + draw_sprite_4w_vram_asm): ~4,829..4,900 T
    for d in (2, 3):
        for state in (0, 1):
            t_side = vm.call("draw_door_room", b=d, c=state)
            assert t_side < 5_000, (
                f"draw_door_room dir={d} state={state} regressed to {t_side} T (baseline >= 5,512 T)"
            )

    # Baseline 8x16 DOWN door: 4,146 T (closed) / 4,192 T (open)
    # Fast screen ptr saves ~63 T -> ~4,083 T (closed) / ~4,129 T (open)
    t_down_closed = vm.call("draw_door_room", b=0, c=0)
    t_down_open = vm.call("draw_door_room", b=0, c=1)
    assert t_down_closed < 4_120, f"DOWN closed door regressed to {t_down_closed} T (baseline 4,146 T)"
    assert t_down_open < 4_170, f"DOWN open door regressed to {t_down_open} T (baseline 4,192 T)"

    # Baseline _dswc_crack (4x cpct_getScreenPtr + cpct_drawSolidBox): 2,692 T
    # Fast helper (4x draw_solid_box_at_asm): ~2,390..2,414 T
    vm.write_u8(vm.addr("glitch_room_active"), 0)
    vm.write_u8(vm.addr("actual_room"), 5)
    vm.write_u8(vm.addr("secret_wall_room"), 5)
    vm.write_u8(vm.addr("secret_wall_opened"), 0)
    for d in range(4):
        vm.write_u8(vm.addr("secret_wall_dir"), d)
        t_crack = vm.call("draw_secret_wall_crack_asm")
        assert t_crack < 2_500, (
            f"draw_secret_wall_crack_asm dir={d} regressed to {t_crack} T (baseline 2,692 T)"
        )
