"""Tests for player stats, invulnerability, floor-heal dirty tracking, shots, and consumables."""

from z80_harness import TradAmsVM


def test_player_add_skills_clamps_life_and_sets_hud_dirty(vm: TradAmsVM) -> None:
    """Verify player_add_skills_values_asm clamps life to max_life and marks HUD dirty."""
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


def test_player_invulnerability_is_three_seconds(vm: TradAmsVM) -> None:
    """Verify set_damage_cooldown sets player_damage_cooldown to 150 frames (3s at 50Hz)."""
    vm.call("set_damage_cooldown")
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150


def test_player_walking_top_row_does_not_trigger_heal(vm):
    """Regression for top-of-screen flicker: only touched pieces are repainted."""
    ent = 0x9000
    flag = vm.addr("floor_heal_needed")
    vm.write_u8(flag, 0)
    vm.write_entity(ent, x=20, w=4, y=48, h=16)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0
    # Touching only the top-left corner bracket sets only its bit
    vm.write_entity(ent, x=7, w=4, y=48, h=16)
    vm.call("clean_last_position_entity", hl=ent)
    assert vm.read_u8(flag) == 0b0000001


def test_redraw_player_only_when_enemy_overlaps(vm):
    """Verify redraw_player_if_enemy_overlap_asm skips redraw when no drawn enemy overlaps the player."""
    vm.call("initialize_player_asm")
    flag = vm.addr("frame_redraw_dirty")
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("spawn_puzzle_wave_asm", bc=0x6426)
    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=12, w=4, y=50, h=16)
    # Idle call with no PASS 3 enemy draw exits fast (<100T)
    vm.write_u8(vm.addr("enemy_drawn_mask"), 0)
    vm.write_u8(flag, 1)
    idle = vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(flag) == 0
    assert idle < 100
    # PASS 3 draw of non-overlapping enemy skips player repaint
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    vm.write_u8(flag, 1)
    far = vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(flag) == 0
    # PASS 3 draw of overlapping enemy repaints player on top
    epos = vm.addr("all_enemy_position")
    vm.write_bytes(epos, vm.read_bytes(ppos, 6))
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    vm.write_u8(flag, 1)
    near = vm.call("redraw_player_if_enemy_overlap_asm")
    assert near > far + 1000, "player must be repainted when a PASS 3 drawn enemy overlaps it"


def test_reset_attacks_stack_and_bounds(vm: TradAmsVM) -> None:
    """Verify reset_attacks_asm does not overwrite memory past the all_attacks buffer."""
    # Guard memory immediately after all_attacks against the old BC-clobber 256-loop bug
    guard_addr = vm.addr("all_attacks") + 10 * 5 + 10  # past max_attack_into_screen + aux
    vm.write_bytes(guard_addr, [0x5A] * 16)
    vm.call("reset_attacks_asm")
    assert vm.read_bytes(guard_addr, 16) == bytes([0x5A] * 16)


def test_shot_pierce_keeps_bullet_alive_and_uses_cooldown(vm: TradAmsVM) -> None:
    """Verify SHOT_PIERCE keeps the bullet active after hitting an enemy and applies a 4-tick cooldown."""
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
    vm.write_u8(vm.addr("active_attack_count"), 1)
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
    """Verify SHOT_PARABOLIC bullets arc over obstacles while airborne."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    # Place an obstacle right in front of the bullet at (42, 80)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x02)  # SHOT_PARABOLIC
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT, speed=2, life=15
    vm.write_u8(vm.addr("active_attack_count"), 1)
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
    """Verify SHOT_BOUNCE reverses bullet direction and negates speed once on obstacle impact."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x04)  # SHOT_BOUNCE
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT (dir=2, speed=2)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=40, w=2, y=82, h=6)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    vm.call("update_attacks_asm")
    # First hit bounces: stays active, dir flips 2->3 (LEFT), speed negates 2->-2 (0xFE)
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 1) == 0xFE
    assert vm.read_u8(atk + 3) == 3
    assert vm.read_u8(vm.addr("attack_bounced")) == 1


def test_combined_shot_flags_synergy_pierce_parabolic_bounce(vm: TradAmsVM) -> None:
    """Verify SHOT_PIERCE | SHOT_PARABOLIC | SHOT_BOUNCE combine cleanly in one bullet lifecycle."""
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
    vm.write_u8(vm.addr("active_attack_count"), 1)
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


def test_player_consumables_add_and_clamp(vm: TradAmsVM) -> None:
    """Verify player_add_consumables_values_asm adds/subtracts bits, keys, and mines and clamps at 99."""
    vm.call("initialize_player_asm")
    bag = vm.addr("player_bag")
    b0, k0, m0 = vm.read_u8(bag), vm.read_u8(bag + 1), vm.read_u8(bag + 2)

    vm.call("player_add_consumables_values_asm", a=0, e=5)
    vm.call("player_add_consumables_values_asm", a=1, e=3)
    vm.call("player_add_consumables_values_asm", a=2, e=2)
    assert vm.read_u8(bag) == b0 + 5
    assert vm.read_u8(bag + 1) == k0 + 3
    assert vm.read_u8(bag + 2) == m0 + 2

    # Subtract -2 from 5 -> 3; exceeding 99 clamps to 99
    vm.call("player_add_consumables_values_asm", a=0, e=0xFE)
    assert vm.read_u8(bag) == b0 + 3
    vm.call("player_add_consumables_values_asm", a=0, e=120)
    assert vm.read_u8(bag) == 99


def test_player_consumables_clamp_underflow_and_unsigned_upper_limit(vm: TradAmsVM) -> None:
    """Verify player_add_consumables_values_asm clamps negative underflows at 0 and large positives at limit."""
    vm.call("initialize_player_asm")
    bag = vm.addr("player_bag")
    limits = vm.addr("player_limit_bag")
    hud = vm.addr("hud_changes")

    for idx in (0, 1, 2):  # 0=coins, 1=keys, 2=mines
        limit = vm.read_u8(limits + idx)

        # Negative delta from 0 clamps to 0 and still sets HUD dirty flag
        vm.write_u8(bag + idx, 0)
        vm.write_u8(hud + 1 + idx, 0)
        vm.call("player_add_consumables_values_asm", a=idx, e=0xFE)  # -2
        assert vm.read_u8(bag + idx) == 0
        assert vm.read_u8(hud + 1 + idx) == 1

        # Negative delta larger than current count clamps to 0
        vm.write_u8(bag + idx, 1)
        vm.write_u8(hud + 1 + idx, 0)
        vm.call("player_add_consumables_values_asm", a=idx, e=0xFB)  # -5
        assert vm.read_u8(bag + idx) == 0
        assert vm.read_u8(hud + 1 + idx) == 1

        # Exact subtraction to 0 stores 0
        vm.write_u8(bag + idx, 3)
        vm.call("player_add_consumables_values_asm", a=idx, e=0xFD)  # -3
        assert vm.read_u8(bag + idx) == 0

        # Zero delta preserves current value
        vm.write_u8(bag + idx, 7)
        vm.call("player_add_consumables_values_asm", a=idx, e=0)
        assert vm.read_u8(bag + idx) == 7

        # Positive delta crossing signed 127 boundary clamps cleanly to player_limit_bag[idx]
        vm.write_u8(bag + idx, limit)
        vm.call("player_add_consumables_values_asm", a=idx, e=127)
        assert vm.read_u8(bag + idx) == limit

        # Positive delta causing 8-bit unsigned carry overflow clamps cleanly to player_limit_bag[idx]
        vm.write_u8(bag + idx, 200)
        vm.call("player_add_consumables_values_asm", a=idx, e=100)
        assert vm.read_u8(bag + idx) == limit


