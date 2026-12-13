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
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    worst = vm.call("redraw_room_floor_art_asm")
    print(f"floor heal ALL pieces: {worst} T-states")
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    vm.write_u8(vm.addr("floor_heal_needed"), 1)
    one = vm.call("redraw_room_floor_art_asm")
    print(f"floor heal one corner: {one} T-states")
    assert one < 2_500, f"single piece repaint costs {one} T-states"
    assert one * 3 < worst


def test_perf_wall_hardware_budget(vm):
    vm.write_u8(vm.addr("wall_anim_tick"), 0)
    idle = vm.call("update_wall_hardware_asm")
    assert idle < 100
    vm.write_u8(vm.addr("wall_anim_tick"), 31)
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
    assert vm.read_u8(flag) == 0x40


def test_puzzle_wave_positions_every_enemy(vm):
    """Regression: the RNG call used to clobber the slot index, leaving enemies with zero-size boxes."""
    vm.write_u8(vm.addr("actual_level"), 3)
    vm.call("spawn_puzzle_wave_asm", bc=0x6426)
    pos = vm.addr("all_enemy_position")
    active = vm.addr("all_defined_enemies")
    for i in range(3):
        assert vm.read_u8(active + i * 5) == 1
        ent = vm.read_bytes(pos + i * 6, 6)
        assert ent[1] > 0 and ent[4] > 0, f"enemy {i} has empty box {ent.hex(' ')}"
        assert ent[0] == ent[2] and ent[3] == ent[5]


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
    vm.call("initialize_player_asm")
    flag = vm.addr("frame_redraw_dirty")
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("spawn_puzzle_wave_asm", bc=0x6426)
    ppos = vm.addr("player_position")
    vm.write_entity(ppos, x=12, w=4, y=50, h=16)
    vm.write_u8(flag, 1)
    far = vm.call("redraw_player_if_enemy_overlap_asm")
    assert vm.read_u8(flag) == 0
    epos = vm.addr("all_enemy_position")
    vm.write_bytes(epos, vm.read_bytes(ppos, 6))
    vm.write_u8(flag, 1)
    near = vm.call("redraw_player_if_enemy_overlap_asm")
    assert near > far + 1000, "player must be repainted when an enemy overlaps it"


