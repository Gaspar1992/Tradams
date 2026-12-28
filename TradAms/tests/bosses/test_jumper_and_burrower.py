"""Tests for the Jumper and Burrower bosses: state cycles, armor, VRAM fast-paths, and scaling."""

from z80_harness import TradAmsVM


def _spawn_boss(vm: TradAmsVM) -> int:
    vm.call("set_boss_room_asm")
    vm.call("get_enemy_position", bc=0)
    return vm.cpu.hl


def _fire_bullet_at_boss(vm: TradAmsVM) -> None:
    atk = vm.addr("all_attacks")
    vm.write_bytes(atk, [1, 1, 5, 2, 4])
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=2, y=84, h=6)


def test_boss_is_jumper_three_times_player_size(vm: TradAmsVM) -> None:
    """Verify Jumper boss dimensions are 3x the player sprite size."""
    pos = _spawn_boss(vm)
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 3  # ENEMY_JUMPER
    assert vm.read_u8(pos + 1) == 4 * 3    # width = 3x player (4 bytes)
    assert vm.read_u8(pos + 4) == 16 * 3   # height = 3x player (16 lines)


def test_jumper_tires_after_three_jumps(vm: TradAmsVM) -> None:
    """Verify Jumper enters the tired state after completing three leaps."""
    pos = _spawn_boss(vm)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=120, h=16)
    jumps = 0
    last_phase = 0
    for _ in range(400):
        vm.call("jumper_state_machine")
        phase = vm.read_u8(vm.addr("jumper_phase"))
        if phase == 1 and last_phase != 1:
            jumps += 1
        last_phase = phase
        if vm.read_u8(vm.addr("jumper_tired")) == 1:
            break
    assert vm.read_u8(vm.addr("jumper_tired")) == 1
    assert jumps == 3
    assert vm.read_u8(vm.addr("jumper_count")) == 0
    assert vm.read_u8(pos) > 34  # it jumped towards the player on the right


def test_jumper_only_takes_damage_while_tired(vm: TradAmsVM) -> None:
    """Verify Jumper ignores bullet damage until it enters the tired state."""
    _spawn_boss(vm)
    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)

    vm.write_u8(vm.addr("jumper_tired"), 0)
    _fire_bullet_at_boss(vm)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life          # armored
    assert vm.read_u8(vm.addr("all_attacks") + 2) == 0  # bullet absorbed

    vm.write_u8(vm.addr("jumper_tired"), 1)
    _fire_bullet_at_boss(vm)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life - 4


def test_jumper_is_not_solid_and_deals_contact_damage(vm: TradAmsVM) -> None:
    """Verify Jumper allows overlap while dealing contact damage to the player."""
    pos = _spawn_boss(vm)
    vm.call("initialize_player_asm")
    boss_x = vm.read_u8(pos)
    boss_y = vm.read_u8(pos + 3)
    vm.write_entity(vm.addr("player_position"), x=boss_x + 4, w=4, y=boss_y + 16, h=16)

    vm.call("check_solid_enemy_collision_asm", iy=vm.addr("player_position"))
    assert vm.cpu.a == 0

    life_before = vm.read_u8(vm.addr("player_life"))
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) < life_before
    assert vm.read_u8(pos) == boss_x
    assert vm.read_u8(pos + 3) == boss_y


def test_jumper_recovers_from_tired_without_corrupting_last_y(vm: TradAmsVM) -> None:
    """Verify Jumper recovery from tired state preserves last_y for clean VRAM erasure."""
    pos = _spawn_boss(vm)
    vm.write_entity(pos, x=34, w=12, y=40, h=48, lx=34, ly=40)
    vm.write_u8(vm.addr("jumper_phase"), 3)
    vm.write_u8(vm.addr("jumper_tired"), 1)
    vm.write_u8(vm.addr("jumper_timer"), 1)
    vm.call("jumper_state_machine")

    assert vm.read_u8(vm.addr("jumper_tired")) == 0
    assert vm.read_u8(pos + 5) == 40
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("JUMPER_SPRITE_NORMAL")


