"""Tests for the Overlord milestone boss: spawning, armor/vulnerable cycles, barrage, and minions."""

from z80_harness import TradAmsVM


def _fire_bullet_at_overlord(vm: TradAmsVM, dmg: int = 10) -> None:
    vm.call("reset_attacks_asm")
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 1, 5, 2, dmg])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=2, y=84, h=6)


def test_overlord_spawns_on_milestone_levels_8_12_16(vm: TradAmsVM) -> None:
    """Verify Overlord spawns on milestone boss levels 8, 12, and 16."""
    for lvl in (8, 12, 16):
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_boss_room_asm")
        assert vm.read_u8(vm.addr("all_defined_enemies")) == 1
        assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 7  # ENEMY_OVERLORD

    for lvl, expected_type in ((1, 3), (2, 4), (3, 5), (7, 3), (9, 5), (15, 5)):
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_boss_room_asm")
        assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == expected_type


def test_overlord_sprites_decompress_cleanly(vm: TradAmsVM) -> None:
    """Verify Overlord ZX7B sprites decompress cleanly without buffer overrun."""
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    shield = vm.read_bytes(0x9D00, 576)
    core = vm.read_bytes(0x9F40, 576)
    assert any(shield) and any(core)
    assert shield != core


def test_overlord_armor_vulnerable_cycle_and_summon(vm: TradAmsVM) -> None:
    """Verify Overlord alternates armored and vulnerable phases and summons minions."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)
    assert start_life == 88  # 48 + 8*5

    # Armored during BARRAGE
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    _fire_bullet_at_overlord(vm, dmg=10)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life

    # Tick through BARRAGE (45) + SUMMON (12) -> opens core + summons minion in slot 1
    for _ in range(57):
        vm.call("overlord_state_machine")

    assert vm.read_u8(vm.addr("overlord_phase")) == 2  # VULNERABLE
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 1
    assert vm.read_u8(vm.addr("all_defined_enemies") + 5) == 1  # summoned Robot in slot 1

    # Vulnerable: bullet now deals damage
    _fire_bullet_at_overlord(vm, dmg=10)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life - 10


def test_overlord_enrages_at_half_hp_and_clears_minions_on_death(vm: TradAmsVM) -> None:
    """Verify Overlord enrages below half HP and clears active minions upon defeat."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")

    # Advance to VULNERABLE so minion is summoned in slot 1
    for _ in range(57):
        vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 5) == 1

    # Drop HP to <= 50% -> next tick sets overlord_enraged = 1
    life_addr = vm.addr("all_enemy_skills") + 2
    vm.write_u8(life_addr, 40)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_enraged")) == 1

    # Kill Overlord -> enemies_update_asm must also clear summoned minions
    vm.write_u8(life_addr, 0)
    vm.call("enemies_update_asm")
    vm.call("count_active_enemies_asm")
    assert vm.cpu.a == 0


def test_overlord_barrage_fires_2_bullets_normal_and_3_enraged(vm: TradAmsVM) -> None:
    """Verify Overlord barrage fires 2 bullets normally and 3 when enraged."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    # Trigger one normal barrage volley
    vm.write_u8(vm.addr("overlord_shot_cd"), 1)
    vm.call("overlord_state_machine")
    hz_addr = vm.addr("enemy_hazards")
    active_normal = sum(1 for i in range(6) if vm.read_u8(hz_addr + i * 10) == 1)
    assert active_normal == 2

    # Trigger one enraged 3-way volley
    vm.call("reset_enemy_hazards_asm")
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.write_u8(vm.addr("overlord_shot_cd"), 1)
    vm.call("overlord_state_machine")
    active_enraged = sum(1 for i in range(6) if vm.read_u8(hz_addr + i * 10) == 1)
    assert active_enraged == 3


def test_overlord_vulnerable_cycles_back_to_barrage(vm: TradAmsVM) -> None:
    """Verify Overlord transitions from vulnerable phase back to armored barrage."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    for _ in range(57):
        vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_phase")) == 2
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 1
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("OVERLORD_SPRITE_CORE")

    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("overlord_phase")) == 0
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    assert vm.read_u8(vm.addr("overlord_cycles")) == 1
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("OVERLORD_SPRITE_SHIELD")


