"""Collision matrix tests covering AABB boundaries, walls, obstacles, doors, bullets, and spawns."""

import pytest
from z80_harness import TradAmsVM


@pytest.mark.parametrize(
    "bx,bw,by,bh,expected_hit",
    [
        # 1-byte/line overlap on each of the 4 edges
        (39, 4, 80, 16, True),   # overlaps left edge of A(40..44, 80..96)
        (43, 4, 80, 16, True),   # overlaps right edge
        (40, 4, 65, 16, True),   # overlaps top edge
        (40, 4, 95, 16, True),   # overlaps bottom edge
        # Exact non-overlapping adjacency on each of the 4 edges
        (36, 4, 80, 16, False),  # 36 + 4 == 40
        (44, 4, 80, 16, False),  # 40 + 4 == 44
        (40, 4, 64, 16, False),  # 64 + 16 == 80
        (40, 4, 96, 16, False),  # 80 + 16 == 96
        # Full containment inside 12x48 boss
        (34, 12, 60, 48, True),
    ],
)
def test_aabb_collision_exact_boundaries(
    vm: TradAmsVM, bx: int, bw: int, by: int, bh: int, expected_hit: bool
) -> None:
    """Verify collision_entities_asm on 1-unit overlaps, exact adjacency, and full containment."""
    ent_a = 0x7000
    ent_b = 0x7010
    vm.write_entity(ent_a, x=40, w=4, y=80, h=16)
    vm.write_entity(ent_b, x=bx, w=bw, y=by, h=bh)
    vm.call("collision_entities_asm", ix=ent_a, iy=ent_b)
    if expected_hit:
        assert vm.cpu.a == 1
    else:
        assert vm.cpu.a == 0
    assert vm.cpu.ix == ent_a
    assert vm.cpu.iy == ent_b


@pytest.mark.parametrize(
    "action_bit,start_x,start_y,min_x,max_x,min_y,max_y",
    [
        (0x08, 4, 92, 4, 72, 40, 167),    # LEFT wall
        (0x04, 72, 92, 4, 72, 40, 167),   # RIGHT wall
        (0x02, 36, 40, 4, 72, 40, 167),   # TOP wall
        (0x01, 36, 167, 4, 72, 40, 167),  # BOTTOM wall
    ],
)
def test_player_movement_clamped_on_all_four_walls(
    vm: TradAmsVM,
    action_bit: int,
    start_x: int,
    start_y: int,
    min_x: int,
    max_x: int,
    min_y: int,
    max_y: int,
) -> None:
    """Verify player_update_asm clamps player coordinates within room bounds on all 4 walls."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    pos = vm.addr("player_position")
    vm.write_entity(pos, x=start_x, w=4, y=start_y, h=16, lx=start_x, ly=start_y)
    vm.write_u8(vm.addr("actual_action"), action_bit)
    for _ in range(5):
        vm.call("player_update_asm")
    x = vm.read_u8(pos)
    y = vm.read_u8(pos + 3)
    assert min_x <= x <= max_x
    assert min_y <= y <= max_y


@pytest.mark.parametrize(
    "px,py,dx,dy",
    [
        (36, 92, 1, 0),    # approach obstacle at (40, 92) from left
        (44, 92, -1, 0),   # from right
        (40, 76, 0, 2),    # from top
        (40, 108, 0, -2),  # from bottom
    ],
)
def test_player_blocked_by_obstacle_from_all_four_sides(
    vm: TradAmsVM, px: int, py: int, dx: int, dy: int
) -> None:
    """Verify move_entity_safe_asm reverts movement when approaching an obstacle from any side."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=40, w=4, y=92, h=16)

    pos = vm.addr("player_position")
    vm.write_entity(pos, x=px, w=4, y=py, h=16, lx=px, ly=py)
    vm.call("move_entity_safe_asm", hl=pos, bc=((dx & 0xFF) << 8) | (dy & 0xFF))
    assert vm.read_u8(pos) == px
    assert vm.read_u8(pos + 3) == py