def test_player_update_movement_attack_mine_and_render_helpers(vm: TradAmsVM) -> None:
    """Verify player_update_asm movement, shooting, mine placement, and render/clean helpers."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_player_mines_asm")

    pos = vm.addr("player_position")
    vm.write_entity(pos, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("player_damage_cooldown"), 3)
    vm.write_u8(vm.addr("actual_action"), 0x04 | 0x10)  # RIGHT + SHOOT
    vm.call("player_update_asm")

    assert vm.read_u8(pos) > 36
    assert vm.read_u8(vm.addr("all_attacks")) == 1
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 2

    # Place mine with bit 6 after cooldown expires naturally via cooldown_control
    vm.write_u8(vm.addr("actual_action"), 0x01)
    for _ in range(12):
        vm.call("player_update_asm")
    vm.write_u8(vm.addr("player_bag") + 2, 2)
    vm.write_u8(vm.addr("actual_action"), 0x40)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_mines")) == 1

    # Non-blocking render/clean helpers
    vm.call("clean_moved_player_asm")
    vm.call("draw_player_early_asm")
    vm.call("draw_attack_asm")
    vm.call("clear_player_asm")


def test_bouncing_bullet_clean_marks_player_dirty_and_redraws(vm: TradAmsVM) -> None:
    """Verify cleaning a rect overlapping the player sets player_dirty_after and triggers redraw."""
    vm.call("init_core_sprites_asm")
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("player_dirty_after"), 0)

    # Clean a bullet rect overlapping player_position -> must mark player_dirty_after = 1
    bullet = 0x9600
    vm.write_entity(bullet, x=36, w=2, y=96, h=6, lx=36, ly=96)
    vm.call("clean_last_position_entity", hl=bullet)
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1

    # redraw_player_if_enemy_overlap_asm must repaint player and clear player_dirty_after
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(96 << 8) | 36)
    vram_p = vm.cpu.hl
    vm.write_bytes(vram_p, [0] * 4)
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert any(vm.read_bytes(vram_p, 4))



def test_player_dash_moves_grants_iframes_and_enforces_cooldown(vm: TradAmsVM) -> None:
    """Verify player dash (bit 7) moves on the trigger frame, grants i-frames, and enforces cooldown."""
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("room_obstacles_count"), 0)
    vm.write_u8(vm.addr("active_enemy_count"), 0)

    ppos = vm.addr("player_position")
    vm.write_u8(ppos + 0, 30)
    vm.write_u8(ppos + 2, 30)
    vm.write_u8(ppos + 3, 90)
    vm.write_u8(ppos + 5, 90)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT

    # Trigger dash via bit 7 (KEY_Q): executes 1st of 4 boosted steps on the same frame
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 3
    assert vm.read_u8(vm.addr("player_dash_cd")) == 35
    assert vm.read_u8(vm.addr("player_damage_cooldown")) >= 8
    assert vm.read_u8(ppos + 0) > 30

    # Release keys: dash continues stepping right across remaining 3 frames
    vm.write_u8(vm.addr("actual_action"), 0x00)
    for _ in range(3):
        vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0
    assert vm.read_u8(ppos + 0) > 32

    # Cannot re-trigger dash while on cooldown
    cd_before = vm.read_u8(vm.addr("player_dash_cd"))
    assert cd_before > 0
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0


def test_player_dash_same_frame_boosted_speed_collision_and_no_damage_blink(vm: TradAmsVM) -> None:
    """Verify Q-dash moves on the same frame faster than walking, reverts on obstacles, and stays solid."""
    vm.call("init_core_sprites_asm")
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("room_obstacles_count"), 0)
    vm.write_u8(vm.addr("active_enemy_count"), 0)

    ppos = vm.addr("player_position")
    base_spx = vm.read_u8(vm.addr("player_skills"))  # 1 byte/frame
    assert base_spx == 1

    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT

    # Pressing Q alone moves on the same player_update_asm call at boosted speed (> base_spx)
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    x_after = vm.read_u8(ppos + 0)
    assert x_after - 30 > base_spx, f"Expected boosted dash step > {base_spx}, got {x_after - 30}"
    assert vm.read_u8(vm.addr("player_dash_timer")) > 0

    # While player_dash_timer > 0, draw_player_asm stays solid even when player_damage_cooldown has bit 1 set
    vm.write_u8(vm.addr("player_damage_cooldown"), 6)  # bit 1 set -> would normally erase on damage blink
    vm.write_entity(ppos, x=x_after, w=4, y=90, h=16, lx=x_after, ly=90)
    vm.erase_box_vram(x_after, 90, 4, 16)
    vm.call("draw_player_asm")
    assert vm.read_box_nonzero_count(x_after, 90, 4, 16) > 0, "Dashing player must render solid, not blink-erased"

    # Once dash ends (player_dash_timer == 0), damage blink erasure still works when player_damage_cooldown & 2 != 0
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_damage_cooldown"), 6)
    vm.call("draw_player_asm")
    assert vm.read_box_nonzero_count(x_after, 90, 4, 16) == 0, "Damage invulnerability should still blink-erase"

    # Obstacle collision reversion still blocks boosted dash
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("active_enemy_count"), 0)
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=34, w=4, y=90, h=16)
    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT
    vm.write_u8(vm.addr("actual_action"), 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 0) == 30, "Boosted dash must revert when blocked by an obstacle"


def test_move_player_sticky_diagonal_facing(vm: TradAmsVM) -> None:
    """Verify move_player_bitmask preserves current player_vision during diagonal strafing."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")

    # 1. Hold Right (0x04) -> player_vision == 2
    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(action, 0x04)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2
    x1, y1 = vm.read_u8(ppos), vm.read_u8(ppos + 3)
    assert x1 > 30 and y1 == 90

    # 2. Add Down (0x05 = Right + Down) -> moves diagonally while keeping player_vision == 2
    vm.write_u8(action, 0x05)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2
    x2, y2 = vm.read_u8(ppos), vm.read_u8(ppos + 3)
    assert x2 > x1 and y2 > y1

    # 3. Switch vertical to Up (0x06 = Right + Up) -> moves diagonally while keeping player_vision == 2
    vm.write_u8(action, 0x06)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2
    x3, y3 = vm.read_u8(ppos), vm.read_u8(ppos + 3)
    assert x3 > x2 and y3 < y2

    # 4. Hold Down (0x01) -> player_vision == 0, then add Right (0x05) -> keeps player_vision == 0
    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(action, 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 0
    x4, y4 = vm.read_u8(ppos), vm.read_u8(ppos + 3)
    assert x4 == 30 and y4 > 90

    vm.write_u8(action, 0x05)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 0
    assert vm.read_u8(ppos) > x4 and vm.read_u8(ppos + 3) > y4

    # 5. Release Down leaving only Right (0x04) -> immediately switches player_vision to 2
    vm.write_u8(action, 0x04)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2


def test_player_mine_cooldown_independent_from_attack_cooldown(vm: TradAmsVM) -> None:
    """Verify player_place_mine uses player_mine_cooldown and neither blocks nor is blocked by player_attack."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_player_mines_asm")

    assert vm.read_u8(vm.addr("player_cooldown")) == 0
    assert vm.read_u8(vm.addr("player_mine_cooldown")) == 0

    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("player_bag") + 2, 3)  # 3 mines available

    # 1. Fire shot -> player_cooldown > 0 while player_mine_cooldown == 0
    vm.write_u8(vm.addr("actual_action"), 0x10)  # SPACE / Fire1
    vm.call("player_update_asm")
    shot_cd = vm.read_u8(vm.addr("player_cooldown"))
    assert shot_cd > 0
    assert vm.read_u8(vm.addr("player_mine_cooldown")) == 0
    assert vm.read_u8(vm.addr("all_attacks")) == 1

    # 2. Place mine immediately while player_cooldown > 0 -> succeeds and sets player_mine_cooldown == 20
    vm.write_u8(vm.addr("actual_action"), 0x40)  # KEY_E (Mine)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_mines_active")) == 1
    assert vm.read_u8(vm.addr("player_mine_cooldown")) == 20
    assert vm.read_u8(vm.addr("player_bag") + 2) == 2
    assert vm.read_u8(vm.addr("player_cooldown")) == shot_cd - 1

    # 3. Reset player_cooldown to 0 while player_mine_cooldown == 20 -> next tick can still fire!
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x10 | 0x40)  # Fire + Mine together
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("all_attacks")) == 1
    assert vm.read_u8(vm.addr("player_cooldown")) > 0
    # Mine was blocked by player_mine_cooldown (decremented 20 -> 19), bag count unchanged
    assert vm.read_u8(vm.addr("player_mine_cooldown")) == 19
    assert vm.read_u8(vm.addr("player_bag") + 2) == 2


def test_player_directional_dash_updates_facing_on_frame_1(vm: TradAmsVM) -> None:
    """Verify directional dash updates player_vision before lunging on frame 1 and preserves sticky diagonal facing."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")

    # Facing RIGHT (2), press LEFT + Q (0x88): must immediately face LEFT (3) and dash left by 2*spX (2)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(action, 0x80 | 0x08)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 3, "Frame 1 of LEFT+Q dash must update player_vision to LEFT (3)"
    assert vm.read_u8(ppos + 0) == 38, "Frame 1 of LEFT+Q dash must lunge left by 2*spX (no stale-facing right step)"
    assert vm.read_u8(vm.addr("player_dash_timer")) == 3

    # Sticky diagonal facing: facing RIGHT (2), press RIGHT+DOWN+Q (0x85) -> keeps vision == 2 and dashes right
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(action, 0x80 | 0x04 | 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2, "Sticky diagonal dash must preserve player_vision when held axis matches"
    assert vm.read_u8(ppos + 0) == 42
    assert vm.read_u8(ppos + 3) == 90, "Active dash frame must skip walk pass (no extra vertical walk)"


def test_player_dash_near_obstacle_does_not_snap_back(vm: TradAmsVM) -> None:
    """Verify skipping walk on dash frames prevents walk-pass obstacle collisions from cancelling the dash step."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")

    ppos = vm.addr("player_position")
    # Player at x=30 (w=4 -> 30..33), obstacle at x=36 (w=4 -> 36..39).
    # A 2-byte dash lands at x=32 (32..35, clear of obstacle), whereas an extra 1-byte walk would
    # hit x=33 (33..36, colliding) and previously snapped back to last_x=30.
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=36, w=4, y=90, h=16)
    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT

    vm.write_u8(vm.addr("actual_action"), 0x80 | 0x04)  # Q + RIGHT
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 0) == 32, "Dash step clear of obstacle must not snap back to frame start"

    # When on dash cooldown, pressing Q + RIGHT does not start a dash and runs normal walk (+spX = +1)
    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 10)
    vm.write_u8(vm.addr("actual_action"), 0x80 | 0x04)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0
    assert vm.read_u8(ppos + 0) == 31, "Pressing Q+RIGHT during dash cooldown must fall back to normal walk"


def test_player_dash_single_pass_speed_and_vertical_cap(vm: TradAmsVM) -> None:
    """Verify dash runs a single movement pass at player_limit (6 bytes X, 12 px Y) and caps vertical dash at 12 px."""
    ppos = vm.addr("player_position")
    skills = vm.addr("player_skills")
    action = vm.addr("actual_action")

    # 1. At player_limit (spX=4, spY=6): RIGHT+Q moves +6 (not +10), LEFT+Q moves -6
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(skills + 0, 4)  # max spX
    vm.write_u8(skills + 1, 6)  # max spY

    vm.write_entity(ppos, x=30, w=4, y=90, h=16, lx=30, ly=90)
    vm.write_u8(action, 0x80 | 0x04)  # Q + RIGHT
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 0) == 36, "Horizontal dash at player_limit must be capped at 6 bytes (no walk added)"

    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(action, 0x80 | 0x08)  # Q + LEFT
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 0) == 34, "Left dash at player_limit must be capped at -6 bytes"

    # 2. At player_limit (spY=6): DOWN+Q moves +12 (not +18), UP+Q moves -12
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(action, 0x80 | 0x01)  # Q + DOWN
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 3) == 102, "Down dash at player_limit must move +12 px (no walk added)"

    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(action, 0x80 | 0x02)  # Q + UP
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 3) == 78, "Up dash at player_limit must move -12 px (no walk added)"

    # 3. Above player_limit (spY=8 -> 2*spY=16): vertical dash must still be capped at 12 px
    vm.write_u8(skills + 1, 8)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(action, 0x80 | 0x01)  # Q + DOWN
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 3) == 102, "Down dash must be capped at 12 px even if spY > 6"

    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_dash_cd"), 0)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(action, 0x80 | 0x02)  # Q + UP
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 3) == 78, "Up dash must be capped at -12 px even if spY > 6"


def test_player_attack_and_mine_work_during_dash(vm: TradAmsVM) -> None:
    """Verify skipping walk during dash still executes player_attack (bit 4) and player_place_mine (bit 6)."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_player_mines_asm")

    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT
    vm.write_u8(vm.addr("player_bag") + 2, 2)  # 2 mines available

    # Frame 1: Dash RIGHT + Fire (0x80 | 0x04 | 0x10)
    vm.write_u8(vm.addr("actual_action"), 0x80 | 0x04 | 0x10)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 3
    assert vm.read_u8(ppos + 0) == 38, "Dash step should move +2 bytes right"
    assert vm.read_u8(vm.addr("all_attacks")) == 1, "Attack must still fire on an active dash frame"
    assert vm.read_u8(vm.addr("player_cooldown")) > 0

    # Frame 2 (mid-dash): Place mine (0x40) while dash continues
    vm.write_u8(vm.addr("actual_action"), 0x40)
    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 2
    assert vm.read_u8(ppos + 0) == 40, "Dash step should continue +2 bytes right"
    assert vm.read_u8(vm.addr("player_mines_active")) == 1, "Mine must still place on an active dash frame"
    assert vm.read_u8(vm.addr("player_mine_cooldown")) == 20
    assert vm.read_u8(vm.addr("player_bag") + 2) == 1




