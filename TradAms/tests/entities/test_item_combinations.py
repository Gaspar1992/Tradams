"""Tests for shot-flag combinations (pierce/parabolic/bounce), stat stacking clamps, and room variants."""

import pytest
from z80_harness import TradAmsVM


@pytest.mark.parametrize("flags", range(8))
def test_all_eight_shot_flag_combinations(vm: TradAmsVM, flags: int) -> None:
    """Verify obstacle and enemy-collision behavior across all 8 combinations of shot flags 0..7."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    if flags:
        vm.call("player_add_shot_flag_asm", a=flags)
    assert vm.read_u8(vm.addr("player_shot_flags")) == flags

    # 1. Obstacle interaction
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 5])  # RIGHT, speed=2, life=15, dmg=5
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_arc_step"), 0)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    vm.call("update_attacks_asm")
    if flags & 0x02:  # SHOT_PARABOLIC flies over obstacle while airborne
        assert vm.read_u8(atk) == 1
        assert vm.read_u8(pos + 3) < 82
    elif flags & 0x04:  # SHOT_BOUNCE reverses on obstacle
        assert vm.read_u8(atk) == 1
        assert vm.read_u8(vm.addr("attack_bounced")) == 1
        assert vm.read_u8(atk + 3) == 3
    else:
        assert vm.read_u8(atk) == 0

    # 2. Enemy collision across all 8 combinations
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")
    base = vm.addr("all_defined_enemies")
    vm.write_bytes(base, [1, 0, 0, 1, 0])  # ROBOT
    vm.call("rebuild_active_enemies_asm")
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=80, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 20)

    vm.write_bytes(atk, [1, 2, 10, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)

    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 15

    if flags & 0x01:  # SHOT_PIERCE keeps bullet alive
        assert vm.read_u8(atk + 2) == 10
        assert vm.read_u8(vm.addr("attack_pierce_cd")) == 4
    else:
        assert vm.read_u8(atk + 2) == 0


@pytest.mark.parametrize(
    "direction,speed,x,y",
    [
        (0, 2, 40, 177),     # DOWN -> UP
        (1, 0xFE, 40, 40),   # UP -> DOWN
        (2, 2, 76, 90),      # RIGHT -> LEFT
        (3, 0xFE, 4, 90),    # LEFT -> RIGHT
    ],
)
def test_full_synergy_bounce_all_four_directions(
    vm: TradAmsVM, direction: int, speed: int, x: int, y: int
) -> None:
    """Verify SHOT_BOUNCE reverses direction and negates speed on all 4 room walls."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")
    vm.call("player_add_shot_flag_asm", a=0x07)

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, speed, 15, direction, 4])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=x, w=2, y=y, h=6)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(vm.addr("attack_bounced")) == 1
    assert vm.read_u8(atk + 3) == (direction ^ 1)
    assert vm.read_u8(atk + 1) == ((-speed) & 0xFF)


def test_extreme_stat_item_stacking_clamps_safely(vm: TradAmsVM) -> None:
    """Verify stacking fire-rate, bullet-speed, damage, and max-life items clamps within safe bounds."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    pos_hl = vm.addr("all_position_objects")

    # Stack negative fire-rate items (8: -3, 18: -4, 30: -5) -> must clamp at floor 2
    for obj_id in (8, 18, 30, 8):
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
    fire_rate = vm.read_u8(vm.addr("player_skills") + 5)
    assert fire_rate == 2

    # Stack bullet-speed items (9: +1, 23: +2, 16: +2) -> must rise above 2 and clamp at 6
    for obj_id in (9, 23, 16, 23):
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
    bullet_sp = vm.read_u8(vm.addr("player_skills") + 6)
    assert bullet_sp == 6

    # Stack damage & max life -> capped cleanly
    for obj_id in (17, 29, 19, 28, 28):
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
    assert vm.read_u8(vm.addr("player_skills") + 3) == 20
    assert vm.read_u8(vm.addr("player_skills") + 4) <= 99


def test_shot_relics_ignore_double_effect_room_variant(vm: TradAmsVM) -> None:
    """Verify OVAR_DOUBLE_EFFECT does not alter shot-flag bitmasks granted by boss relics."""
    vm.write_u8(vm.addr("object_room_variant"), 1)  # OVAR_DOUBLE_EFFECT
    pos_hl = vm.addr("all_position_objects")
    for obj_id, expected in ((25, 0x01), (26, 0x02), (27, 0x04), (31, 0x05), (32, 0x03)):
        vm.call("initialize_player_asm")
        vm.call("reset_objects_asm")
        vm.call("set_object_screen_asm", de=(obj_id << 8), bc=0x5028)
        vm.call("use_object_asm", de=(obj_id << 8), bc=0, hl=pos_hl)
        assert vm.read_u8(vm.addr("player_shot_flags")) == expected