@pytest.mark.parametrize(
    "enemy_type,expected_solid",
    [
        (0, True),   # Miner (solid)
        (1, False),  # Robot
        (2, True),   # Turret (solid)
        (3, False),  # Jumper
        (4, False),  # Burrower
        (5, False),  # Snake Head
        (6, False),  # Snake Body
        (7, False),  # Overlord
    ],
)
def test_player_solid_vs_nonsolid_enemy_collisions(
    vm: TradAmsVM, enemy_type: int, expected_solid: bool
) -> None:
    """Verify check_solid_enemy_collision_asm distinguishes solid (Miner/Turret) from non-solid enemies."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, enemy_type, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=92, h=16)
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16)

    vm.call("check_solid_enemy_collision_asm", iy=vm.addr("player_position"))
    if expected_solid:
        assert vm.cpu.a != 0
    else:
        assert vm.cpu.a == 0


def test_player_contact_damage_respects_cooldown_and_burrower_intangibility(vm: TradAmsVM) -> None:
    """Verify player contact damage honors invulnerability cooldown and Burrower hidden phases."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])  # Robot
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=4, y=92, h=16)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16)

    # Cooldown == 0 -> deals damage & sets cooldown 150
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life0 = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life0 - 1
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150

    # Cooldown > 0 -> invulnerable
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life0 - 1

    # Burrower hidden/dive/telegraph -> harmless even when cooldown == 0
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=76, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    for phase, hidden in ((1, 0), (2, 1), (3, 0)):
        vm.write_u8(vm.addr("burrower_phase"), phase)
        vm.write_u8(vm.addr("burrower_hidden"), hidden)
        vm.call("player_enemies_collision_asm")
        assert vm.read_u8(vm.addr("player_life")) == life0 - 1


@pytest.mark.parametrize(
    "px,py,action_bit,expected_delta",
    [
        (36, 169, 0x01, 8),     # DOWN door (CONNECT_DOWN = +8)
        (36, 39, 0x02, 0xF8),   # UP door (CONNECT_UP = -8)
        (73, 88, 0x04, 1),      # RIGHT door (CONNECT_RIGHT = +1)
        (3, 88, 0x08, 0xFF),    # LEFT door (CONNECT_LEFT = -1)
    ],
)
def test_player_doors_collision_all_four_directions_and_locked_guard(
    vm: TradAmsVM, px: int, py: int, action_bit: int, expected_delta: int
) -> None:
    """Verify doors_collision_asm triggers room deltas in all 4 directions unless combat-locked."""
    vm.call("initialize_player_asm")
    vm.write_bytes(vm.addr("actual_room"), [10, 0xFF, 1, 1])  # all 4 doors open
    vm.write_bytes(vm.addr("EXISTING_DOORS"), [1, 1, 1, 1])
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("actual_action"), action_bit)

    # Locked combat room blocks all doors
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.write_entity(vm.addr("player_position"), x=px, w=4, y=py, h=16)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) == 0

    # Unlocked room transitions cleanly
    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) == expected_delta


@pytest.mark.parametrize(
    "bx,by,speed,direction",
    [
        (40, 177, 4, 0),    # DOWN wall
        (40, 40, 0xFC, 1),  # UP wall
        (76, 90, 2, 2),     # RIGHT wall
        (4, 90, 0xFE, 3),   # LEFT wall
    ],
)
def test_normal_bullet_dies_on_obstacle_and_all_four_walls(
    vm: TradAmsVM, bx: int, by: int, speed: int, direction: int
) -> None:
    """Verify standard player bullets deactivate on room walls and obstacles."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, speed, 15, direction, 4])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=bx, w=2, y=by, h=6)
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 0

    # Obstacle hit also deactivates normal bullet
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)
    vm.write_bytes(atk, [1, 2, 15, 2, 4])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6)
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 0


def test_piercing_bullet_hits_two_enemies_in_line(vm: TradAmsVM) -> None:
    """Verify SHOT_PIERCE bullets pass through and damage two aligned enemies after pierce cooldown."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.call("player_add_shot_flag_asm", a=0x01)  # SHOT_PIERCE

    # Two robots at (40, 80) and (50, 80)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0, 1, 0, 0, 1, 0])
    for slot, rx in ((0, 40), (1, 50)):
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=rx, w=4, y=80, h=16)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_u8(vm.cpu.hl + 2, 15)
    vm.call("rebuild_active_enemies_asm")

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)

    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 10

    # Advance 5 ticks so pierce cooldown expires and bullet hits robot 1
    for _ in range(5):
        vm.call("update_attacks_asm")
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", bc=1)
    assert vm.read_u8(vm.cpu.hl + 2) == 10
    assert vm.read_u8(atk) == 1