def test_player_cursor_aim_standing_and_independent_kiting(vm: TradAmsVM) -> None:
    """Verify aim_action aims/fires while standing still and kiting independently of WASD movement."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    # initialize_player_asm must clear aim_action
    vm.write_u8(vm.addr("aim_action"), 0x0F)
    vm.call("initialize_player_asm")
    assert vm.read_u8(vm.addr("aim_action")) == 0

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    aim = vm.addr("aim_action")
    dirty = vm.addr("frame_redraw_dirty")
    atk = vm.addr("all_attacks")

    # 1. Standing still (actual_action == 0) + Key_CursorRight (0x04):
    #    updates player_vision -> 2, updates last_vision (select_player_sprite), marks dirty, fires RIGHT
    vm.write_entity(ppos, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vision, 0)
    vm.write_u8(vision + 1, 0)
    vm.write_u8(dirty, 0)
    vm.write_u8(action, 0x00)
    vm.write_u8(aim, 0x04)  # CursorRight
    vm.call("player_update_asm")

    assert vm.read_u8(vision) == 2
    assert vm.read_u8(vision + 1) == 2
    assert vm.read_u8(dirty) == 1
    assert vm.read_u8(ppos) == 36
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2  # bullet direction == RIGHT

    # 2. Moving Left (A = 0x08) while aiming Right (0x04):
    #    moves left (x decreases) while keeping vision == 2 and firing RIGHT
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(action, 0x08)  # Left
    vm.write_u8(aim, 0x04)     # CursorRight
    vm.call("player_update_asm")

    assert vm.read_u8(ppos) < 36
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2

    # 3. Switch cursor aim to Up (0x02) while still moving Left (0x08):
    #    moves left while updating facing and shot direction to UP (1)
    x_prev = vm.read_u8(ppos)
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(dirty, 0)
    vm.write_u8(action, 0x08)  # Left
    vm.write_u8(aim, 0x02)     # CursorUp
    vm.call("player_update_asm")

    assert vm.read_u8(ppos) < x_prev
    assert vm.read_u8(vision) == 1
    assert vm.read_u8(vision + 1) == 1
    assert vm.read_u8(dirty) == 1
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 1  # UP


def test_player_hold_fire_strafe_lock_and_release(vm: TradAmsVM) -> None:
    """Verify holding SPACE/Joy0_Fire1 locks player_vision while backpedaling and releasing restores facing."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    atk = vm.addr("all_attacks")

    vm.write_entity(ppos, x=40, w=4, y=92, h=16, lx=40, ly=92)
    vm.write_u8(vm.addr("aim_action"), 0)

    # 1. Face RIGHT by moving Right without fire
    vm.write_u8(action, 0x04)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2
    x1 = vm.read_u8(ppos)
    assert x1 > 40

    # 2. Hold SPACE (0x10) + move Left (0x08) -> backpedals left while facing/firing RIGHT
    vm.write_u8(action, 0x10 | 0x08)
    vm.call("player_update_asm")
    x2 = vm.read_u8(ppos)
    assert x2 < x1
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2  # shot fired RIGHT

    # 3. Hold SPACE (0x10) + move Down (0x01) -> strafes down while facing stays locked RIGHT
    y2 = vm.read_u8(ppos + 3)
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(action, 0x10 | 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 3) > y2
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2

    # 4. Release SPACE while moving Left (0x08) -> normal movement-driven facing resumes (LEFT = 3)
    vm.write_u8(action, 0x08)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 3
    assert vm.read_u8(vision + 1) == 3




