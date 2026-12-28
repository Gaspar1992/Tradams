"""Memory layout tests verifying Low-RAM ceiling and High-RAM buffer boundaries."""

import re

from z80_harness import (
    BIN_PATH,
    LOAD_ADDR,
    LOW_RAM_CEILING,
    NOI_PATH,
    ROOT_DIR,
    STACK_TOP,
    load_symbols,
)

EXT_OBJ_SPRITE_SYMBOLS = (
    "SPR_CPU_OVERCLOCK",
    "SPR_TURBO_BUS",
    "SPR_CAP_BANK",
    "SPR_LONG_TRACE",
    "SPR_Q_KEYRING",
    "SPR_MINE_CLUSTER",
    "SPR_HYPER_CLOCK",
    "SPR_BIT_VAULT",
    "SPR_RAILGUN_CORE",
    "SPR_MORTAR_ARC",
    "SPR_RICOCHET_COIL",
    "SPR_TITAN_CORE",
    "SPR_PLASMA_AMP",
    "SPR_ZEROWAIT_BUS",
    "SPR_PRISM_LENS",
    "SPR_ARTILLERY_CORE",
    "SPR_OMEGA_CAP",
    "SPR_NOVA_DRIVER",
    "SPR_QUANTUM_BUS",
    "SPR_PHANTOM_CORE",
    "SPR_SYNC_CRYSTAL",
    "SPR_SURGE_CELL",
    "SPR_HEX_CACHE",
    "SPR_APEX_SHIELD",
)

EXT_OBJ_START = 0xAD80
EXT_OBJ_END = 0xB380  # exclusive (0xAD80..0xB37F, 24 x 64 B = 1,536 B)
DOOR_SPR_START = 0xA600
DOOR_SPR_END = 0xAD80  # exclusive (0xA600..0xAD7F, 15 x 128 B = 1,920 B)
STACK_RESERVE_START = 0xBF00  # 256 B reserve below SP = 0xC000


def test_binary_fits_below_low_ram_ceiling() -> None:
    """Verify authoritative LOW_RAM_CEILING matches MODE1_MASK_LUT_HI and binary stays below 0x9700."""
    assert LOW_RAM_CEILING == 0x9700

    tools_src = (ROOT_DIR / "src" / "core" / "Tools.s").read_text(encoding="utf-8")
    m = re.search(r"^\s*MODE1_MASK_LUT_HI\s*=\s*#?(0x[0-9a-fA-F]+|\d+)", tools_src, re.MULTILINE)
    assert m is not None, "MODE1_MASK_LUT_HI definition not found in src/core/Tools.s"
    assert (int(m.group(1), 0) << 8) == LOW_RAM_CEILING

    end_addr = LOAD_ADDR + len(BIN_PATH.read_bytes())
    assert end_addr < LOW_RAM_CEILING, (
        f"Binary end address 0x{end_addr:04X} reached or crossed Low-RAM ceiling 0x{LOW_RAM_CEILING:04X}"
    )


def test_extended_object_sprites_sit_in_high_ram_without_overlap() -> None:
    """Verify SPR_CPU_OVERCLOCK..SPR_APEX_SHIELD occupy 0xAD80..0xB37F with no door or stack overlap."""
    syms = load_symbols(NOI_PATH)

    for idx, sym in enumerate(EXT_OBJ_SPRITE_SYMBOLS):
        assert sym in syms, f"Missing exported sprite symbol {sym} in {NOI_PATH}"
        expected = EXT_OBJ_START + idx * 64
        actual = syms[sym]
        assert actual == expected, f"{sym} at 0x{actual:04X}, expected 0x{expected:04X}"

    ext_start = syms["SPR_CPU_OVERCLOCK"]
    ext_end = syms["SPR_APEX_SHIELD"] + 64
    assert ext_start == EXT_OBJ_START
    assert ext_end == EXT_OBJ_END

    # Must not overlap door sprites (0xA600..0xAD7F)
    door_start = syms["TRADAMS_DOWN_DOOR_1"]
    door_end = syms["TRADAMS_LEFT_DOOR_5"] + 128
    assert (door_start, door_end) == (DOOR_SPR_START, DOOR_SPR_END)
    assert ext_start >= door_end

    # Must not overlap stack reserve (0xBF00..0xBFFF) and must leave >= 3,200 B below SP = 0xC000
    assert ext_end <= STACK_RESERVE_START
    assert STACK_TOP - ext_end >= 3200


def test_no_noi_symbols_in_reclaimed_0x9100_to_0x96ff_region() -> None:
    """Verify no stale fixed-address symbols sit in the free Low-RAM headroom [end_addr, 0x9700)."""
    syms = load_symbols(NOI_PATH)
    end_addr = LOAD_ADDR + len(BIN_PATH.read_bytes())
    assert end_addr < LOW_RAM_CEILING
    stale = {name: addr for name, addr in syms.items() if end_addr <= addr < LOW_RAM_CEILING}
    assert not stale, f"Unexpected stale symbols in [0x{end_addr:04X}..0x{LOW_RAM_CEILING - 1:04X}]: {stale}"
    stale_ext = {name: syms[name] for name in EXT_OBJ_SPRITE_SYMBOLS if 0x9100 <= syms[name] <= 0x96FF}
    assert not stale_ext, f"Relocated sprite symbols still in 0x9100..0x96FF: {stale_ext}"