def test_enemy_bullet_blocked_by_obstacle_and_respects_player_invulnerability(vm: TradAmsVM) -> None:
    """Verify enemy hazard bullets stop on obstacles and do not damage an invulnerable player."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemy_hazards_asm")

    # Obstacle at (42, 80) blocks bullet moving RIGHT from (38, 80)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)
    shooter = 0x9000
    vm.write_entity(shooter, x=36, w=4, y=80, h=16)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=2)  # RIGHT
    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(hz) == 1
    for _ in range(4):
        vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(hz) == 0

    # Enemy bullet respects player_damage_cooldown > 0
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_entity(shooter, x=40, w=4, y=64, h=16)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=0)  # DOWN
    bx, by = vm.read_u8(hz + 4), vm.read_u8(hz + 7)
    vm.write_entity(vm.addr("player_position"), x=bx, w=4, y=by, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 20)
    life0 = vm.read_u8(vm.addr("player_life"))
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("player_life")) == life0


def test_robot_reverts_and_stuns_on_other_enemy_or_obstacle(vm: TradAmsVM) -> None:
    """Verify robots pass through each other but revert and stun for 6 ticks on obstacles."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    spr0 = vm.addr("Tradams_Robot_0")
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 3, 1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0],
    )
    vm.call("get_enemy_position", bc=0)
    p0 = vm.cpu.hl
    vm.write_entity(p0, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=39, w=4, y=92, h=16, lx=39, ly=92)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [2, 2, 10, 10, 1, 0, 0, 0])
    vm.call("get_enemy_skills", bc=1)
    vm.write_bytes(vm.cpu.hl, [1, 1, 10, 10, 1, 0, 0, 0])
    vm.write_bytes(vm.addr("enemy_ai_timer"), [20, 20])
    vm.call("rebuild_active_enemies_asm")

    # Enemies can cross each other freely (no O(N^2) solid enemy-vs-enemy blocking)
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    assert vm.read_u8(p0) == 38

    # Obstacles still revert robot movement and trigger 6-tick stun
    vm.write_entity(p0, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_bytes(vm.addr("room_obstacles"), [39, 4, 39, 92, 16, 92])
    vm.call("enemies_update_asm")
    vm.call("enemies_update_asm")
    assert vm.read_u8(p0) == 36
    assert vm.read_u8(vm.addr("enemy_stun_timer")) == 6


@pytest.mark.parametrize(
    "boss_fn",
    [
        "set_jumper_boss_asm",
        "set_burrower_boss_asm",
        "set_snake_boss_asm",
        "set_overlord_boss_asm",
    ],
)
def test_bosses_never_overlap_any_door_entry_point(vm: TradAmsVM, boss_fn: str) -> None:
    """Verify no boss spawn box overlaps any of the 4 cardinal door entry points."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call(boss_fn)
    vm.call("get_enemy_position", bc=0)
    boss_pos = vm.cpu.hl
    ppos = vm.addr("player_position")

    # All 4 door entry coordinates: UP, DOWN, LEFT, RIGHT
    for px, py in ((36, 47), (36, 160), (8, 88), (68, 88)):
        vm.write_entity(ppos, x=px, w=4, y=py, h=16, lx=px, ly=py)
        vm.call("collision_entities_asm", ix=boss_pos, iy=ppos)
        assert vm.cpu.a == 0, f"{boss_fn} overlapped player entry at ({px}, {py})"


@pytest.mark.parametrize("px,py", [(36, 47), (36, 160), (8, 88), (68, 88)])
def test_normal_enemies_never_spawn_on_player_entry_door(
    vm: TradAmsVM, px: int, py: int
) -> None:
    """Verify set_enemies_room_asm keeps a safe clearance around the player's entry door."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=px, w=4, y=py, h=16, lx=px, ly=py)
    vm.call("set_enemies_room_asm")

    count = vm.read_u8(vm.addr("active_enemy_count"))
    assert count > 0
    for idx in range(count):
        slot = vm.read_u8(vm.addr("active_enemy_list") + idx)
        vm.call("get_enemy_position", bc=slot)
        epos = vm.cpu.hl
        vm.call("collision_entities_asm", ix=epos, iy=ppos)
        assert vm.cpu.a == 0
        ex = vm.read_u8(epos)
        ey = vm.read_u8(epos + 3)
        assert not (abs(ex - px) < 16 and abs(ey - py) < 36)


def test_fast_obstacle_and_player_enemy_collision_preserve_regs_and_budget(vm: TradAmsVM) -> None:
    """Verify fast AABB obstacle/player-enemy loops preserve registers, exact bounds, and T-state budgets."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")

    # Populate all 8 obstacles (slot 7 at x=60..64, y=140..152)
    obs_addr = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 8)
    for idx in range(8):
        ox = 12 + idx * 6 if idx < 7 else 60
        oy = 60 if idx < 7 else 140
        vm.write_bytes(obs_addr + idx * 6, [ox, 4, ox, oy, 12, oy])

    probe = 0x9600
    # Exact adjacency on obstacle 7 -> no collision, preserves BC, DE, HL, IX, IY, SP
    vm.write_entity(probe, x=64, w=4, y=140, h=16, lx=64, ly=140)
    t_obs = vm.call(
        "check_obstacle_collision_asm",
        bc=0x1122,
        de=0x3344,
        hl=0x5566,
        ix=0x7788,
        iy=probe,
    )
    assert vm.cpu.a == 0
    assert vm.cpu.bc == 0x1122 and vm.cpu.de == 0x3344 and vm.cpu.hl == 0x5566
    assert vm.cpu.ix == 0x7788 and vm.cpu.iy == probe
    assert t_obs < 1_300, f"check_obstacle_collision_asm too slow: {t_obs}T"

    # 1-byte overlap on obstacle 7 -> collision (1-based index A == 8)
    vm.write_entity(probe, x=63, w=4, y=151, h=16, lx=63, ly=151)
    vm.call("check_obstacle_collision_asm", iy=probe)
    assert vm.cpu.a == 8

    # Zero-obstacle fast exit: returns A == 0 (Z set), preserves BC/DE/HL/IX/IY, no stack spills
    vm.write_u8(vm.addr("room_obstacles_count"), 0)
    t_obs_zero = vm.call(
        "check_obstacle_collision_asm",
        bc=0x1122,
        de=0x3344,
        hl=0x5566,
        ix=0x7788,
        iy=probe,
    )
    assert vm.cpu.a == 0 and (vm.cpu.f & 0x40) != 0
    assert vm.cpu.bc == 0x1122 and vm.cpu.de == 0x3344 and vm.cpu.hl == 0x5566
    assert vm.cpu.ix == 0x7788 and vm.cpu.iy == probe
    assert t_obs_zero < 60, f"check_obstacle_collision_asm zero-obstacle exit too slow: {t_obs_zero}T"
    vm.write_u8(vm.addr("room_obstacles_count"), 8)

    # Populate all 8 active enemies away from player (12, 60) -> fast reject budgets
    spr0 = vm.addr("Tradams_Robot_0")
    def_base = vm.addr("all_defined_enemies")
    pos_base = vm.addr("all_enemy_position")
    for slot in range(8):
        vm.write_bytes(def_base + slot * 5, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 1, 0])
        vm.write_entity(pos_base + slot * 6, x=24 + slot * 6, w=4, y=100, h=16, lx=24 + slot * 6, ly=100)
    vm.call("ensure_active_enemies_asm")
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=60, h=16, lx=10, ly=60)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)

    t_pec = vm.call("player_enemies_collision_asm")
    t_rpo = vm.call("redraw_player_if_enemy_overlap_asm")
    assert t_pec < 2_000, f"player_enemies_collision_asm too slow: {t_pec}T"
    assert t_rpo < 2_000, f"redraw_player_if_enemy_overlap_asm too slow: {t_rpo}T"


def test_overlapping_contact_enemies_deal_damage_once_per_frame(vm: TradAmsVM) -> None:
    """Verify two overlapping contact enemies deal damage only once per frame while non-damaging overlaps continue."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")

    # Two overlapping Robots (type 1, EFLAG_CONTACT_DMG) in slots 0 and 1
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, 0, 0, 1, 0, 1, 0, 0, 1, 0],
    )
    for slot in (0, 1):
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=40, w=4, y=92, h=16)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)

    life0 = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life0 - 1
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150

    # Non-damaging overlap in slot 0 (Turret, type 2, no EFLAG_CONTACT_DMG) must still allow slot 1 Robot to hit
    vm.call("reset_enemies_room_asm")
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, 0, 0, 2, 0, 1, 0, 0, 1, 0],
    )
    for slot in (0, 1):
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=40, w=4, y=92, h=16)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 8, 8, 1, 0, 0, 0])
    vm.write_entity(vm.addr("player_position"), x=40, w=4, y=92, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)

    life1 = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life1 - 1
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150