def test_overlord_asymmetric_scaling_lv8_lv12_lv16(vm: TradAmsVM) -> None:
    """Verify Overlord HP and difficulty scale asymmetrically across levels 8, 12, and 16."""
    expected = [
        (8, 88, 4, 59, 14),
        (12, 108, 5, 51, 12),
        (16, 125, 6, 43, 10),
    ]
    for lvl, exp_hp, exp_dmg, exp_vuln, exp_cd in expected:
        vm.call("reset_enemies_room_asm")
        vm.write_u8(vm.addr("actual_level"), lvl)
        vm.call("set_overlord_boss_asm")
        assert vm.read_u8(vm.addr("all_enemy_skills") + 2) == exp_hp
        assert vm.read_u8(vm.addr("all_enemy_skills") + 4) == exp_dmg
        assert vm.read_u8(vm.addr("overlord_vuln_len")) == exp_vuln
        assert vm.read_u8(vm.addr("overlord_barrage_cd")) == exp_cd


def test_overlord_contact_damage_and_reset(vm: TradAmsVM) -> None:
    """Verify Overlord deals contact damage and resets cleanly between rooms."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_phase"), 2)
    vm.write_u8(vm.addr("overlord_vulnerable"), 1)
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("overlord_reset_asm")
    assert vm.read_u8(vm.addr("overlord_phase")) == 0
    assert vm.read_u8(vm.addr("overlord_vulnerable")) == 0
    assert vm.read_u8(vm.addr("overlord_enraged")) == 0

    vm.call("get_enemy_position", bc=0)
    pos = vm.cpu.hl
    bx, by = vm.read_u8(pos), vm.read_u8(pos + 3)
    vm.write_entity(vm.addr("player_position"), x=bx + 2, w=4, y=by + 10, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before
    assert vm.read_u8(pos) == bx and vm.read_u8(pos + 3) == by


def test_overlord_minion_spawns_with_valid_robot_sprite_ptr(vm: TradAmsVM) -> None:
    """Verify Overlord-summoned minions initialize with a valid Robot sprite pointer."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")

    row1 = vm.read_bytes(vm.addr("all_defined_enemies") + 5, 5)
    assert row1[0] == 1
    assert row1[3] == 1  # ENEMY_ROBOT
    assert ((row1[1] << 8) | row1[2]) == vm.addr("Tradams_Robot_0")