def test_capped_max_life_and_skill_upgrades_set_hud_dirty_flags(vm: TradAmsVM) -> None:
    """Verify clamping max_life to player_limit_skills increments both hud_changes and hud_changes+4."""
    vm.call("initialize_player_asm")
    skills = vm.addr("player_skills")
    limits = vm.addr("player_limit_skills")
    hud = vm.addr("hud_changes")

    # Set max_life one step below cap, clear all HUD dirty flags, apply +2 max_life (clamps to cap)
    max_life_limit = vm.read_u8(limits + 3)
    vm.write_u8(skills + 3, max_life_limit - 1)
    vm.write_bytes(hud, [0, 0, 0, 0, 0])
    vm.call("player_add_skills_values_asm", a=3, e=2)

    assert vm.read_u8(skills + 3) == max_life_limit
    assert vm.read_u8(hud) == 1
    assert vm.read_u8(hud + 4) == 1

    # Also verify non-life skill cap (Attack Damage, index 4) increments hud_changes+4 without hud_changes
    dmg_limit = vm.read_u8(limits + 4)
    vm.write_u8(skills + 4, dmg_limit - 1)
    vm.write_bytes(hud, [0, 0, 0, 0, 0])
    vm.call("player_add_skills_values_asm", a=4, e=5)

    assert vm.read_u8(skills + 4) == dmg_limit
    assert vm.read_u8(hud) == 0
    assert vm.read_u8(hud + 4) == 1


def test_capped_consumable_updates_only_bag_hud_flag(vm: TradAmsVM) -> None:
    """Verify clamping a consumable at player_limit_bag sets only its bag HUD flag and not skill/life HUD flags."""
    vm.call("initialize_player_asm")
    bag = vm.addr("player_bag")
    limits = vm.addr("player_limit_bag")
    hud = vm.addr("hud_changes")

    for idx in (0, 1, 2):
        limit = vm.read_u8(limits + idx)
        vm.write_u8(bag + idx, limit - 1)
        vm.write_bytes(hud, [0, 0, 0, 0, 0])
        vm.call("player_add_consumables_values_asm", a=idx, e=5)

        assert vm.read_u8(bag + idx) == limit
        assert vm.read_u8(hud + 1 + idx) == 1
        assert vm.read_u8(hud) == 0
        assert vm.read_u8(hud + 4) == 0


