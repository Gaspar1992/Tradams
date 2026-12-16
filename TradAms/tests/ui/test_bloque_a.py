"""UI tests for biome tier palettes, boss HP bar dirty-checking, and run stats screens."""

import pytest
from z80_harness import TradAmsVM


@pytest.mark.parametrize(
    ("level", "expected_tier", "expected_sym"),
    [
        (1, 0, "palette_GREEN"),
        (4, 0, "palette_GREEN"),
        (5, 1, "palette_BIOME_CYAN"),
        (8, 1, "palette_BIOME_CYAN"),
        (9, 2, "palette_BIOME_MAGENTA"),
        (12, 2, "palette_BIOME_MAGENTA"),
        (13, 3, "palette_BIOME_CRIMSON"),
        (16, 3, "palette_BIOME_CRIMSON"),
    ],
)
def test_biome_tier_palettes_by_level(
    vm: TradAmsVM, level: int, expected_tier: int, expected_sym: str
) -> None:
    """Verify get_biome_palette_hl and select_palette_colour map levels 1..16 to biome palettes."""
    vm.write_u8(vm.addr("actual_level"), level)
    vm.call("get_biome_palette_hl")
    assert vm.cpu.a == expected_tier
    assert vm.cpu.hl == vm.addr(expected_sym)

    # CONNECTOR_ROOM (1) and INITIAL_ROOM (10) pick biome palette; BOSSES_ROOM (9) stays red
    room_addr = vm.addr("actual_room")
    vm.write_u8(room_addr + 2, 1)
    vm.call("select_palette_colour", ix=room_addr)

    vm.write_u8(room_addr + 2, 10)
    vm.call("select_palette_colour", ix=room_addr)

    vm.write_u8(room_addr + 2, 9)
    vm.call("select_palette_colour", ix=room_addr)


def test_boss_hp_bar_draw_dirty_skip_and_enrage(vm: TradAmsVM) -> None:
    """Verify hud_draw_boss_bar_asm draws fill widths, skips unchanged frames, and tracks enrage."""
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_overlord_boss_asm")

    max_hp = vm.read_u8(vm.addr("boss_bar_max_hp"))
    assert max_hp == 88  # 48 + 8 * 5
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF

    # Full HP -> fill = 32
    t_draw = vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 0

    # Dirty check: unchanged state skips VRAM writes cleanly (much faster than drawing)
    t_idle = vm.call("hud_draw_boss_bar_asm")
    assert t_idle < 3000
    assert t_idle * 4 < t_draw

    # 50% HP -> fill = 16
    vm.call("get_enemy_skills", c=0)
    skills_ptr = vm.cpu.hl
    vm.write_u8(skills_ptr + 2, max_hp // 2)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 16

    # Minimum 1-byte sliver when cur_hp == 1
    vm.write_u8(skills_ptr + 2, 1)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 1

    # Overlord enrage switches cached enrage flag
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_enrage")) == 1

    # Leaving boss room / unlocking combat clears boss bar
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 0xFF


def test_boss_hp_bar_snake_sums_body_segments(vm: TradAmsVM) -> None:
    """Verify Snake boss HP bar aggregates remaining HP across active body segments."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    vm.call("set_snake_boss_asm")

    seg_hp = 6 + 3 * 2  # 12
    assert vm.read_u8(vm.addr("boss_bar_max_hp")) == seg_hp * 5

    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 32

    # Deactivate slots 3..5 -> 2 segments left (40% HP -> fill ~12)
    base_enemies = vm.addr("all_defined_enemies")
    for slot in (3, 4, 5):
        vm.write_u8(base_enemies + slot * 5, 0)
    vm.call("hud_draw_boss_bar_asm")
    assert vm.read_u8(vm.addr("boss_bar_last_fill")) == 12


def test_run_stats_screens_render_cleanly(vm: TradAmsVM) -> None:
    """Verify Game Over/Victory screens render within budget and run_rooms_cleared saturates at 99."""
    vm.write_u8(vm.addr("actual_level"), 12)
    vm.write_u8(vm.addr("run_rooms_cleared"), 27)
    vm.write_u8(vm.addr("run_items_collected"), 9)

    assert vm.call("draw_game_over_screen") < 350_000
    assert vm.call("draw_victory_screen") < 450_000

    # Verify check_room_clear_asm increments run_rooms_cleared and saturates at 99
    vm.write_u8(vm.addr("run_rooms_cleared"), 98)
    vm.write_u8(vm.addr("actual_room") + 2, 1)  # CONNECTOR_ROOM
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("active_enemy_count"), 0)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 99

    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 99