def test_jumper_mine_respects_armor_and_hits_full_body(vm: TradAmsVM) -> None:
    """Verify mines respect Jumper armor state and collide across its full hitbox."""
    _spawn_boss(vm)
    mine_addr = 0x9000
    vm.write_entity(mine_addr, x=44, w=2, y=100, h=4)  # bottom-right corner of 12x48 boss at (34, 60)
    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)

    vm.write_u8(vm.addr("jumper_tired"), 0)
    vm.call("mine_explode_damage_asm", iy=mine_addr)
    assert vm.read_u8(life_addr) == start_life

    vm.write_u8(vm.addr("jumper_tired"), 1)
    vm.call("mine_explode_damage_asm", iy=mine_addr)
    assert vm.read_u8(life_addr) < start_life


def test_jumper_death_clears_boss_room_and_spawns_stairs(vm: TradAmsVM) -> None:
    """Verify defeating Jumper clears the boss room and spawns exit stairs."""
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    _spawn_boss(vm)
    vm.write_u8(vm.addr("all_enemy_skills") + 2, 0)
    vm.call("enemies_update_asm")
    vm.call("check_room_clear_asm")

    assert vm.read_u8(vm.addr("room_combat_locked")) == 0
    assert vm.read_u8(vm.addr("set_stairs")) == 1


def test_boss_room_has_no_obstacles(vm: TradAmsVM) -> None:
    """Verify boss rooms remain free of tactical room obstacles."""
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    for room_idx in range(8):
        vm.write_u8(vm.addr("actual_room"), room_idx)
        vm.call("setup_room_obstacles")
        assert vm.read_u8(vm.addr("room_obstacles_count")) == 0


def test_jumper_draw_and_update_tstate_budget(vm: TradAmsVM) -> None:
    """Verify Jumper update and draw routines stay within the frame T-state budget."""
    _spawn_boss(vm)
    vm.call("init_mask_lut_asm")
    t_draw = vm.call("draw_sprite_masked_at_asm", hl=vm.addr("JUMPER_SPRITE_NORMAL"), bc=(60 << 8) | 34, de=(48 << 8) | 12)
    t_ai = vm.call("jumper_state_machine")
    assert t_draw < 42_000
    assert t_ai < 2_000


def test_jumper_unmasked_fast_path_in_open_space(vm: TradAmsVM) -> None:
    """Verify Jumper uses the unmasked fast draw path when not overlapping other sprites."""
    pos = _spawn_boss(vm)
    vm.write_u8(vm.addr("sr_mode"), 0)
    vm.write_entity(pos, x=20, w=12, y=60, h=48, lx=20, ly=60)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=140, h=16)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    t_fast = vm.call("draw_all_enemies_asm")
    assert t_fast < 18_000


def test_burrower_dives_hides_and_ignores_bullets_underground(vm: TradAmsVM) -> None:
    """Verify Burrower submerges cleanly and ignores bullets while underground."""
    vm.call("set_burrower_boss_asm")
    # Tick through INTRO (20) + DIVE (12)
    for _ in range(32):
        vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_hidden")) == 1
    assert vm.read_u8(vm.addr("burrower_phase")) == 2  # UNDERGROUND

    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)
    _fire_bullet_at_boss(vm)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life
    assert vm.read_u8(vm.addr("all_attacks") + 2) == 5  # bullet passes over


def test_burrower_emerge_miss_stuns_and_allows_damage(vm: TradAmsVM) -> None:
    """Verify missing the player on emerge stuns Burrower and exposes it to damage."""
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16)  # far away
    vm.write_u8(vm.addr("burrower_phase"), 3)  # TELEGRAPH
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 4  # EMERGE
    assert vm.read_u8(vm.addr("burrower_stunned")) == 0

    # Armored before stun
    life_addr = vm.addr("all_enemy_skills") + 2
    start_life = vm.read_u8(life_addr)
    _fire_bullet_at_boss(vm)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life

    # Tick through EMERGE (10) -> STUN
    for _ in range(10):
        vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_stunned")) == 1

    _fire_bullet_at_boss(vm)
    vm.call("enemies_bullet_collision_asm")
    assert vm.read_u8(life_addr) == start_life - 4