def test_player_dash_cursor_aim_kiting_and_mid_dash_aim_change(vm: TradAmsVM) -> None:
    """Verify cursor-aim kiting dashes along held movement and ignores mid-dash aim changes."""
    vm.write_u8(vm.addr("player_dash_dir"), 3)
    vm.call("initialize_player_asm")
    assert vm.read_u8(vm.addr("player_dash_dir")) == 0
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    aim = vm.addr("aim_action")
    atk = vm.addr("all_attacks")
    dash_dir = vm.addr("player_dash_dir")
    dash_timer = vm.addr("player_dash_timer")

    # Facing RIGHT (2), aim RIGHT (0x04), press LEFT + Q (0x88):
    # must latch LEFT (3), dash left, keep vision RIGHT (2), and fire RIGHT
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(aim, 0x04)
    vm.write_u8(action, 0x80 | 0x08)
    vm.call("player_update_asm")

    assert vm.read_u8(dash_dir) == 3
    assert vm.read_u8(dash_timer) == 3
    assert vm.read_u8(ppos + 0) == 38
    assert vm.read_u8(ppos + 3) == 90
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2

    # Tick 2: switch cursor aim to UP (0x02) and release WASD -> vision/shot turn UP, dash keeps going LEFT
    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(aim, 0x02)
    vm.write_u8(action, 0x00)
    vm.call("player_update_asm")

    assert vm.read_u8(dash_dir) == 3
    assert vm.read_u8(dash_timer) == 2
    assert vm.read_u8(ppos + 0) == 36
    assert vm.read_u8(ppos + 3) == 90
    assert vm.read_u8(vision) == 1
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 1

    # Ticks 3 & 4: switch cursor aim to DOWN (0x01) -> dash finishes remaining 2 ticks LEFT
    vm.write_u8(aim, 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(ppos + 0) == 34
    assert vm.read_u8(ppos + 3) == 90
    assert vm.read_u8(vision) == 0

    vm.call("player_update_asm")
    assert vm.read_u8(dash_timer) == 0
    assert vm.read_u8(ppos + 0) == 32
    assert vm.read_u8(ppos + 3) == 90
    assert vm.read_u8(vision) == 0


def test_player_dash_strafe_lock_kiting_keeps_facing_and_dashes_held_dir(vm: TradAmsVM) -> None:
    """Verify SPACE strafe-lock kiting dashes along held movement for all 4 ticks while firing along locked facing."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    atk = vm.addr("all_attacks")

    # Facing RIGHT (2), hold SPACE (0x10) + LEFT (0x08) + Q (0x80)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(vm.addr("aim_action"), 0)
    vm.write_u8(action, 0x80 | 0x10 | 0x08)
    vm.call("player_update_asm")

    assert vm.read_u8(vm.addr("player_dash_dir")) == 3
    assert vm.read_u8(vm.addr("player_dash_timer")) == 3
    assert vm.read_u8(ppos + 0) == 38
    assert vm.read_u8(ppos + 3) == 90
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 3) == 2

    # Remaining 3 ticks: hold SPACE + DOWN (0x11) -> dash continues LEFT, facing stays RIGHT
    vm.write_u8(action, 0x10 | 0x01)
    for expected_x in (36, 34, 32):
        vm.call("player_update_asm")
        assert vm.read_u8(ppos + 0) == expected_x
        assert vm.read_u8(ppos + 3) == 90
        assert vm.read_u8(vision) == 2
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0


def test_player_dash_mid_flight_wasd_change_does_not_veer(vm: TradAmsVM) -> None:
    """Verify changing WASD keys mid-dash updates player_vision without veering remaining dash ticks."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")

    # Start LEFT dash (0x88) while initially facing RIGHT (2)
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(vm.addr("aim_action"), 0)
    vm.write_u8(action, 0x80 | 0x08)
    vm.call("player_update_asm")

    assert vm.read_u8(vm.addr("player_dash_dir")) == 3
    assert vm.read_u8(vision) == 3
    assert vm.read_u8(ppos + 0) == 38
    assert vm.read_u8(ppos + 3) == 90

    # Tick 2: hold RIGHT (0x04) -> vision flips RIGHT (2), dash still moves LEFT
    vm.write_u8(action, 0x04)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 2
    assert vm.read_u8(ppos + 0) == 36
    assert vm.read_u8(ppos + 3) == 90

    # Ticks 3 & 4: hold DOWN (0x01) -> vision flips DOWN (0), dash still completes LEFT
    vm.write_u8(action, 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(vision) == 0
    assert vm.read_u8(ppos + 0) == 34
    assert vm.read_u8(ppos + 3) == 90

    vm.call("player_update_asm")
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0
    assert vm.read_u8(ppos + 0) == 32
    assert vm.read_u8(ppos + 3) == 90


def test_player_dash_standing_fallback_and_sticky_diagonal_preservation(vm: TradAmsVM) -> None:
    """Verify standing dash falls back to player_vision and sticky diagonal dash preserves matching axis."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    aim = vm.addr("aim_action")
    dash_dir = vm.addr("player_dash_dir")
    step_y = min(vm.read_u8(vm.addr("player_skills") + 1) * 2, 12)

    # 1. Standing dash (no movement bits): falls back to player_vision (UP = 1) for all 4 ticks
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 1)
    vm.write_u8(aim, 0)
    vm.write_u8(action, 0x80)
    vm.call("player_update_asm")
    assert vm.read_u8(dash_dir) == 1
    assert vm.read_u8(ppos + 0) == 40
    assert vm.read_u8(ppos + 3) == 90 - step_y

    vm.write_u8(action, 0x04)  # Mid-dash RIGHT input must not redirect standing UP dash
    for tick in range(2, 5):
        vm.call("player_update_asm")
        assert vm.read_u8(ppos + 0) == 40
        assert vm.read_u8(ppos + 3) == 90 - tick * step_y
    assert vm.read_u8(vm.addr("player_dash_timer")) == 0

    # 2. Sticky diagonal dash with cursor-aim held: facing RIGHT (2), RIGHT+DOWN+Q -> latches RIGHT (2)
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 2)
    vm.write_u8(aim, 0x04)
    vm.write_u8(action, 0x80 | 0x04 | 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(dash_dir) == 2
    assert vm.read_u8(ppos + 0) == 42
    assert vm.read_u8(ppos + 3) == 90

    # 3. Sticky diagonal dash with strafe-lock held: facing DOWN (0), SPACE+RIGHT+DOWN+Q -> latches DOWN (0)
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_entity(ppos, x=40, w=4, y=90, h=16, lx=40, ly=90)
    vm.write_u8(vision, 0)
    vm.write_u8(aim, 0)
    vm.write_u8(action, 0x80 | 0x10 | 0x04 | 0x01)
    vm.call("player_update_asm")
    assert vm.read_u8(dash_dir) == 0
    assert vm.read_u8(ppos + 0) == 40
    assert vm.read_u8(ppos + 3) == 90 + step_y
def test_shot_spawn_right_edge_rejected_without_sfx_or_wall_notch(vm: TradAmsVM) -> None:
    """Verify firing RIGHT at player_x=71 rejects spawn without playing shot SFX or notching right wall VRAM."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    # Paint right wall sentinel bytes at x=76..79 across y=80..120
    for y in range(80, 120):
        vm.write_bytes(vm.cpc_vram_addr(76, y), [0xAA, 0xAA, 0xAA, 0xAA])

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    atk = vm.addr("all_attacks")
    active_cnt = vm.addr("active_attack_count")
    sfx_active = vm.addr("sfx_active")

    # At player_x=71 (w=4), RIGHT shot would spawn at x=75 (overlapping right wall at x=76)
    vm.write_entity(ppos, x=71, w=4, y=92, h=16, lx=71, ly=92)
    vm.write_u8(vision, 2)  # RIGHT
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(vm.addr("audio_muted"), 0)
    vm.write_u8(sfx_active, 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)

    vm.call("player_attack")
    assert vm.read_u8(atk) == 0
    assert vm.read_u8(active_cnt) == 0
    assert vm.read_u8(sfx_active) == 0

    # Run update and draw passes and verify right wall VRAM is completely untouched
    vm.call("update_attacks_asm")
    vm.call("draw_attack_asm")
    for y in range(80, 120):
        assert vm.read_bytes(vm.cpc_vram_addr(76, y), 4) == bytes([0xAA, 0xAA, 0xAA, 0xAA])

    # Wrapped coordinate near 0/255: player_x=1 firing LEFT wraps spawn_x to 0xFF and must reject cleanly
    vm.write_entity(ppos, x=1, w=4, y=92, h=16, lx=1, ly=92)
    vm.write_u8(vision, 3)  # LEFT
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(sfx_active, 0)
    vm.call("player_attack")
    assert vm.read_u8(atk) == 0
    assert vm.read_u8(active_cnt) == 0
    assert vm.read_u8(sfx_active) == 0

    # Valid RIGHT shot at player_x=69 (spawn_x=73 < 74) must succeed and play shot SFX
    vm.write_entity(ppos, x=69, w=4, y=92, h=16, lx=69, ly=92)
    vm.write_u8(vision, 2)  # RIGHT
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(sfx_active, 0)
    vm.call("player_attack")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(active_cnt) == 1
    assert vm.read_u8(sfx_active) == 1


def test_shot_spawn_bottom_edge_rejected_without_sfx_or_wall_notch(vm: TradAmsVM) -> None:
    """Verify firing DOWN at player_y=162..166 rejects spawn without playing shot SFX or notching bottom wall VRAM."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    # Paint bottom wall sentinel bytes at y=183..191 across x=36..44
    for y in range(183, 192):
        vm.write_bytes(vm.cpc_vram_addr(36, y), [0x55] * 8)

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    atk = vm.addr("all_attacks")
    active_cnt = vm.addr("active_attack_count")
    sfx_active = vm.addr("sfx_active")
    vm.write_u8(vm.addr("audio_muted"), 0)

    for py in range(162, 167):
        vm.write_entity(ppos, x=38, w=4, y=py, h=16, lx=38, ly=py)
        vm.write_u8(vision, 0)  # DOWN
        vm.write_u8(vm.addr("player_cooldown"), 0)
        vm.write_u8(sfx_active, 0)
        vm.write_u8(vm.addr("sfx_prio"), 0)

        vm.call("player_attack")
        assert vm.read_u8(atk) == 0, f"expected DOWN shot rejected at player_y={py}"
        assert vm.read_u8(active_cnt) == 0
        assert vm.read_u8(sfx_active) == 0

        vm.call("update_attacks_asm")
        vm.call("draw_attack_asm")

    for y in range(183, 192):
        assert vm.read_bytes(vm.cpc_vram_addr(36, y), 8) == bytes([0x55] * 8)

    # Valid DOWN shot at player_y=160 (spawn_y=176 < 177) must succeed and play shot SFX
    vm.write_entity(ppos, x=38, w=4, y=160, h=16, lx=38, ly=160)
    vm.write_u8(vision, 0)  # DOWN
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(sfx_active, 0)
    vm.write_u8(vm.addr("sfx_prio"), 0)
    vm.call("player_attack")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(active_cnt) == 1
    assert vm.read_u8(sfx_active) == 1


def test_shot_bounce_reverts_position_and_recovers_over_multiple_ticks(vm: TradAmsVM) -> None:
    """Verify SHOT_BOUNCE reverts (x, y) to (last_x, last_y) on obstacle impact and travels away cleanly."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x04)  # SHOT_BOUNCE
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT (dir=2, speed=2, life=15)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6, lx=40, ly=82)
    vm.write_u8(vm.addr("attack_bounced"), 0)

    # Tick 1: moves to x=42 -> hits obstacle -> bounces and reverts to (40, 82)
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 1) == 0xFE  # speed = -2
    assert vm.read_u8(atk + 3) == 3     # LEFT
    assert vm.read_u8(vm.addr("attack_bounced")) == 1
    assert vm.read_u8(pos) == 40
    assert vm.read_u8(pos + 3) == 82

    # Tick 2 & 3: bullet stays alive and travels LEFT away from the obstacle
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos) == 38
    assert vm.read_u8(pos + 3) == 82

    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos) == 36
    assert vm.read_u8(pos + 3) == 82


