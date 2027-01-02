"""Memory layout tests verifying Low-RAM ceiling and High-RAM buffer boundaries."""

import re

from z80_harness import (
    BIN_PATH,
    LOAD_ADDR,
    LOW_RAM_CEILING,
    NOI_PATH,
    ROOT_DIR,
    STACK_TOP,
    TradAmsVM,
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
BEC_BULLET_TABLE_START = 0xB380
BEC_BULLET_TABLE_END = 0xB3B2  # exclusive (0xB380..0xB3B1, 10 x 5 B = 50 B)
WORLD_SPRITES_START = 0xB3C0
WORLD_SPRITES_END = 0xB85C  # exclusive (0xB3C0..0xB85B, 1,180 B)
CORE_SPRITES_START = 0xB860
CORE_SPRITES_END = 0xBB60  # exclusive (0xB860..0xBB5F, 12 x 64 B = 768 B)
STACK_RESERVE_512_START = 0xBE00  # 512 B reserve below SP = 0xC000
STACK_RESERVE_START = 0xBF00  # 256 B reserve below SP = 0xC000

WORLD_SPRITE_LAYOUT = (
    ("TRADAMS_TILE_1", 64),
    ("TRADAMS_TILE_2", 64),
    ("TRADAMS_TILE_3", 64),
    ("TRADAMS_TILE_4", 64),
    ("TRADAMS_TILE_5", 64),
    ("TRADAMS_TILE_6", 64),
    ("TRADAMS_TILE_7", 64),
    ("TRADAMS_TILE_8", 64),
    ("TRADAMS_TILE_9", 64),
    ("TRADAMS_TILE_10", 64),
    ("TRADAMS_TILE_11", 64),
    ("PCB_CORNER_TL", 32),
    ("PCB_CORNER_TR", 32),
    ("EMBLEM_CPU_SOCKET", 72),
    ("EMBLEM_BOSS_SKULL", 48),
    ("EMBLEM_PEDESTAL", 36),
    ("WALL_LED_ON", 64),
    ("WALL_LED_OFF", 64),
    ("Tradams_Obstacle_Tile", 64),
    ("Tradams_Obstacle_Chip", 64),
)

CORE_SPRITE_LAYOUT = (
    ("TradamsLife", 64),
    ("Tradams3_5", 64),
    ("Tradams256Kbs", 64),
    ("CDisk", 64),
    ("usb", 64),
    ("jostick", 64),
    ("glitch", 64),
    ("symbol_a", 64),
    ("sprite_player_1", 64),
    ("sprite_player_2", 64),
    ("sprite_player_3", 64),
    ("sprite_player_4", 64),
)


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


def test_world_sprites_sit_in_high_ram_without_overlap() -> None:
    """Verify static world sprites occupy 0xB3C0..0xB85B with zero High-RAM overlap."""
    syms = load_symbols(NOI_PATH)

    expected_addr = WORLD_SPRITES_START
    for sym, size in WORLD_SPRITE_LAYOUT:
        assert sym in syms, f"Missing exported world sprite symbol {sym} in {NOI_PATH}"
        actual = syms[sym]
        assert actual == expected_addr, f"{sym} at 0x{actual:04X}, expected 0x{expected_addr:04X}"
        expected_addr += size
    assert expected_addr == WORLD_SPRITES_END

    world_start = syms["TRADAMS_TILE_1"]
    world_end = syms["Tradams_Obstacle_Chip"] + 64
    assert (world_start, world_end) == (WORLD_SPRITES_START, WORLD_SPRITES_END)

    # Verify _bec_bullet_table base address in src/entities/enemy_combat.s
    combat_src = (ROOT_DIR / "src" / "entities" / "enemy_combat.s").read_text(encoding="utf-8")
    m = re.search(r"^\s*_bec_bullet_table\s*=\s*#?(0x[0-9a-fA-F]+|\d+)", combat_src, re.MULTILINE)
    assert m is not None, "_bec_bullet_table definition not found in src/entities/enemy_combat.s"
    bec_start = int(m.group(1), 0)
    bec_end = bec_start + 50  # 10 x 5 B
    assert (bec_start, bec_end) == (BEC_BULLET_TABLE_START, BEC_BULLET_TABLE_END)

    # Verify ordered, non-overlapping High-RAM layout:
    # doors (0xA600..0xAD7F) < ext objects (0xAD80..0xB37F) <= _bec_bullet_table (0xB380..0xB3B1)
    # < world sprites (0xB3C0..0xB85B) <= stack reserve (0xBE00..0xBFFF)
    door_start = syms["TRADAMS_DOWN_DOOR_1"]
    door_end = syms["TRADAMS_LEFT_DOOR_5"] + 128
    ext_start = syms["SPR_CPU_OVERCLOCK"]
    ext_end = syms["SPR_APEX_SHIELD"] + 64

    assert door_start == DOOR_SPR_START
    assert door_end <= ext_start
    assert ext_end <= bec_start
    assert bec_end <= world_start
    assert world_end <= STACK_RESERVE_512_START
    assert STACK_TOP - world_end >= 512


def test_core_sprites_sit_in_high_ram_without_overlap() -> None:
    """Verify core object and player sprites occupy 0xB860..0xBB5F with zero High-RAM overlap."""
    syms = load_symbols(NOI_PATH)

    expected_addr = CORE_SPRITES_START
    for sym, size in CORE_SPRITE_LAYOUT:
        assert sym in syms, f"Missing exported core sprite symbol {sym} in {NOI_PATH}"
        actual = syms[sym]
        assert actual == expected_addr, f"{sym} at 0x{actual:04X}, expected 0x{expected_addr:04X}"
        expected_addr += size
    assert expected_addr == CORE_SPRITES_END

    core_start = syms["TradamsLife"]
    core_end = syms["sprite_player_4"] + 64
    assert (core_start, core_end) == (CORE_SPRITES_START, CORE_SPRITES_END)

    # Must sit strictly above WORLD_SPRITES_END (0xB85C) and below STACK_RESERVE_512_START (0xBE00)
    world_end = syms["Tradams_Obstacle_Chip"] + 64
    assert world_end == WORLD_SPRITES_END
    assert world_end <= core_start
    assert core_end <= STACK_RESERVE_512_START
    assert STACK_TOP - core_end >= 512


def test_core_sprites_zx7b_decrunch_matches_original_bytes(vm: TradAmsVM) -> None:
    """Verify init_core_sprites_asm decrunches all 768 B at 0xB860..0xBB5F identically to originals."""
    import hashlib

    core_start = vm.addr("TradamsLife")
    assert core_start == CORE_SPRITES_START
    vm.write_u8(vm.addr("core_sprites_ready"), 0)
    vm.write_bytes(core_start, b"\x00" * 768)

    vm.call("init_core_sprites_asm")
    assert vm.read_u8(vm.addr("core_sprites_ready")) == 1

    unpacked = vm.read_bytes(core_start, 768)
    assert (
        hashlib.sha256(unpacked).hexdigest()
        == "497f4d5f7f2008731aa3ffef5d6c535807615c4d8e2eaf4d163a668dad6094f6"
    )

    # Verify defined_objects_id descriptors for IDs 6, 9..16 resolve to High-RAM core object sprites
    expected_obj_ids = (
        (6, "TradamsLife"),
        (9, "Tradams3_5"),
        (10, "Tradams256Kbs"),
        (11, "CDisk"),
        (12, "usb"),
        (13, "jostick"),
        (14, "jostick"),
        (15, "glitch"),
        (16, "symbol_a"),
    )
    table_base = vm.addr("defined_objects_id")
    for obj_id, sym in expected_obj_ids:
        rec = table_base + (obj_id - 1) * 8
        ptr = vm.read_u8(rec + 1) | (vm.read_u8(rec + 2) << 8)
        assert ptr == vm.addr(sym), f"Item ID {obj_id} sprite ptr 0x{ptr:04X} != {sym} (0x{vm.addr(sym):04X})"


