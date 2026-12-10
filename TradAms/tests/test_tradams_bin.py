"""Headless Z80 unit tests against compiled TradAms.bin + TradAms.noi."""
import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


def test_get_indexed_ptr_handles_carry_and_preserves_bc(vm: TradAmsVM) -> None:
    vm.call("get_indexed_ptr_asm", hl=0x80F0, a=0x20, bc=0x1234, de=0x5678)
    assert vm.cpu.hl == 0x8110
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678


def test_collision_entities_hit_and_miss(vm: TradAmsVM) -> None:
    ent_a = 0x9000
    ent_b = 0x9010
    # Overlapping boxes: (10, 50, 4x12) vs (12, 56, 4x12)
    vm.write_entity(ent_a, x=10, w=4, y=50, h=12)
    vm.write_entity(ent_b, x=12, w=4, y=56, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a != 0

    # Non-overlapping boxes: (10, 50, 4x12) vs (20, 50, 4x12)
    vm.write_entity(ent_b, x=20, w=4, y=50, h=12)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    assert vm.cpu.a == 0


def test_player_add_skills_clamps_life_and_sets_hud_dirty(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    max_life = vm.read_u8(vm.addr("player_skills") + 3)
    # Damage by 1, then heal by 20 -> must clamp to max_life
    vm.call("player_add_skills_values_asm", a=2, e=0xFF)
    assert vm.read_u8(vm.addr("player_life")) == max_life - 1

    vm.call("player_add_skills_values_asm", a=2, e=20)
    assert vm.read_u8(vm.addr("player_life")) == max_life

    # Increasing Attack Damage (skill 4) marks hud_changes + 4 dirty
    vm.write_u8(vm.addr("hud_changes") + 4, 0)
    vm.call("player_add_skills_values_asm", a=4, e=1)
    assert vm.read_u8(vm.addr("hud_changes") + 4) > 0


def test_draw_merged_box_preserves_map_pixels(vm: TradAmsVM) -> None:
    # Mode 1 byte: pixel 0 occupied (0x88), pixels 1-3 black -> mask = 0x88 | 0x88 = 0x88
    # Wait: ror4(0x88) = 0x88, so pixel 0 keeps 0x88 and pixels 1-3 (0x77) get FX (0xFF) -> 0xFF!
    # With pixel 0 = pen 1 (0x08) + pixels 1-3 black: ror4(0x08)=0x80 -> mask=0x88;
    # ~mask & 0xF2 = 0x77 & 0xF2 = 0x72 -> result = 0x08 | 0x72 = 0x7A (pen 1 untouched!)
    vram = 0xC000
    vm.write_u8(vram, 0x08)
    vm.write_u8(vram + 1, 0x00)
    vm.call("draw_merged_box_asm", de=vram, a=0xF2, c=2, b=1)
    assert vm.read_u8(vram) == 0x7A
    assert vm.read_u8(vram + 1) == 0xF2


def test_draw_sprite_masked_transparent_black(vm: TradAmsVM) -> None:
    # Pre-fill screen at (X=10, Y=40) with 0xFF; draw a 1x1 sprite of [0x00] -> must stay 0xFF
    vm.call("cpct_getScreenPtr_asm", de=0xC000, c=10, b=40)
    scr_addr = vm.cpu.hl
    vm.write_u8(scr_addr, 0xAA)

    spr_addr = 0x9100
    vm.write_u8(spr_addr, 0x00)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0xAA

    # Non-zero pixel 0 (0x08) overwrites only pixel 0 of 0xAA -> (0xAA & ~0x88) | 0x08 = 0x2A
    vm.write_u8(spr_addr, 0x08)
    vm.call("draw_sprite_masked_at_asm", c=10, b=40, e=1, d=1, hl=spr_addr)
    assert vm.read_u8(scr_addr) == 0x2A


def test_generate_new_level_has_boss_and_special_rooms(vm: TradAmsVM) -> None:
    vm.call("generate_new_level_asm")
    rooms_raw = vm.read_bytes(vm.addr("generated_rooms"), 25 * 4)
    room_ids = [rooms_raw[i * 4 + 2] for i in range(25) if rooms_raw[i * 4] != 0 or rooms_raw[i * 4 + 2] != 0]
    assert 10 in room_ids  # INITIAL_ROOM
    assert 9 in room_ids   # BOSSES_ROOM
    assert 6 in room_ids   # STORE_ROOM
    assert 2 in room_ids   # PUZZLE_ROOM


def test_reset_attacks_stack_and_bounds(vm: TradAmsVM) -> None:
    # Guard memory immediately after all_attacks against the old BC-clobber 256-loop bug
    guard_addr = vm.addr("all_attacks") + 10 * 5 + 10  # past max_attack_into_screen + aux
    vm.write_bytes(guard_addr, [0x5A] * 16)
    vm.call("reset_attacks_asm")
    assert vm.read_bytes(guard_addr, 16) == bytes([0x5A] * 16)


def test_set_stairs_avoids_obstacle(vm):
    """set_stairs_asm picks a safe interior slot when center (38, 96) is blocked."""
    obs_addr = vm.addr("room_obstacles")
    vm.write_entity(obs_addr, x=38, w=4, y=96, h=16)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_u8(vm.addr("set_stairs"), 0)

    vm.call("set_stairs_asm")

    assert vm.read_u8(vm.addr("set_stairs")) == 1
    exit_addr = vm.addr("exit_position")
    exit_pos = vm.read_bytes(exit_addr, 6)
    x, y = exit_pos[0], exit_pos[3]
    assert (x, y) != (38, 96)
    assert 8 <= x <= 64
    assert 48 <= y <= 159
    vm.call("check_obstacle_collision_asm", iy=exit_addr)
    assert vm.cpu.a == 0


# --- Performance budgets (Z80 T-states; a CPC frame at 50 Hz is ~79,000) ---
FRAME_BUDGET = 79_000


def test_perf_floor_heal_idle_is_free(vm):
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    ticks = vm.call("redraw_room_floor_art_asm")
    assert ticks < 100, f"idle floor repaint costs {ticks} T-states"


def test_perf_floor_heal_paint_budget(vm):
    vm.write_u8(vm.addr("floor_heal_needed"), 1)
    ticks = vm.call("redraw_room_floor_art_asm")
    print(f"floor heal paint: {ticks} T-states")
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert ticks < FRAME_BUDGET * 0.20, f"floor heal paint costs {ticks} T-states"


def test_perf_wall_hardware_budget(vm):
    vm.write_u8(vm.addr("wall_anim_tick"), 0)
    idle = vm.call("update_wall_hardware_asm")
    assert idle < 100
    vm.write_u8(vm.addr("wall_anim_tick"), 9)
    active = vm.call("update_wall_hardware_asm")
    print(f"wall LED update: {active} T-states")
    assert active < FRAME_BUDGET * 0.08


def test_clean_marks_floor_heal_only_near_decor(vm):
    ent = 0x9000
    flag = vm.addr("floor_heal_needed")
    # Far from any decor (x=20, y=70) -> no heal
    vm.write_u8(flag, 0)
    vm.write_entity(ent, x=20, w=4, y=70, h=12)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0
    # Over the center emblem (x=38, y=100) -> heal
    vm.write_entity(ent, x=38, w=4, y=100, h=12)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 1