def test_shot_bounce_parabolic_resets_arc_and_recovers_over_multiple_ticks(vm: TradAmsVM) -> None:
    """Verify SHOT_BOUNCE | SHOT_PARABOLIC reverts (x, y), resets attack_arc_step to 0, and arcs cleanly on return."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=42, w=4, y=80, h=16)

    vm.call("player_add_shot_flag_asm", a=0x06)  # SHOT_PARABOLIC | SHOT_BOUNCE
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 2, 15, 2, 4])  # RIGHT (dir=2, speed=2, life=15)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    pos = vm.cpu.hl
    vm.write_entity(pos, x=40, w=2, y=82, h=6, lx=40, ly=82)
    vm.write_u8(vm.addr("attack_bounced"), 0)
    # Near end of arc (>= 14) so obstacle collision is active on descent
    vm.write_u8(vm.addr("attack_arc_step"), 14)

    # Tick 1: descends into obstacle at x=42 -> bounces, reverts to (40, 82), resets arc step to 0
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(atk + 1) == 0xFE  # speed = -2
    assert vm.read_u8(atk + 3) == 3     # LEFT
    assert vm.read_u8(vm.addr("attack_bounced")) == 1
    assert vm.read_u8(vm.addr("attack_arc_step")) == 0
    assert vm.read_u8(pos) == 40
    assert vm.read_u8(pos + 3) == 82

    # Tick 2: travels LEFT and arcs UPWARD (PARABOLIC_ARC_DY[0] = -3) with arc_step advancing to 1
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos) == 38
    assert vm.read_u8(pos + 3) < 82
    assert vm.read_u8(vm.addr("attack_arc_step")) == 1

    # Tick 3: continues LEFT and upward along the fresh return arc
    y_after_tick2 = vm.read_u8(pos + 3)
    vm.call("update_attacks_asm")
    assert vm.read_u8(atk) == 1
    assert vm.read_u8(pos) == 36
    assert vm.read_u8(pos + 3) < y_after_tick2
    assert vm.read_u8(vm.addr("attack_arc_step")) == 2


def test_blink_off_full_pass1_to_pass3_leaves_no_cutout_over_enemy_and_floor_art(vm: TradAmsVM) -> None:
    """Verify blink-off frames preserve frame_redraw_dirty for PASS 2 and never punch a PASS 3 cutout."""
    vm.call("init_core_sprites_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_player_mines_asm")
    vm.clear_playfield_vram()

    # Place player over the center room floor-art emblem and spawn an overlapping enemy
    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.write_u8(vm.addr("actual_room"), 0)

    # Spawn a Robot enemy in slot 0 overlapping the player
    edef = vm.addr("all_defined_enemies")
    vm.write_bytes(edef, [1, 0, 0, 1, 0])  # active=1, type=1 (ROBOT)
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.write_u8(vm.addr("active_enemy_count"), 1)
    vm.write_u8(vm.addr("active_enemy_list"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)

    # Initial room floor art + player draw
    vm.call("draw_room_floor_art")
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")

    # Configure a stationary blink-off frame (player_dash_timer == 0, cooldown & 2 != 0)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_damage_cooldown"), 6)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)

    # PASS 1: clean_moved_player_asm -> redraw_room_floor_art_asm -> draw_player_early_asm
    vm.call("clean_moved_player_asm")
    vm.call("redraw_room_floor_art_asm")
    vm.call("draw_player_early_asm")

    assert vm.read_u8(vm.addr("frame_redraw_dirty")) == 1, "PASS 1 blink-off must leave frame_redraw_dirty=1 for PASS 2"
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0, "draw_player_early_asm must clear player_dirty_after"

    # PASS 2 & PASS 3: heal floor art and redraw overlapping enemy
    vm.call("draw_dirty_obstacles_asm")
    vm.call("draw_stairs_asm")
    vm.call("draw_special_room_asm")
    vm.call("draw_objects_asm")
    vm.call("draw_enemy_hazards_asm")
    vm.call("draw_player_mines_asm")
    vm.call("clean_moved_enemies_asm")
    vm.call("redraw_room_floor_art_asm")
    vm.call("draw_objects_asm")
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.call("draw_all_enemies_asm")
    vm.call("draw_front_mines_asm")
    vm.call("draw_attack_asm")

    before_rpo = vm.read_box_vram(38, 92, 4, 16)
    assert any(any(row) for row in before_rpo), (
        "Overlapping enemy and healed floor art must be visible before PASS 3 overlap check"
    )

    # End of PASS 3: redraw_player_if_enemy_overlap_asm must NOT punch a 4x16 black cutout
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_u8(vm.addr("frame_redraw_dirty")) == 0
    assert vm.read_box_vram(38, 92, 4, 16) == before_rpo, (
        "PASS 3 blink-off guard must preserve overlapping enemy and floor art without erasing"
    )

    # Edge case: player_dirty_after=1 from floor heal/bullet clean with no enemy overlap on blink-off still skips erase
    vm.call("reset_enemies_room_asm")
    vm.call("draw_room_floor_art")
    floor_only = vm.read_box_vram(38, 92, 4, 16)
    assert any(any(row) for row in floor_only), (
        "Floor art must be visible under player before blink-off overlap check"
    )
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_u8(vm.addr("frame_redraw_dirty")) == 0
    assert vm.read_box_vram(38, 92, 4, 16) == floor_only

    # Solid dash rendering (player_dash_timer > 0) and blink-on overlap redraws still repaint the player
    vm.erase_box_vram(38, 92, 4, 16)
    vm.write_u8(vm.addr("player_dash_timer"), 2)
    vm.write_u8(vm.addr("player_damage_cooldown"), 6)
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_box_nonzero_count(38, 92, 4, 16) > 0, "Dashing player must still repaint on overlap"

    vm.erase_box_vram(38, 92, 4, 16)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_damage_cooldown"), 4)  # bit 1 clear -> blink-on
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_box_nonzero_count(38, 92, 4, 16) > 0, "Blink-on player must still repaint on overlap"


def test_stationary_cursor_aim_and_wall_blocked_turns_erase_old_asymmetric_pixels(vm: TradAmsVM) -> None:
    """Verify stationary cursor-aim turns and wall-blocked turns erase old asymmetric sprite pixels before drawing."""
    vm.call("init_core_sprites_asm")
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_attacks_asm")
    vm.clear_playfield_vram()

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    action = vm.addr("actual_action")
    aim = vm.addr("aim_action")
    clean_dirty = vm.addr("player_clean_dirty")
    redraw_dirty = vm.addr("frame_redraw_dirty")

    # initialize_player_asm must clear player_clean_dirty
    vm.write_u8(clean_dirty, 1)
    vm.call("initialize_player_asm")
    assert vm.read_u8(clean_dirty) == 0

    def render_reference(facing: int) -> list[bytes]:
        vm.erase_box_vram(36, 92, 4, 16)
        vm.write_entity(ppos, x=36, w=4, y=92, h=16, lx=36, ly=92)
        vm.write_u8(vision, facing)
        vm.write_u8(vision + 1, (facing + 1) & 3)
        vm.write_u8(action, 0)
        vm.write_u8(aim, 1 << facing)
        vm.call("player_update_asm")
        vm.call("reset_attacks_asm")
        vm.write_u8(vm.addr("player_cooldown"), 0)
        vm.erase_box_vram(36, 92, 4, 16)
        vm.write_u8(redraw_dirty, 1)
        vm.call("draw_player_asm")
        return vm.read_box_vram(36, 92, 4, 16)

    expected_down = render_reference(0)
    expected_right = render_reference(2)
    expected_left = render_reference(3)
    assert expected_right != expected_left and expected_left != expected_down

    # 1. Stationary cursor-aim turn: RIGHT (2) -> LEFT (3)
    vm.erase_box_vram(36, 92, 4, 16)
    vm.write_entity(ppos, x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vision, 2)
    vm.write_u8(vision + 1, 0)
    vm.write_u8(action, 0)
    vm.write_u8(aim, 0x04)  # CursorRight
    vm.call("player_update_asm")
    vm.call("clean_moved_player_asm")
    vm.call("draw_player_early_asm")
    assert vm.read_box_vram(36, 92, 4, 16) == expected_right

    vm.call("reset_attacks_asm")
    vm.write_u8(vm.addr("player_cooldown"), 0)
    vm.write_u8(redraw_dirty, 0)
    vm.write_u8(clean_dirty, 0)
    vm.write_u8(action, 0)
    vm.write_u8(aim, 0x08)  # CursorLeft while standing still
    vm.call("player_update_asm")
    assert vm.read_u8(ppos) == 36 and vm.read_u8(ppos + 3) == 92
    assert vm.read_u8(vision) == 3 and vm.read_u8(vision + 1) == 3
    assert vm.read_u8(clean_dirty) == 1
    assert vm.read_u8(redraw_dirty) == 1

    vm.call("clean_moved_player_asm")
    assert vm.read_u8(clean_dirty) == 0
    vm.call("draw_player_early_asm")
    assert vm.read_box_vram(36, 92, 4, 16) == expected_left, (
        "Stationary cursor-aim turn must erase old RIGHT pixels before drawing LEFT sprite"
    )

    # 2. Stationary wall-blocked turn: LEFT (3) -> RIGHT (2) blocked by obstacle at x=40
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_entity(vm.addr("room_obstacles"), x=40, w=4, y=92, h=16)
    vm.write_u8(redraw_dirty, 0)
    vm.write_u8(clean_dirty, 0)
    vm.write_u8(aim, 0)
    vm.write_u8(action, 0x04)  # Move Right into blocking obstacle
    vm.call("player_update_asm")
    assert vm.read_u8(ppos) == 36 and vm.read_u8(ppos + 3) == 92, "Obstacle must keep player stationary"
    assert vm.read_u8(vision) == 2 and vm.read_u8(vision + 1) == 2
    assert vm.read_u8(clean_dirty) == 1
    assert vm.read_u8(redraw_dirty) == 1

    vm.call("clean_moved_player_asm")
    assert vm.read_u8(clean_dirty) == 0
    vm.call("draw_player_early_asm")
    assert vm.read_box_vram(36, 92, 4, 16) == expected_right, (
        "Stationary wall-blocked turn must erase old LEFT pixels before drawing RIGHT sprite"
    )

    # 3. Stationary turn during a blink-off frame: RIGHT (2) -> DOWN (0)
    vm.write_u8(vm.addr("player_dash_timer"), 0)
    vm.write_u8(vm.addr("player_damage_cooldown"), 7)  # decrements to 6 in player_update_asm -> blink-off
    vm.write_u8(redraw_dirty, 0)
    vm.write_u8(clean_dirty, 0)
    vm.write_u8(action, 0)
    vm.write_u8(aim, 0x01)  # CursorDown
    vm.call("player_update_asm")
    vm.call("clean_moved_player_asm")
    vm.call("draw_player_early_asm")
    assert vm.read_u8(clean_dirty) == 0
    assert vm.read_u8(redraw_dirty) == 1
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0
    assert vm.read_box_nonzero_count(36, 92, 4, 16) == 0, "Blink-off stationary turn must erase old facing"

    # Next blink-on frame renders the new DOWN facing cleanly
    vm.write_u8(vm.addr("player_damage_cooldown"), 4)  # blink-on
    vm.call("clean_moved_player_asm")
    vm.call("draw_player_early_asm")
    assert vm.read_box_vram(36, 92, 4, 16) == expected_down


def test_player_life_damage_clamps_underflow_to_zero(vm: TradAmsVM) -> None:
    """Verify overkill, exact lethal, and repeated 0-HP hits clamp player_life to 0 instead of wrapping."""
    vm.call("initialize_player_asm")
    life_addr = vm.addr("player_life")
    changes_addr = vm.addr("hud_changes")
    dirty_addr = vm.addr("hud_dirty_mask")

    # Overkill hit: 1 HP + (-2) must clamp to 0, not wrap to 0xFF
    vm.write_u8(life_addr, 1)
    vm.write_u8(changes_addr, 0)
    vm.write_u8(dirty_addr, 0)
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(life_addr) == 0
    assert vm.read_u8(changes_addr) > 0
    assert vm.read_u8(dirty_addr) == 1

    # Larger overkill hit: 1 HP + (-4) -> 0
    vm.write_u8(life_addr, 1)
    vm.call("player_add_skills_values_asm", a=2, e=0xFC)
    assert vm.read_u8(life_addr) == 0

    # Exact lethal hit: 2 HP + (-2) -> 0
    vm.write_u8(life_addr, 2)
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(life_addr) == 0

    # Repeated hits while already at 0 HP stay clamped at 0
    vm.call("player_add_skills_values_asm", a=2, e=0xFF)
    assert vm.read_u8(life_addr) == 0
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(life_addr) == 0

    # Non-fatal damage continues to subtract normally
    vm.write_u8(life_addr, 4)
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(life_addr) == 2


def test_player_life_heal_ignored_at_zero_hp(vm: TradAmsVM) -> None:
    """Verify same-frame heart pickups cannot revive a dead player at 0 HP."""
    vm.call("initialize_player_asm")
    life_addr = vm.addr("player_life")
    max_life = vm.read_u8(vm.addr("player_skills") + 3)
    changes_addr = vm.addr("hud_changes")
    dirty_addr = vm.addr("hud_dirty_mask")

    # Lethal overkill reduces HP to 0
    vm.write_u8(life_addr, 1)
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(life_addr) == 0

    # Half Heart (+1), Full Heart (+2), and large heal (+20) must be ignored at 0 HP
    for heal_delta in (1, 2, 20):
        vm.write_u8(changes_addr, 0)
        vm.write_u8(dirty_addr, 0)
        vm.call("player_add_skills_values_asm", a=2, e=heal_delta)
        assert vm.read_u8(life_addr) == 0
        assert vm.read_u8(changes_addr) == 0
        assert vm.read_u8(dirty_addr) == 0

    # Normal healing while alive (>= 1 HP) still works and clamps to max_life
    vm.write_u8(life_addr, 1)
    vm.call("player_add_skills_values_asm", a=2, e=1)
    assert vm.read_u8(life_addr) == 2
    vm.call("player_add_skills_values_asm", a=2, e=20)
    assert vm.read_u8(life_addr) == max_life


def test_death_frame_hud_draws_empty_hearts_after_overkill(vm: TradAmsVM) -> None:
    """Verify draw_player_life_hud renders all hearts empty on the death frame after overkill damage."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.erase_box_vram(0, 0, 20, 8)

    skills_addr = vm.addr("player_skills")
    changes_addr = vm.addr("hud_changes")

    # Start with 3 heart containers (max_life=6) and 1 HP (half heart)
    vm.write_u8(skills_addr + 2, 1)
    vm.write_u8(skills_addr + 3, 6)
    vm.write_u8(changes_addr, 1)
    vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_heart_bar(3) == TradAmsVM.render_heart_bar(1, 6)

    # Take overkill damage (-2) -> player_life clamps to 0 and HUD draws all empty hearts
    vm.call("player_add_skills_values_asm", a=2, e=0xFE)
    assert vm.read_u8(vm.addr("player_life")) == 0
    vm.call("draw_player_life_hud", hl=changes_addr)
    assert vm.read_u8(vm.addr("hud_last_life")) == 0
    empty_hearts = TradAmsVM.render_heart_bar(0, 6)
    full_hearts = TradAmsVM.render_heart_bar(6, 6)
    assert empty_hearts != full_hearts
    assert vm.read_heart_bar(3) == empty_hearts