def test_music_set_theme_loads_track_once(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_theme")) == 2
    assert vm.read_u8(vm.addr("music_on")) == 3  # start requested
    assert vm.read_u8(vm.addr("music_step_len")) == 5  # boss tempo

    # Same theme again must not restart the track
    vm.write_u8(vm.addr("music_on"), 1)
    vm.call("music_set_theme_asm", a=2)
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_music_update_plays_first_step_and_decays(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=2)
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    vm.call("music_update_asm")
    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2  # one step = bass + lead bytes
    assert vm.read_u8(vm.addr("music_on")) == 1
    assert vm.read_u8(vm.addr("music_vol_b")) == 12  # 13 on trigger, -1 decay
    assert vm.read_u8(vm.addr("music_vol_c")) == 10  # 11 on trigger, -1 decay


def test_music_stop_requests_silence(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("music_stop_asm")
    assert vm.read_u8(vm.addr("music_theme")) == 0xFF
    vm.call("music_update_asm")
    assert vm.read_u8(vm.addr("music_on")) == 0
    assert vm.read_u8(vm.addr("music_vol_b")) == 0
    assert vm.read_u8(vm.addr("music_vol_c")) == 0


def _spawn_boss(vm: TradAmsVM) -> int:
    vm.call("set_boss_room_asm")
    return vm.addr("all_enemy_position")


def test_boss_is_jumper_three_times_player_size(vm: TradAmsVM) -> None:
    pos = _spawn_boss(vm)
    assert vm.read_u8(vm.addr("all_defined_enemies")) == 1
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 3  # ENEMY_JUMPER
    assert vm.read_u8(pos + 1) == 4 * 3    # width = 3x player (4 bytes)
    assert vm.read_u8(pos + 4) == 16 * 3   # height = 3x player (16 lines)


def test_jumper_tires_after_three_jumps(vm: TradAmsVM) -> None:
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


def _fire_bullet_at_boss(vm: TradAmsVM) -> None:
    bullet = vm.addr("all_attacks")
    vm.write_bytes(bullet, [1, 0, 5, 0, 4])  # active, speed, life, dir, damage
    boss_x = vm.read_u8(vm.addr("all_enemy_position"))
    boss_y = vm.read_u8(vm.addr("all_enemy_position") + 3)
    vm.write_entity(vm.addr("all_attack_position"), x=boss_x + 2, w=1, y=boss_y + 10, h=2)


def test_jumper_only_takes_damage_while_tired(vm: TradAmsVM) -> None:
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


def test_music_room_theme_selects_normal_special_and_boss(vm: TradAmsVM) -> None:
    room_id_addr = vm.addr("actual_room") + 2
    for room_id, expected_theme in [(10, 0), (1, 0), (4, 0), (6, 1), (2, 1), (9, 2)]:
        vm.write_u8(room_id_addr, room_id)
        vm.call("music_room_theme_asm")
        assert vm.read_u8(vm.addr("music_theme")) == expected_theme


def test_music_update_loops_at_track_end(vm: TradAmsVM) -> None:
    vm.call("music_set_theme_asm", a=2)  # boss: 32 steps (64 bytes) followed by 0xFF
    start = vm.read_u8(vm.addr("music_start")) | (vm.read_u8(vm.addr("music_start") + 1) << 8)
    end_marker = start + 64
    assert vm.read_u8(end_marker) == 0xFF

    # Point music_ptr at the 0xFF end marker and trigger one step
    vm.write_u8(vm.addr("music_ptr"), end_marker & 0xFF)
    vm.write_u8(vm.addr("music_ptr") + 1, (end_marker >> 8) & 0xFF)
    vm.write_u8(vm.addr("music_on") + 1, 1)  # music_div = 1
    vm.write_u8(vm.addr("music_on") + 2, 1)  # music_step_cnt = 1
    vm.call("music_update_asm")

    ptr = vm.read_u8(vm.addr("music_ptr")) | (vm.read_u8(vm.addr("music_ptr") + 1) << 8)
    assert ptr == start + 2
    assert vm.read_u8(vm.addr("music_on")) == 1


def test_jumper_is_not_solid_and_deals_contact_damage(vm: TradAmsVM) -> None:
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
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    _spawn_boss(vm)
    vm.write_u8(vm.addr("all_enemy_skills") + 2, 0)
    vm.call("enemies_update_asm")
    vm.call("check_room_clear_asm")

    assert vm.read_u8(vm.addr("room_combat_locked")) == 0
    assert vm.read_u8(vm.addr("set_stairs")) == 1


def test_boss_room_has_no_obstacles(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_room") + 2, 9)  # BOSSES_ROOM
    for room_idx in range(8):
        vm.write_u8(vm.addr("actual_room"), room_idx)
        vm.call("setup_room_obstacles")
        assert vm.read_u8(vm.addr("room_obstacles_count")) == 0


def test_player_invulnerability_is_three_seconds(vm: TradAmsVM) -> None:
    vm.call("set_damage_cooldown")
    assert vm.read_u8(vm.addr("player_damage_cooldown")) == 150


def test_enemy_spawn_avoids_duplicate_positions(vm: TradAmsVM) -> None:
    vm.call("reset_enemies_room_asm")
    # Corner (x=8, y=44) where puzzle wave offsets (-8, 0) and (0, -16) clamp to the same coords
    vm.call("spawn_puzzle_wave_asm", bc=(44 << 8) | 8)

    boxes = []
    pos_base = vm.addr("all_enemy_position")
    for i in range(3):
        x = vm.read_u8(pos_base + i * 6)
        w = vm.read_u8(pos_base + i * 6 + 1)
        y = vm.read_u8(pos_base + i * 6 + 3)
        h = vm.read_u8(pos_base + i * 6 + 4)
        boxes.append((x, x + w, y, y + h))

    for i in range(3):
        for j in range(i + 1, 3):
            ax0, ax1, ay0, ay1 = boxes[i]
            bx0, bx1, by0, by1 = boxes[j]
            overlap = (ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1)
            assert not overlap, f"enemies {i} and {j} overlap: {boxes}"


def test_dirty_groups_skip_special_and_objects_when_clean(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.call("draw_special_room_asm")
    vm.call("draw_objects_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0

    t_sr = vm.call("draw_special_room_asm")
    t_obj = vm.call("draw_objects_asm")
    assert t_sr < 100
    assert t_obj < 100

    # Cleaning player at top of store room (Y=42, h=12 -> 42..53? Use Y=40, h=12 -> 40..51)
    player_pos = vm.addr("player_position")
    vm.write_entity(player_pos, x=10, w=4, y=40, h=12, lx=10, ly=40)
    vm.call("clean_last_position_entity", hl=player_pos)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0


def test_sfx_preserves_music_channels_in_ay_mixer(vm: TradAmsVM) -> None:
    ay_state = {"data": 0, "reg": 0, "reg7": []}

    def on_out(port: int, val: int) -> None:
        hi = (port >> 8) & 0xFF
        if hi == 0xF4:
            ay_state["data"] = val & 0xFF
        elif hi == 0xF6:
            if val == 0xC0:
                ay_state["reg"] = ay_state["data"]
            elif val == 0x80 and ay_state["reg"] == 7:
                ay_state["reg7"].append(ay_state["data"])

    vm.cpu.set_output_callback(on_out)

    vm.call("sfx_play_shot_asm")
    for _ in range(20):
        vm.call("sfx_update_asm")

    vm.call("sfx_play_explosion_asm")
    for _ in range(30):
        vm.call("sfx_update_asm")

    assert len(ay_state["reg7"]) > 0
    assert all((v & 0x06) == 0 for v in ay_state["reg7"]), ay_state["reg7"]


def test_dirty_groups_re_marks_when_clean_overlaps_store_item_or_banner(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")

    scratch = 0x9000
    # Overlaps store counter bar at (30, 74)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=30, w=4, y=68, h=12)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0

    # Overlaps store item 1 at (22, 92)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=22, w=4, y=92, h=16)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0

    # Overlaps price tag under item 1 at (22, 110)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_entity(scratch, x=22, w=4, y=110, h=8)
    vm.call("clean_last_position_entity", hl=scratch)
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0


def test_store_purchase_checks_bits_and_marks_objects_dirty(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.call("reset_objects_asm")
    vm.call("setup_store_room_asm")
    vm.write_entity(vm.addr("player_position"), x=22, w=4, y=92, h=16)

    # Insufficient bits (1 < 2)
    vm.write_u8(vm.addr("player_bag"), 1)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("all_objects")) != 0
    assert vm.read_u8(vm.addr("player_bag")) == 1

    # Enough bits (5 >= 2)
    vm.write_u8(vm.addr("player_bag"), 5)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("objects_collision_asm")
    assert vm.read_u8(vm.addr("player_bag")) == 3
    assert vm.read_u8(vm.addr("all_objects")) == 0
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x02) != 0


def test_set_enemies_room_never_spawns_overlapping_enemies() -> None:
    for seed_adv in range(4):
        vm = TradAmsVM()
        vm.write_u8(vm.addr("actual_level"), 3)
        vm.call("clear_room_obstacles_asm")
        for _ in range(seed_adv):
            vm.call("cpct_getRandom_lcg_u8_asm")
        vm.call("reset_enemies_room_asm")
        vm.call("set_enemies_room_asm")
        pos_base = vm.addr("all_enemy_position")
        boxes = []
        for i in range(8):
            if vm.read_u8(vm.addr("all_defined_enemies") + i * 5) == 0:
                continue
            x = vm.read_u8(pos_base + i * 6)
            w = vm.read_u8(pos_base + i * 6 + 1)
            y = vm.read_u8(pos_base + i * 6 + 3)
            h = vm.read_u8(pos_base + i * 6 + 4)
            assert 4 <= x and x + w <= 76
            assert 40 <= y and y + h <= 183
            boxes.append((x, x + w, y, y + h))
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                ax0, ax1, ay0, ay1 = boxes[i]
                bx0, bx1, by0, by1 = boxes[j]
                overlap = (ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1)
                assert not overlap, f"spawned enemies overlap: {boxes}"


def test_doors_blocked_while_room_combat_locked(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.write_u8(vm.addr("door_entry_cd"), 0)
    vm.write_u8(vm.addr("actual_action"), 0x0F)
    vm.write_u8(vm.addr("EXISTING_DOORS"), 1)  # left door open (non-negative)
    lx = vm.read_u8(vm.addr("left_door_position"))
    ly = vm.read_u8(vm.addr("left_door_position") + 3)
    vm.write_entity(vm.addr("player_position"), x=lx, w=4, y=ly, h=16)

    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("change_room"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) == 0

    vm.write_u8(vm.addr("room_combat_locked"), 0)
    vm.call("doors_collision_asm")
    assert vm.read_u8(vm.addr("change_room")) != 0


def test_jumper_draw_and_update_tstate_budget(vm: TradAmsVM) -> None:
    _spawn_boss(vm)
    vm.call("init_mask_lut_asm")
    t_draw = vm.call("draw_sprite_masked_at_asm", hl=vm.addr("JUMPER_SPRITE_NORMAL"), bc=(60 << 8) | 34, de=(48 << 8) | 12)
    t_ai = vm.call("jumper_state_machine")
    assert t_draw < 42_000
    assert t_ai < 2_000


def test_hud_sticky_msg_persists_until_cleared(vm: TradAmsVM) -> None:
    # Write a short #99-terminated message ("SHOP BITS" = 9 chars) in scratch RAM
    msg_addr = 0x9000
    vm.write_bytes(msg_addr, [19, 8, 15, 16, 0, 2, 9, 20, 19, 99])
    vm.call("hud_show_sticky_msg_asm", hl=msg_addr)
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF
    x_pos = vm.read_u8(vm.addr("Sentences_values"))
    assert 20 < x_pos < 50

    for _ in range(100):
        vm.call("hud_update_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0xFF

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0


def test_room_clear_spawns_one_reward_object(vm: TradAmsVM) -> None:
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])  # CONNECTOR_ROOM
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.call("check_room_clear_asm")

    objs = vm.read_bytes(vm.addr("all_objects"), 10)
    rooms = vm.read_bytes(vm.addr("all_objects") + 10, 10)
    in_room = [objs[i] for i in range(10) if objs[i] != 0 and rooms[i] == 1]
    assert len(in_room) == 1


def test_mask_lut_matches_mode1_formula(vm: TradAmsVM) -> None:
    vm.call("init_mask_lut_asm")
    assert vm.read_u8(vm.addr("mask_lut_ready")) == 1
    lut = vm.read_bytes(0x7F00, 256)
    for b in range(256):
        expected = (~(b | ((b >> 4) | ((b & 0x0F) << 4)))) & 0xFF
        assert lut[b] == expected, f"LUT mismatch at {b:#04x}"


def test_enemy_dirty_mask_skips_stationary_enemies(vm: TradAmsVM) -> None:
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("all_defined_enemies"), 1)
    vm.write_u8(vm.addr("all_defined_enemies") + 5, 1)
    pos_base = vm.addr("all_enemy_position")
    vm.write_entity(pos_base, x=10, w=4, y=60, h=16)
    vm.write_entity(pos_base + 6, x=50, w=4, y=120, h=16)

    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    t_skip = vm.call("draw_all_enemies_asm")
    assert t_skip < 100

    scratch = 0x9000
    vm.write_entity(scratch, x=10, w=4, y=60, h=16)
    vm.call("clean_last_position_entity", hl=scratch)
    assert vm.read_u8(vm.addr("enemy_dirty_mask")) == 0x01
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x04) != 0


def test_eight_enemies_supported_and_drawn_within_budget(vm: TradAmsVM) -> None:
    vm.call("init_mask_lut_asm")
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("sr_mode"), 0)
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16)
    spr = vm.addr("Tradams_Robot_0")
    hi, lo = (spr >> 8) & 0xFF, spr & 0xFF
    coords = [(12, 60), (20, 60), (28, 60), (36, 60), (12, 100), (20, 100), (28, 100), (36, 100)]
    for i, (x, y) in enumerate(coords):
        vm.write_bytes(vm.addr("all_defined_enemies") + i * 5, [1, hi, lo, 1, 0])
        vm.write_entity(vm.addr("all_enemy_position") + i * 6, x=x, w=4, y=y, h=16)

    # All 8 dirty (room entry)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    t_all = vm.call("draw_all_enemies_asm")
    assert t_all < 90_000

    # 4 dirty (in-frame staggered movement) on a fresh VM
    vm2 = TradAmsVM()
    vm2.call("init_mask_lut_asm")
    vm2.call("reset_enemies_room_asm")
    vm2.write_u8(vm2.addr("sr_mode"), 0)
    vm2.write_entity(vm2.addr("player_position"), x=68, w=4, y=160, h=16)
    for i, (x, y) in enumerate(coords):
        vm2.write_bytes(vm2.addr("all_defined_enemies") + i * 5, [1, hi, lo, 1, 0])
        vm2.write_entity(vm2.addr("all_enemy_position") + i * 6, x=x, w=4, y=y, h=16)
    vm2.write_u8(vm2.addr("dirty_groups"), 0xFF)
    vm2.write_u8(vm2.addr("enemy_dirty_mask"), 0x0F)
    t_half = vm2.call("draw_all_enemies_asm")
    assert t_half < 45_000


def test_jumper_unmasked_fast_path_in_open_space(vm: TradAmsVM) -> None:
    pos = _spawn_boss(vm)
    vm.write_u8(vm.addr("sr_mode"), 0)
    vm.write_entity(pos, x=20, w=12, y=60, h=48, lx=20, ly=60)
    vm.write_entity(vm.addr("player_position"), x=60, w=4, y=140, h=16)
    vm.write_u8(vm.addr("dirty_groups"), 0xFF)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    t_fast = vm.call("draw_all_enemies_asm")
    assert t_fast < 18_000


def test_get_enemy_skills_o1_all_eight_slots(vm: TradAmsVM) -> None:
    base = vm.addr("all_enemy_skills")
    for c in range(8):
        t = vm.call("get_enemy_skills", c=c)
        assert vm.cpu.hl == base + c * 8
        assert t < 100


def test_enemy_flyweight_archetypes_and_variants(vm: TradAmsVM) -> None:
    expected = [
        (0, 2, 8, 0x02),   # ENEMY_BOMBER: solid
        (1, 4, 16, 0x01),  # ENEMY_ROBOT: contact dmg
        (2, 4, 16, 0x02),  # ENEMY_TURRET: solid
        (3, 12, 48, 0x0D), # ENEMY_JUMPER: contact + no_knockback + armored_tired
    ]
    for etype, w, h, flags in expected:
        vm.call("get_enemy_archetype_asm", a=etype)
        row = vm.read_bytes(vm.cpu.hl, 8)
        assert row[0] == w and row[1] == h and row[4] == flags

    vm.call("reset_enemies_room_asm")
    vm.write_bytes(vm.addr("all_enemy_skills"), [1, 1, 8, 8, 1, 0, 0, 0])
    vm.call("apply_enemy_variant_asm", c=0, a=0x07)  # OVERCLOCK | ARMORED | OVERDRIVE
    skills = vm.read_bytes(vm.addr("all_enemy_skills"), 8)
    assert skills[0] == 2 and skills[1] == 2   # speed +1
    assert skills[2] == 12 and skills[3] == 12 # HP/MaxHP +4
    assert skills[4] == 2                      # damage +1
    assert vm.read_u8(vm.addr("enemy_variant_mask")) == 0x07


def test_object_variants_discount_and_double_effect(vm: TradAmsVM) -> None:
    vm.call("initialize_player_asm")
    vm.call("reset_objects_asm")
    vm.write_u8(vm.addr("actual_room"), 1)
    vm.write_u8(vm.addr("object_room_variant"), 0x02)  # OVAR_STORE_DISCOUNT
    vm.call("set_priced_object_screen_asm", d=6, bc=(92 << 8) | 22, a=5)
    assert vm.read_u8(vm.addr("all_objects_price")) == 4

    # Price 1 must never discount to 0 (free)
    vm.call("set_priced_object_screen_asm", d=2, bc=(92 << 8) | 38, a=1)
    assert vm.read_u8(vm.addr("all_objects_price") + 1) == 1

    # OVAR_DOUBLE_EFFECT doubles positive stat upgrade (ID 7 = +1 damage -> +2 damage)
    vm.call("reset_objects_asm")
    vm.call("set_object_screen_asm", d=7, bc=(92 << 8) | 22)
    dmg_before = vm.read_u8(vm.addr("player_skills") + 4)
    vm.write_u8(vm.addr("object_room_variant"), 0x01)  # OVAR_DOUBLE_EFFECT
    vm.call("use_object_asm", d=7, c=0, hl=vm.addr("all_position_objects"))
    assert vm.read_u8(vm.addr("player_skills") + 4) == dmg_before + 2


def test_main_menu_keycaps_draw_and_clear_cleanly(vm: TradAmsVM) -> None:
    vm.call("draw_main_senteces_menu")
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(118 << 8) | 14)
    vram_w = vm.cpu.hl
    assert vm.read_u8(vram_w) != 0

    vm2 = TradAmsVM()
    vm2.write_u8(vram_w, 0xAA)
    vm2.call("clear_main_menu_sentences")
    assert vm2.read_u8(vram_w) == 0


