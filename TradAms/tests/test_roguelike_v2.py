import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


def test_main_menu_zx7b_decrunch_populates_buffer(vm: TradAmsVM) -> None:
    vm.write_bytes(0x8000, [0] * 16)
    vm.call("draw_main_menu")
    assert any(vm.read_bytes(0x8000, 64))
    assert any(vm.read_bytes(0x8400, 64))


def test_door_sprites_zx7b_decrunch_populates_buffer(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("doors_sprites_ready"), 0)
    vm.write_bytes(0x8900, [0] * 32)
    vm.call("init_doors_sprites_asm")
    assert vm.read_u8(vm.addr("doors_sprites_ready")) == 1
    assert any(vm.read_bytes(0x8900, 128))
    assert any(vm.read_bytes(0x8E00, 128))


def test_progression_milestones_unlock_and_cap(vm: TradAmsVM) -> None:
    expected_caps = [2, 4, 8, 12, 16]
    for tier, cap in enumerate(expected_caps):
        vm.write_u8(vm.addr("max_unlocked_tier"), tier)
        vm.call("get_max_level_cap_asm")
        assert vm.cpu.a == cap

    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 0

    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    vm.write_u8(vm.addr("actual_level"), 4)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 2

    vm.write_u8(vm.addr("max_unlocked_tier"), 4)
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 4  # capped at 4


def test_shot_pierce_keeps_bullet_alive_and_uses_cooldown(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Enable SHOT_PIERCE (0x01)
    vm.call("player_add_shot_flag_asm", a=0x01)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x01

    # Spawn a Robot enemy in slot 0 at (40, 80) with 20 HP
    base = vm.addr("all_defined_enemies")
    vm.write_bytes(base, [1, 0, 0, 1, 0])  # active=1, type=1 (ROBOT)
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=80, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 20)

    # Spawn piercing bullet overlapping enemy
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 10, 2, 5])  # life=10, dir=RIGHT, dmg=5
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)

    # First hit: enemy takes 5 dmg, bullet stays alive (life == 10), cd == 4
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 15
    assert vm.read_u8(atk + 2) == 10
    assert vm.read_u8(vm.addr("attack_pierce_cd")) == 4

    # Immediate second check while cd > 0: no double-hit on consecutive frame
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 15


def test_shot_parabolic_flies_over_obstacles_and_curves_y(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    # Place an obstacle right in front of the bullet at (42, 80)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x02)  # SHOT_PARABOLIC
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT, speed=2, life=15
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_arc_step"), 0)

    vm.call("update_attacks_asm")
    # Bullet must survive obstacle while airborne (step < 14) and curve Y upward
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos) == 42
    assert vm.read_u8(pos + 3) < 82


def test_shot_bounce_reverses_once_on_obstacle(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x04)  # SHOT_BOUNCE
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT (dir=2, speed=2)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    vm.call("update_attacks_asm")
    # First hit bounces: stays active, dir flips 2->3 (LEFT), speed negates 2->-2 (0xFE)
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 1) == 0xFE
    assert vm.read_u8(atk + 3) == 3
    assert vm.read_u8(vm.addr("attack_bounced")) == 1


def test_progressive_level_size_by_actual_level(vm: TradAmsVM) -> None:
    for lvl, expected_special in ((1, 4), (3, 6), (5, 7), (9, 8)):
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("generate_new_level_asm")
        rooms_raw = vm.read_bytes(vm.addr("generated_rooms"), 25 * 4)
        special_ids = [
            rooms_raw[i * 4 + 2]
            for i in range(25)
            if (rooms_raw[i * 4] != 0 or rooms_raw[i * 4 + 2] != 0)
            and 2 <= rooms_raw[i * 4 + 2] <= 9
        ]
        assert len(special_ids) == expected_special