def test_player_attack_loads_ix_skills_and_propagates_upgrades(vm: TradAmsVM) -> None:
    """Verify player_attack loads IX with player_skills even when IX is poisoned, including after stat upgrades."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_attacks_asm")

    ppos = vm.addr("player_position")
    vision = vm.addr("player_vision")
    skills = vm.addr("player_skills")
    cooldown = vm.addr("player_cooldown")
    atk = vm.addr("all_attacks")
    active_cnt = vm.addr("active_attack_count")

    # Poison IX with a scratch address containing sentinel bytes distinct from player_skills
    sentinel_addr = 0xB800
    vm.write_bytes(sentinel_addr, [0xA1, 0xA2, 0xA3, 0xA4, 0x77, 0x66, 0x55, 0x44])

    init_damage = vm.read_u8(skills + 4)
    init_fire_rate = vm.read_u8(skills + 5)
    init_speed = vm.read_u8(skills + 6)
    init_range = vm.read_u8(skills + 7)
    assert init_damage != 0x77
    assert init_speed != 0x55
    assert init_range != 0x44

    vm.write_entity(ppos, x=38, w=4, y=92, h=16, lx=38, ly=92)
    vm.write_u8(vision, 2)  # RIGHT
    vm.write_u8(cooldown, 0)

    vm.call("player_attack", ix=sentinel_addr)
    assert vm.read_u8(atk + 0) == 1
    assert vm.read_u8(active_cnt) == 1
    assert vm.read_u8(atk + 1) == init_speed
    assert vm.read_u8(atk + 2) == init_range
    assert vm.read_u8(atk + 3) == 2
    assert vm.read_u8(atk + 4) == init_damage
    assert vm.read_u8(cooldown) == init_fire_rate

    # Non-zero cooldown must return early without modifying IX or spawning a projectile
    vm.call("reset_attacks_asm")
    vm.write_u8(cooldown, 5)
    vm.call("player_attack", ix=sentinel_addr)
    assert vm.cpu.ix == sentinel_addr
    assert vm.read_u8(atk + 0) == 0
    assert vm.read_u8(active_cnt) == 0
    assert vm.read_u8(cooldown) == 5

    # Upgrade damage (+2), shot speed (+1), and shot range (+3) and verify propagation with poisoned IX
    vm.call("player_add_skills_values_asm", a=4, e=2)
    vm.call("player_add_skills_values_asm", a=6, e=1)
    vm.call("player_add_skills_values_asm", a=7, e=3)

    upg_damage = vm.read_u8(skills + 4)
    upg_speed = vm.read_u8(skills + 6)
    upg_range = vm.read_u8(skills + 7)
    assert upg_damage > init_damage
    assert upg_speed > init_speed
    assert upg_range > init_range

    vm.call("reset_attacks_asm")
    vm.write_u8(cooldown, 0)
    vm.call("player_attack", ix=sentinel_addr)
    assert vm.read_u8(atk + 0) == 1
    assert vm.read_u8(active_cnt) == 1
    assert vm.read_u8(atk + 1) == upg_speed
    assert vm.read_u8(atk + 2) == upg_range
    assert vm.read_u8(atk + 3) == 2
    assert vm.read_u8(atk + 4) == upg_damage