def test_burrower_emerge_hit_damages_player_without_stun(vm: TradAmsVM) -> None:
    """Verify hitting the player on emerge holds BURROWER_SPRITE_NORMAL, plays SFX, and dives without stun."""
    vm.call("initialize_player_asm")
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=76, h=16)  # overlaps boss at (34, 60)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    vm.write_u8(vm.addr("sfx_active"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))

    vm.write_u8(vm.addr("burrower_phase"), 3)  # TELEGRAPH
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")

    assert vm.read_u8(vm.addr("player_life")) < life_before
    assert vm.read_u8(vm.addr("burrower_phase")) == 4  # EMERGE holds visible sprite
    assert vm.read_u8(vm.addr("burrower_stunned")) == 0
    assert vm.read_u8(vm.addr("burrower_emerge_hit")) == 1
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("BURROWER_SPRITE_NORMAL")
    assert vm.read_u8(vm.addr("sfx_active")) == 3  # hurt SFX overrides explosion SFX on damage

    # Clear SFX and tick through EMERGE (10 ticks) -> DIVE directly, no stun
    vm.write_u8(vm.addr("sfx_active"), 0)
    for _ in range(10):
        vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 1  # DIVE
    assert vm.read_u8(vm.addr("burrower_stunned")) == 0
    assert vm.read_u8(vm.addr("burrower_emerge_hit")) == 0
    spr_hi = vm.read_u8(vm.addr("all_defined_enemies") + 1)
    spr_lo = vm.read_u8(vm.addr("all_defined_enemies") + 2)
    assert ((spr_hi << 8) | spr_lo) == vm.addr("BURROWER_SPRITE_DIG")
    assert vm.read_u8(vm.addr("sfx_active")) == 4  # Dash whoosh on dive


def test_burrower_telegraph_is_visible_but_harmless_until_emerge(vm: TradAmsVM) -> None:
    """Verify Burrower emerge telegraph is visible in VRAM but deals zero damage until surfacing."""
    vm.call("initialize_player_asm")
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=76, h=16)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))

    # Transition UNDERGROUND -> TELEGRAPH: verify 30-tick warning window
    vm.write_u8(vm.addr("burrower_phase"), 2)
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 3
    assert vm.read_u8(vm.addr("burrower_hidden")) == 0
    assert vm.read_u8(vm.addr("burrower_timer")) == 30

    # Contact during TELEGRAPH must be harmless
    vm.call("player_enemies_collision_asm")
    assert vm.read_u8(vm.addr("player_life")) == life_before


def test_zx7b_boss_sprites_decompress_cleanly(vm: TradAmsVM) -> None:
    """Verify Jumper and Burrower ZX7B sprites decompress cleanly."""
    vm.call("set_jumper_boss_asm")
    j_norm = vm.read_bytes(0x9D00, 576)
    j_tired = vm.read_bytes(0x9F40, 576)
    assert any(j_norm) and any(j_tired)
    assert j_norm != j_tired

    vm.call("set_burrower_boss_asm")
    b_norm = vm.read_bytes(0x9D00, 576)
    b_dig = vm.read_bytes(0x9F40, 576)
    b_stun = vm.read_bytes(0xA180, 576)
    assert any(b_norm) and any(b_dig) and any(b_stun)
    assert b_norm != b_dig and b_norm != b_stun and b_dig != b_stun
    assert b_norm != j_norm


def test_boss_room_clear_drop_does_not_overlap_stairs(vm: TradAmsVM) -> None:
    """Verify boss room reward drops do not spawn on top of exit stairs."""
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 9, 0])  # BOSSES_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    assert vm.read_u8(vm.addr("set_stairs")) == 1
    assert vm.read_u8(vm.addr("all_objects")) != 0
    obj_x = vm.read_u8(vm.addr("all_position_objects"))
    stairs_x = vm.read_u8(vm.addr("exit_position"))
    assert obj_x != stairs_x