def test_overlord_patrol_clears_dirty_bit_with_clean_vram_and_zero_ghosts(vm: TradAmsVM) -> None:
    """Verify Overlord patrol tick leaves enemy_dirty_mask bit 0 clear after clean_moved_enemies_asm with zero ghosts."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.clear_playfield_vram()

    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    # Place player well below boss and boss clear of center floor decor so it uses fast draw
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)
    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    vm.write_entity(pos_addr, x=46, w=12, y=76, h=48, lx=46, ly=76)

    # Initial draw at (46, 76)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")
    assert vm.read_box_nonzero_count(46, 76, 12, 48) > 0

    # Patrol tick: _osb_step must not force bit 0 of enemy_dirty_mask
    vm.write_u8(vm.addr("overlord_dir_x"), 1)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x00)
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    vm.call("overlord_state_machine")
    ex = vm.read_u8(pos_addr)
    ey = vm.read_u8(pos_addr + 3)
    assert ex == 47 and ey == 76
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Even if bit 0 was already set before clean_moved_enemies_asm, _cme_fast_draw clears it
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Overlord sprite must be rendered at new position with zero ghost pixels left behind
    assert vm.read_box_nonzero_count(ex, ey, 12, 48) > 0
    vm.erase_box_vram(ex, ey, 12, 48)
    assert vm.find_leftover_playfield_pixels() == []


def test_overlord_enrage_triggers_explosion_and_border_flash_once(vm: TradAmsVM) -> None:
    """Verify Overlord triggers explosion SFX and unified bright red border flash once at <= 50% HP."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_border_flash_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    ga = vm.attach_gate_array()

    vm.write_u8(vm.addr("sfx_active"), 0)
    life_addr = vm.addr("all_enemy_skills") + 2
    vm.write_u8(life_addr, 44)  # 44 <= 88 / 2
    vm.call("overlord_state_machine")

    assert vm.read_u8(vm.addr("overlord_enraged")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 2  # explosion SFX
    assert vm.read_u8(vm.addr("border_flash_timer")) == 6
    assert vm.read_u8(vm.addr("border_flash_colour")) == 0x0C  # bright red

    # First 50Hz border update applies bright red (0x4C) to border pen 0x10
    vm.call("update_border_flash_asm")
    assert (0x10, 0x4C) in ga.writes  # border pen 0x10 -> bright red 0x4C

    # Subsequent ticks must NOT re-trigger explosion SFX or re-arm flash, and must restore black (0x54)
    ga.clear()
    vm.write_u8(vm.addr("sfx_active"), 0)
    for _ in range(5):
        vm.call("overlord_state_machine")
        vm.call("update_border_flash_asm")
    assert vm.read_u8(vm.addr("sfx_active")) == 0
    assert vm.read_u8(vm.addr("border_flash_timer")) == 0
    assert (0x10, 0x54) in ga.writes  # border restored to black


def test_overlord_minion_spawn_avoids_player_and_falls_back_or_defers(vm: TradAmsVM) -> None:
    """Verify Overlord avoids spawning a minion inside player safety box at (18, 120) or (54, 120)."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")

    # Case 1: Player stands at (18, 120) -> slot 1 must fall back to alternate (54, 120)
    vm.write_entity(vm.addr("player_position"), x=18, w=4, y=120, h=16)
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 5) == 1
    vm.call("get_enemy_position", bc=1)
    assert vm.read_u8(vm.cpu.hl) == 54
    assert vm.read_u8(vm.cpu.hl + 3) == 120

    # Case 2: Slot 1 occupies (54, 120) and player still at (18, 120) -> both coords unsafe, defer slot 2
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 10) == 0

    # Case 3: Move slot 1 minion away and put player at (54, 120) -> slot 2 falls back to (18, 120)
    vm.call("get_enemy_position", bc=1)
    vm.write_entity(vm.cpu.hl, x=12, w=4, y=54, h=16)
    vm.write_entity(vm.addr("player_position"), x=54, w=4, y=120, h=16)
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.call("overlord_state_machine")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 10) == 1
    vm.call("get_enemy_position", bc=2)
    assert vm.read_u8(vm.cpu.hl) == 18
    assert vm.read_u8(vm.cpu.hl + 3) == 120


def test_overlord_summon_in_enemies_update_runs_slot2_and_compacts_list(vm: TradAmsVM) -> None:
    """Verify Overlord summoning slot 1 mid-loop does not skip active slot 2 AI and compacts active_enemy_list on exit."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=160, h=16)

    # Activate an existing Robot minion in slot 2 while slot 1 is free
    base = vm.addr("all_defined_enemies")
    robot_spr = vm.addr("Tradams_Robot_0")
    vm.write_bytes(base + 10, [1, (robot_spr >> 8) & 0xFF, robot_spr & 0xFF, 1, 0])
    vm.call("get_enemy_position", bc=2)
    vm.write_entity(vm.cpu.hl, x=54, w=4, y=120, h=16, lx=54, ly=120)
    vm.call("get_enemy_skills", bc=2)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_hit_flash") + 2, 5)
    vm.write_u8(vm.addr("enemy_ai_timer") + 2, 10)
    vm.write_u8(vm.addr("enemy_stun_timer") + 2, 0)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 2
    assert list(vm.read_bytes(vm.addr("active_enemy_list"), 2)) == [0, 2]

    # Trigger Overlord summon on slot 0; with enemy_ai_tick=1 -> 2 and mask=1, both slots 0 and 2 execute AI
    vm.write_u8(vm.addr("overlord_phase"), 1)
    vm.write_u8(vm.addr("overlord_timer"), 1)
    vm.write_u8(vm.addr("enemy_ai_tick"), 1)

    vm.call("enemies_update_asm")

    assert vm.read_u8(base + 5) == 1  # Slot 1 minion summoned
    assert vm.read_u8(vm.addr("enemy_hit_flash") + 2) == 4  # Slot 2 flash ticked
    assert vm.read_u8(vm.addr("enemy_ai_timer") + 2) == 9  # Slot 2 AI executed on same frame
    assert vm.read_u8(vm.addr("active_enemy_count")) == 3
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert list(vm.read_bytes(vm.addr("active_enemy_list"), 3)) == [0, 1, 2]


def test_overlord_minion_spawn_clears_stale_per_slot_timers(vm: TradAmsVM) -> None:
    """Verify spawning an Overlord minion into a reused slot resets all five per-slot timers to 0."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 8)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=160, h=16)

    timer_syms = (
        "enemy_hit_flash",
        "enemy_ai_timer",
        "enemy_stun_timer",
        "enemy_attack_timer",
        "enemy_spawn_grace",
    )

    for slot in (1, 2):
        for idx, sym in enumerate(timer_syms, start=5):
            vm.write_u8(vm.addr(sym) + slot, idx)

        vm.write_u8(vm.addr("overlord_phase"), 1)
        vm.write_u8(vm.addr("overlord_timer"), 1)
        vm.call("overlord_state_machine")

        assert vm.read_u8(vm.addr("all_defined_enemies") + slot * 5) == 1
        for sym in timer_syms:
            assert vm.read_u8(vm.addr(sym) + slot) == 0, f"{sym}[{slot}] was not cleared"


def test_overlord_death_in_enemies_update_skips_deactivated_minions(vm: TradAmsVM) -> None:
    """Verify defeating Overlord inside enemies_update_asm deactivates slots 1..2, skips them, and compacts list to 0."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=160, h=16)

    # Summon both support minions into slots 1 and 2
    for _ in range(2):
        vm.write_u8(vm.addr("overlord_phase"), 1)
        vm.write_u8(vm.addr("overlord_timer"), 1)
        vm.call("overlord_state_machine")
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 3

    # Sentinel timers on slots 1 and 2: must remain untouched if deactivated slots are skipped
    for slot in (1, 2):
        vm.write_u8(vm.addr("enemy_hit_flash") + slot, 6)
        vm.write_u8(vm.addr("enemy_spawn_grace") + slot, 6)

    # Kill Overlord (slot 0 HP = 0)
    vm.write_u8(vm.addr("all_enemy_skills") + 2, 0)
    vm.call("enemies_update_asm")

    base = vm.addr("all_defined_enemies")
    for slot in (0, 1, 2):
        assert vm.read_u8(base + slot * 5) == 0
    for slot in (1, 2):
        assert vm.read_u8(vm.addr("enemy_hit_flash") + slot) == 6
        assert vm.read_u8(vm.addr("enemy_spawn_grace") + slot) == 6
    assert vm.read_u8(vm.addr("active_enemy_count")) == 0
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0


def test_overlord_enraged_barrage_spawns_outside_aabb_with_zero_stationary_redraws(vm: TradAmsVM) -> None:
    """Verify Level 16 enraged Overlord 3-way barrage spawns on muzzle edges and does not dirty
    the stationary Overlord slot on subsequent bullet movement/erase frames."""
    vm.call("initialize_player_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.clear_playfield_vram()

    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=8, w=4, y=156, h=16, lx=8, ly=156)

    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    ex, ew, ey, eh = 40, 12, 76, 48
    vm.write_entity(pos_addr, x=ex, w=ew, y=ey, h=eh, lx=ex, ly=ey)
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.write_u8(vm.addr("overlord_shot_cd"), 1)

    # Fire enraged 3-way barrage (DOWN, RIGHT, LEFT); Overlord steps horizontally by 1 first
    vm.call("overlord_state_machine")
    ex_after = vm.read_u8(pos_addr)
    ey_after = vm.read_u8(pos_addr + 3)
    # Sync lx/ly so Overlord is stationary for subsequent frames
    vm.write_entity(pos_addr, x=ex_after, w=ew, y=ey_after, h=eh, lx=ex_after, ly=ey_after)

    hz = vm.addr("enemy_hazards")
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 3
    spawned = [(vm.read_u8(hz + i * 10 + 4), vm.read_u8(hz + i * 10 + 7)) for i in range(3)]
    assert spawned == [
        (ex_after + ((ew - 1) >> 1), ey_after + eh),          # DOWN
        (ex_after + ew, ey_after + ((eh - 4) >> 1)),          # RIGHT
        (ex_after - 1, ey_after + ((eh - 4) >> 1)),           # LEFT
    ]

    # Advance and render bullets over 6 stationary frames: Overlord (bit 0) must never be dirtied
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    for frame in range(6):
        vm.call("update_enemy_hazards_asm")
        vm.call("draw_enemy_hazards_asm")
        assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0, (
            f"stationary Overlord dirtied by own barrage on frame {frame}"
        )