def test_non_piercing_bullet_hits_one_enemy_and_deactivates_before_draw(vm: TradAmsVM) -> None:
    """Verify a non-piercing bullet hits only one overlapping enemy, clears active/count, and erases before draw."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.clear_playfield_vram()

    # Two overlapping Robots at (40, 80)
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, 0, 0, 1, 0, 1, 0, 0, 1, 0],
    )
    for slot in (0, 1):
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=40, w=4, y=80, h=16)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_u8(vm.cpu.hl + 2, 15)
    vm.call("rebuild_active_enemies_asm")

    # Single active non-piercing bullet overlapping both robots
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6, lx=40, ly=82)

    # Render bullet into VRAM first so we can verify erasure on impact
    vm.call("draw_attack_asm")
    drawn_bytes = [
        vm.read_u8(vm.cpc_vram_addr(40 + dx, 82 + dy))
        for dy in range(6)
        for dx in range(2)
    ]
    assert any(b != 0 for b in drawn_bytes)

    vm.call("enemies_bullet_collision_asm")

    # Only enemy 0 takes damage; enemy 1 is untouched
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 10
    vm.call("get_enemy_skills", bc=1)
    assert vm.read_u8(vm.cpu.hl + 2) == 15

    # Bullet is deactivated immediately before draw_attack_asm
    assert vm.read_u8(atk) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0

    # Calling draw_attack_asm does not redraw the spent bullet; VRAM remains erased
    vm.call("draw_attack_asm")
    erased_bytes = [
        vm.read_u8(vm.cpc_vram_addr(40 + dx, 82 + dy))
        for dy in range(6)
        for dx in range(2)
    ]
    assert all(b == 0 for b in erased_bytes)


def test_second_active_bullet_hits_second_enemy_after_first_bullet_dies(vm: TradAmsVM) -> None:
    """Verify killing bullet 0 mid-pass does not truncate active_attack_list before bullet 1 hits enemy 1."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Two separate Robots at (20, 80) and (50, 80)
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [1, 0, 0, 1, 0, 1, 0, 0, 1, 0],
    )
    for slot, rx in ((0, 20), (1, 50)):
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=rx, w=4, y=80, h=16)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_u8(vm.cpu.hl + 2, 15)
    vm.call("rebuild_active_enemies_asm")

    # Two active non-piercing bullets, one on each enemy
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 20, 2, 5, 1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 2)
    for slot, bx in ((0, 20), (1, 50)):
        vm.call("get_attack_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=bx, w=2, y=82, h=6, lx=bx, ly=82)

    vm.call("enemies_bullet_collision_asm")

    for slot in (0, 1):
        vm.call("get_enemy_skills", bc=slot)
        assert vm.read_u8(vm.cpu.hl + 2) == 10
        assert vm.read_u8(atk + slot * 5) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0


def test_burrower_or_mole_mask_tracks_archetypes_and_resets(vm: TradAmsVM) -> None:
    """Verify rebuild_active_enemies_asm sets burrower_or_mole_mask for Burrower/Mole only and resets cleanly."""
    vm.call("reset_enemies_room_asm")
    assert vm.read_u8(vm.addr("burrower_or_mole_mask")) == 0

    # Slot 0: Bomber (type 0, solid), Slot 1: Robot (type 1), Slot 2: Burrower (type 4), Slot 3: Mole (type 11)
    vm.write_bytes(
        vm.addr("all_defined_enemies"),
        [
            1, 0, 0, 0, 0,   # slot 0: ENEMY_BOMBER
            1, 0, 0, 1, 0,   # slot 1: ENEMY_ROBOT
            1, 0, 0, 4, 0,   # slot 2: ENEMY_BURROWER
            1, 0, 0, 11, 0,  # slot 3: ENEMY_MOLE
        ],
    )
    vm.call("rebuild_active_enemies_asm")

    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0b00001111
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0b00000001
    assert vm.read_u8(vm.addr("burrower_or_mole_mask")) == 0b00001100

    vm.call("reset_enemies_room_asm")
    assert vm.read_u8(vm.addr("burrower_or_mole_mask")) == 0
    assert vm.read_u8(vm.addr("solid_enemy_mask")) == 0
    assert vm.read_u8(vm.addr("active_enemy_mask")) == 0


def test_intangible_mole_and_burrower_preserve_bullets_and_take_damage_when_tangible(
    vm: TradAmsVM,
) -> None:
    """Verify bullets pass through intangible Mole/Burrower without destruction and hit when tangible."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # Slot 0: Mole (type 11) at (30, 80)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 11, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=30, w=3, y=80, h=12)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 12)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("burrower_or_mole_mask")) == 0x01

    # Mole phase 2 = TELEGRAPH (intangible)
    vm.write_u8(vm.addr("enemy_phase"), 2)

    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=30, w=2, y=82, h=6, lx=30, ly=82)

    vm.call("enemies_bullet_collision_asm")

    # Bullet must survive untouched and Mole must take no damage
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(vm.addr("active_attack_count")) == 1
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 12

    # Transition Mole to tangible phase 0 -> bullet hits and deals 5 damage
    vm.write_u8(vm.addr("enemy_phase"), 0)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(atk) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 7

    # Also verify Burrower hidden/telegraph intangibility
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 4, 0])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=30, w=12, y=80, h=48)
    vm.call("get_enemy_skills", bc=0)
    vm.write_u8(vm.cpu.hl + 2, 20)
    vm.write_u8(vm.addr("burrower_hidden"), 0)
    vm.write_u8(vm.addr("burrower_phase"), 3)  # TELEGRAPH
    vm.call("rebuild_active_enemies_asm")

    vm.write_bytes(atk, [1, 2, 20, 2, 5])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=32, w=2, y=90, h=6, lx=32, ly=90)

    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(vm.addr("active_attack_count")) == 1
    vm.call("get_enemy_skills", bc=0)
    assert vm.read_u8(vm.cpu.hl + 2) == 20


def test_objects_collision_zero_objects_preserves_shop_state(vm: TradAmsVM) -> None:
    """Verify objects_collision_asm updates shop_deny_cd, shop_confirm_prev, and shop_hover_slot when 0 objects."""
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    assert vm.read_u8(vm.addr("active_objects_count")) == 0

    vm.write_u8(vm.addr("shop_deny_cd"), 3)
    vm.write_u8(vm.addr("shop_confirm_prev"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x10)
    vm.write_u8(vm.addr("shop_hover_slot"), 2)
    vm.write_u8(vm.addr("sr_mode"), 0)

    vm.call("objects_collision_asm")

    assert vm.read_u8(vm.addr("shop_deny_cd")) == 2
    assert vm.read_u8(vm.addr("shop_confirm_prev")) == 0x10
    assert vm.read_u8(vm.addr("shop_hover_slot")) == 0xFF


def test_check_room_clear_unlocks_when_cached_enemies_reach_zero(vm: TradAmsVM) -> None:
    """Verify check_room_clear_asm uses ensure_active_enemies_asm and unlocks on the exact clear frame."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_objects_asm")

    # Configure a locked normal combat room with 1 active Robot
    actual_room = vm.addr("actual_room")
    vm.write_u8(actual_room + 2, 1)  # ENEMIES_ROOM
    vm.write_u8(actual_room + 3, 0)  # unfinished
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("run_rooms_cleared"), 0)
    vm.write_bytes(vm.addr("all_defined_enemies"), [1, 0, 0, 1, 0])
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)

    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("room_combat_locked")) == 1
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 0

    # Deactivate last enemy and mark dirty
    vm.write_u8(vm.addr("all_defined_enemies"), 0)
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)

    vm.call("check_room_clear_asm")
    assert vm.read_u8(vm.addr("room_combat_locked")) == 0
    assert vm.read_u8(vm.addr("run_rooms_cleared")) == 1
    assert vm.read_u8(actual_room + 3) == 1