def test_boss_room_alternates_jumper_and_burrower_by_level(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("actual_level"), 1)
    vm.call("set_boss_room_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 3  # ENEMY_JUMPER

    vm.write_u8(vm.addr("actual_level"), 2)
    vm.call("set_boss_room_asm")
    assert vm.read_u8(vm.addr("all_defined_enemies") + 3) == 4  # ENEMY_BURROWER
    assert vm.read_u8(vm.addr("all_enemy_position") + 1) == 12
    assert vm.read_u8(vm.addr("all_enemy_position") + 4) == 48


def test_burrower_dives_hides_and_ignores_bullets_underground(vm: TradAmsVM) -> None:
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
    vm.call("initialize_player_asm")
    vm.call("set_burrower_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=38, w=4, y=76, h=16)  # overlaps boss at (34, 60)
    vm.write_u8(vm.addr("player_damage_cooldown"), 0)
    life_before = vm.read_u8(vm.addr("player_life"))

    vm.write_u8(vm.addr("burrower_phase"), 3)  # TELEGRAPH
    vm.write_u8(vm.addr("burrower_timer"), 1)
    vm.call("burrower_state_machine")

    assert vm.read_u8(vm.addr("player_life")) < life_before
    assert vm.read_u8(vm.addr("burrower_phase")) == 1  # DIVE directly, no stun
    assert vm.read_u8(vm.addr("burrower_stunned")) == 0


def test_hud_clear_msg_clears_full_banner_safely(vm: TradAmsVM) -> None:
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(12 << 8) | 2)
    vram_left = vm.cpu.hl
    vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=(17 << 8) | 77)
    vram_right = vm.cpu.hl
    vm.write_u8(vram_left, 0xAA)
    vm.write_u8(vram_right, 0xAA)
    vm.write_u8(vm.addr("hud_msg_timer"), 50)

    vm.call("hud_clear_msg_asm")
    assert vm.read_u8(vm.addr("hud_msg_timer")) == 0
    assert vm.read_u8(vram_left) == 0
    assert vm.read_u8(vram_right) == 0


def test_floor_heal_re_marks_objects_dirty(vm: TradAmsVM) -> None:
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)  # center CPU chip
    vm.call("redraw_room_floor_art_asm")
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x03) == 0x03


def test_burrower_telegraph_is_visible_but_harmless_until_emerge(vm: TradAmsVM) -> None:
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
    vm.call("set_jumper_boss_asm")
    j_norm = vm.read_bytes(0x8000, 576)
    j_tired = vm.read_bytes(0x8240, 576)
    assert any(j_norm) and any(j_tired)
    assert j_norm != j_tired

    vm.call("set_burrower_boss_asm")
    b_norm = vm.read_bytes(0x8000, 576)
    b_dig = vm.read_bytes(0x8240, 576)
    b_stun = vm.read_bytes(0x8480, 576)
    assert any(b_norm) and any(b_dig) and any(b_stun)
    assert b_norm != b_dig and b_norm != b_stun and b_dig != b_stun
    assert b_norm != j_norm


def test_boss_room_clear_drop_does_not_overlap_stairs(vm: TradAmsVM) -> None:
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
