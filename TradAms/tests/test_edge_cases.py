import pytest
from z80_harness import TradAmsVM


@pytest.fixture()
def vm() -> TradAmsVM:
    return TradAmsVM()


def test_doors_collision_enters_glitch_room_via_secret_wall(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("generate_new_level_asm")

    sw_room = vm.read_u8(vm.addr("secret_wall_room"))
    sw_dir = vm.read_u8(vm.addr("secret_wall_dir"))
    assert sw_room != 0xFF

    vm.write_bytes(vm.addr("actual_room"), [sw_room, 0x0F, 1, 1])
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.write_u8(vm.addr("secret_wall_opened"), 1)
    vm.call("draw_connection_room")

    # entity_doors_asm order is [left(3), right(2), up(1), down(0)] -> index (3 - sw_dir)
    ed_ptr_addr = vm.addr("entity_doors_asm") + (3 - sw_dir) * 2
    door_ent = vm.read_u8(ed_ptr_addr) | (vm.read_u8(ed_ptr_addr + 1) << 8)
    dx = vm.read_u8(door_ent)
    dy = vm.read_u8(door_ent + 3)

    vm.write_entity(vm.addr("player_position"), x=dx, w=4, y=dy, h=16)
    vm.write_u8(vm.addr("actual_action"), 1 << sw_dir)
    vm.call("doors_collision_asm")

    assert vm.read_u8(vm.addr("change_room")) == 0x7F  # CHANGE_ROOM_GLITCH


def test_combined_shot_flags_synergy_pierce_parabolic_bounce(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Enable SHOT_PIERCE | SHOT_PARABOLIC | SHOT_BOUNCE
    vm.call("player_add_shot_flag_asm", a=0x07)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x07

    # Obstacle in front + Robot enemy in parabolic arc path
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    base = vm.addr("all_defined_enemies")
    vm.write_bytes(base, [1, 0, 0, 1, 0])  # ROBOT
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=42, w=4, y=72, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 20)

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 5])  # RIGHT, speed=2, life=15, dmg=5
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_arc_step"), 0)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    # 1. Flies over obstacle and curves Y upward
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos + 3) < 82

    # 2. Pierces enemy without dying
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 15
    assert vm.read_u8(atk + 2) > 0
    assert vm.read_u8(vm.addr("attack_pierce_cd")) == 4

    # 3. Bounces once on right wall (move_entity_asm clamps at wall -> x == lx)
    vm.write_entity(pos, x=76, w=2, y=82, h=6)
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(vm.addr("attack_bounced")) == 1
    assert vm.read_u8(atk + 1) == 0xFE
    assert vm.read_u8(atk + 3) == 3


def test_mine_explode_damage_on_snake_head_and_body(vm: TradAmsVM) -> None:
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")

    vm.call("get_enemy_skills", bc=0)
    head_hp_before = vm.read_u8(vm.cpu.hl + 2)
    vm.call("get_enemy_skills", bc=5)
    tail_hp_before = vm.read_u8(vm.cpu.hl + 2)

    # Mine at Head (36, 92) must be absorbed (Head immune)
    mine_ent = 0x7000
    vm.write_entity(mine_ent, x=36, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == head_hp_before

    # Mine at Body tail (6, 92) must route 8 dmg to snake_tail_slot (slot 5)
    vm.write_entity(mine_ent, x=6, w=4, y=92, h=12)
    vm.call("mine_explode_damage_asm", iy=mine_ent)
    # Tail HP at Lv 3 is 4+3=7, so 8 dmg destroys at least slot 5 while Head stays alive
    assert tail_hp_before == 7
    assert vm.read_u8(vm.addr("snake_tail_slot")) < 5
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1


def test_run_victory_preserves_unlocked_tier_across_new_run(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("max_unlocked_tier"), 0)
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("check_level_milestone_asm")
    assert vm.cpu.a == 1
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1

    vm.call("player_add_shot_flag_asm", a=0x07)
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0x07

    # Start a new run: shot flags reset, unlocked tier persists
    vm.call("initialize_player_asm")
    assert vm.read_u8(vm.addr("player_shot_flags")) == 0
    assert vm.read_u8(vm.addr("max_unlocked_tier")) == 1