def test_boss_catalog_asymmetric_level_scaling(vm: TradAmsVM) -> None:
    """Verify boss catalog HP and behavior scale asymmetrically by level."""
    # Jumper: Lv 1 vs Lv 10
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("set_jumper_boss_asm")
    j_hp_1 = vm.read_u8(vm.addr("all_enemy_skills") + 2)
    j_dmg_1 = vm.read_u8(vm.addr("all_enemy_skills") + 4)
    j_jumps_1 = vm.read_u8(vm.addr("jumper_max_jumps"))
    j_sx_1 = vm.read_u8(vm.addr("jumper_step_x"))

    vm.write_u8(vm.addr("actual_level"), 10)
    vm.call("set_jumper_boss_asm")
    j_hp_10 = vm.read_u8(vm.addr("all_enemy_skills") + 2)
    j_dmg_10 = vm.read_u8(vm.addr("all_enemy_skills") + 4)
    j_jumps_10 = vm.read_u8(vm.addr("jumper_max_jumps"))
    j_sx_10 = vm.read_u8(vm.addr("jumper_step_x"))
    assert j_hp_10 > j_hp_1
    assert j_dmg_10 > j_dmg_1
    assert j_jumps_10 > j_jumps_1
    assert j_sx_10 > j_sx_1

    # Burrower: Lv 1 vs Lv 10
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("set_burrower_boss_asm")
    b_hp_1 = vm.read_u8(vm.addr("all_enemy_skills") + 2)
    b_tel_1 = vm.read_u8(vm.addr("burrower_telegraph_len"))
    b_stun_1 = vm.read_u8(vm.addr("burrower_stun_len"))

    vm.write_u8(vm.addr("actual_level"), 10)
    vm.call("set_burrower_boss_asm")
    b_hp_10 = vm.read_u8(vm.addr("all_enemy_skills") + 2)
    b_tel_10 = vm.read_u8(vm.addr("burrower_telegraph_len"))
    b_stun_10 = vm.read_u8(vm.addr("burrower_stun_len"))
    assert b_hp_10 > b_hp_1
    assert b_tel_10 < b_tel_1
    assert b_stun_10 < b_stun_1

    # Snake: Lv 3 vs Lv 12
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("set_snake_boss_asm")
    vm.call("get_enemy_skills", bc=5)
    s_hp_3 = vm.read_u8(vm.cpu.hl + 2)
    s_tb_3 = vm.read_u8(vm.addr("snake_turn_base"))

    vm.write_u8(vm.addr("actual_level"), 12)
    vm.call("set_snake_boss_asm")
    vm.call("get_enemy_skills", bc=5)
    s_hp_12 = vm.read_u8(vm.cpu.hl + 2)
    s_tb_12 = vm.read_u8(vm.addr("snake_turn_base"))
    assert s_hp_12 > s_hp_3
    assert s_tb_12 < s_tb_3


def test_jumper_and_burrower_reset_restore_initial_state(vm: TradAmsVM) -> None:
    """Verify resetting Jumper and Burrower restores their initial state cleanly."""
    vm.write_u8(vm.addr("jumper_phase"), 3)
    vm.write_u8(vm.addr("jumper_count"), 2)
    vm.write_u8(vm.addr("jumper_tired"), 1)
    vm.call("jumper_reset_asm")
    assert vm.read_u8(vm.addr("jumper_phase")) == 0
    assert vm.read_u8(vm.addr("jumper_count")) == 0
    assert vm.read_u8(vm.addr("jumper_tired")) == 0

    vm.write_u8(vm.addr("burrower_phase"), 5)
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(vm.addr("burrower_stunned"), 1)
    vm.write_u8(vm.addr("burrower_emerge_hit"), 1)
    vm.call("burrower_reset_asm")
    assert vm.read_u8(vm.addr("burrower_phase")) == 0
    assert vm.read_u8(vm.addr("burrower_hidden")) == 0
    assert vm.read_u8(vm.addr("burrower_stunned")) == 0
    assert vm.read_u8(vm.addr("burrower_emerge_hit")) == 0


def test_burrower_surfacing_does_not_erase_player_before_vsync(vm: TradAmsVM) -> None:
    """Verify Burrower surfacing re-dirties an overlapping player so player pixels are preserved."""
    vm.call("initialize_player_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=100, h=16, lx=36, ly=100)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.call("draw_player_asm")
    p_before = [vm.read_bytes(vm.cpc_vram_addr(36, y), 4) for y in range(100, 116)]

    vm.write_u8(vm.addr("burrower_phase"), 2)  # UNDER
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")

    assert vm.read_u8(vm.addr("burrower_phase")) == 3  # TELEGRAPH
    assert vm.read_u8(vm.addr("burrower_hidden")) == 0
    p_after = [vm.read_bytes(vm.cpc_vram_addr(36, y), 4) for y in range(100, 116)]
    assert p_after == p_before


def test_jumper_crouch_telegraph_and_landing_audio_cue(vm: TradAmsVM) -> None:
    """Verify Jumper triggers shot SFX + sprite blink before leaping and explosion SFX on landing."""
    _spawn_boss(vm)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=120, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("enemy_hit_flash"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)

    telegraph_seen = False
    for _ in range(12):
        vm.call("jumper_state_machine")
        phase = vm.read_u8(vm.addr("jumper_phase"))
        if phase == 0 and vm.read_u8(vm.addr("sfx_active")) == 1:
            assert vm.read_u8(vm.addr("enemy_hit_flash")) == 6
            assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) != 0
            telegraph_seen = True
        if phase == 1:  # JUMPER_PHASE_JUMP
            break
    assert telegraph_seen, "Jumper must trigger audio/blink telegraph before JUMPER_PHASE_JUMP"
    assert vm.read_u8(vm.addr("jumper_phase")) == 1

    # Clear SFX and advance through JUMP until LAND -> must trigger landing thud (explosion SFX)
    vm.write_u8(vm.addr("sfx_active"), 0)
    for _ in range(20):
        vm.call("jumper_state_machine")
        if vm.read_u8(vm.addr("jumper_phase")) == 2:  # JUMPER_PHASE_LAND
            break
    assert vm.read_u8(vm.addr("jumper_phase")) == 2
    assert vm.read_u8(vm.addr("sfx_active")) == 2


def test_burrower_phase_transitions_play_expected_sfx(vm: TradAmsVM) -> None:
    """Verify Burrower triggers dash, explosion, and enemy-hit SFX across phase transitions."""
    vm.call("initialize_player_asm")
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16)  # far away for miss

    # INTRO -> DIVE plays Dash whoosh (ID 4)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("burrower_phase"), 0)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 4

    # UNDER -> TELEGRAPH plays Dash whoosh (ID 4)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("burrower_phase"), 2)
    vm.write_u8(vm.addr("burrower_hidden"), 1)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 3
    assert vm.read_u8(vm.addr("sfx_active")) == 4

    # TELEGRAPH -> EMERGE (miss): move player away from telegraphed spot, clears stale emerge_hit and plays Explosion (ID 2)
    vm.write_entity(vm.addr("player_position"), x=10, w=4, y=50, h=16)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("burrower_emerge_hit"), 1)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 4
    assert vm.read_u8(vm.addr("burrower_emerge_hit")) == 0
    assert vm.read_u8(vm.addr("sfx_active")) == 2

    # EMERGE -> STUN plays Enemy hit (ID 5)
    vm.write_u8(vm.addr("sfx_active"), 0)
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")
    assert vm.read_u8(vm.addr("burrower_phase")) == 5
    assert vm.read_u8(vm.addr("burrower_stunned")) == 1
    assert vm.read_u8(vm.addr("sfx_active")) == 5



