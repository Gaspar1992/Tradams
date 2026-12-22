"""Z80 cycle-budget stress tests, enemy-scaling benchmarks, and VRAM LUT verification."""

import pytest
from z80_harness import TradAmsVM

# Amstrad CPC PAL frame timing (4 MHz Z80A, 312 lines x 64 us = 19,968 us -> 79,872 T-states)
CPC_50HZ_FRAME_T = 79_872
CPC_25HZ_FRAME_T = 159_744

SPAWN_SLOTS = (
    (12, 54),
    (60, 54),
    (12, 150),
    (60, 150),
    (24, 72),
    (50, 72),
    (24, 134),
    (50, 134),
)


def spawn_n_active_enemies(vm: TradAmsVM, count: int) -> None:
    """Populate 1..8 active common enemies (Bomber/Robot/Turret) across safe slots."""
    base_def = vm.addr("all_defined_enemies")
    sprites = (
        vm.addr("ENEMY_BOMBER_SPRITE"),
        vm.addr("ENEMY_ROBOT_SPRITE"),
        vm.addr("ENEMY_TURRET_SPRITE"),
    )
    for slot in range(8):
        addr = base_def + slot * 5
        if slot >= count:
            vm.write_u8(addr, 0)
            continue
        etype = slot % 3
        spr = sprites[etype]
        vm.write_u8(addr + 0, 1)
        vm.write_u8(addr + 1, (spr >> 8) & 0xFF)
        vm.write_u8(addr + 2, spr & 0xFF)
        vm.write_u8(addr + 3, etype)
        vm.write_u8(addr + 4, 0)

        x, y = SPAWN_SLOTS[slot]
        vm.call("get_enemy_position", c=slot)
        p = vm.cpu.hl
        vm.write_bytes(p, [x, 4, x, y, 16, y])

        vm.call("get_enemy_skills", c=slot)
        s = vm.cpu.hl
        vm.write_bytes(s, [1, 2, 12, 12, 1, 20, 2, 12])

    vm.write_u8(vm.addr("room_combat_locked"), 1)
    vm.write_u8(vm.addr("frame_redraw_dirty"), 1)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.write_u8(vm.addr("dirty_groups"), vm.read_u8(vm.addr("dirty_groups")) | 0x04)
    vm.call("rebuild_active_enemies_asm")


def _init_playfield(vm: TradAmsVM, level: int, room_type: int) -> None:
    """Reset player, room, objects, hazards, and LUT state for a clean benchmark frame."""
    vm.call("init_mask_lut_asm")
    vm.call("initialize_player_asm")
    vm.call("initialize_player_hud_asm")
    vm.call("reset_objects_asm")
    vm.call("reset_enemies_room_asm")
    vm.call("reset_enemy_hazards_asm")
    vm.call("reset_player_mines_asm")
    vm.call("reset_attacks_asm")
    vm.call("reset_blast_fx_asm")
    vm.call("clear_room_obstacles_asm")
    vm.call("reset_special_room_asm")
    vm.write_u8(vm.addr("actual_level"), level)
    room_addr = vm.addr("actual_room")
    vm.write_u8(room_addr + 0, 0x12)
    vm.write_u8(room_addr + 1, 0x0F)
    vm.write_u8(room_addr + 2, room_type)
    vm.write_u8(room_addr + 3, 0)


def run_full_game_frame(vm: TradAmsVM) -> dict[str, int]:
    """Execute the exact game.s frame loop (update + collisions + 3 render passes + HUD + 50Hz audio)."""
    update_fns = (
        "update_attacks_asm",
        "update_enemy_hazards_asm",
        "update_player_mines_asm",
        "update_blast_fx_asm",
        "enemies_update_asm",
        "player_update_asm",
    )
    collision_fns = (
        "stairs_collision_asm",
        "enemies_bullet_collision_asm",
        "doors_collision_asm",
        "objects_collision_asm",
        "update_special_room_asm",
        "player_enemies_collision_asm",
        "check_room_clear_asm",
    )
    render_fns = (
        "clean_moved_player_asm",
        "redraw_room_floor_art_asm",
        "draw_player_early_asm",
        "draw_dirty_obstacles_asm",
        "draw_stairs_asm",
        "draw_special_room_asm",
        "draw_objects_asm",
        "draw_enemy_hazards_asm",
        "draw_player_mines_asm",
        "clean_moved_enemies_asm",
        "redraw_room_floor_art_asm",
        "draw_objects_asm",
        "draw_all_enemies_asm",
        "draw_front_mines_asm",
        "draw_attack_asm",
        "redraw_player_if_enemy_overlap_asm",
    )
    hud_fns = (
        "hud_update_msg_asm",
        "draw_player_hud_asm",
        "hud_draw_boss_bar_asm",
        "update_wall_hardware_asm",
    )
    audio_fns = (
        "music_update_asm",
        "sfx_update_asm",
    )

    t_upd = sum(vm.call(fn) for fn in update_fns)
    t_col = sum(vm.call(fn) for fn in collision_fns)
    t_ren = sum(vm.call(fn) for fn in render_fns)
    t_hud = sum(vm.call(fn) for fn in hud_fns)
    t_aud = sum(vm.call(fn) for fn in audio_fns)
    total = t_upd + t_col + t_ren + t_hud + t_aud
    return {
        "update": t_upd,
        "collisions": t_col,
        "render": t_ren,
        "hud": t_hud,
        "audio": t_aud,
        "total": total,
    }


def _report(label: str, frames: list[dict[str, int]]) -> tuple[int, int, int, int]:
    """Print steady-state and peak T-state telemetry and return summary metrics."""
    totals = [f["total"] for f in frames]
    mean_t = sum(totals) // len(totals)
    peak_i = max(range(len(frames)), key=lambda i: frames[i]["total"])
    peak = frames[peak_i]
    steady = frames[1:] if len(frames) > 1 else frames
    steady_totals = [f["total"] for f in steady]
    steady_mean = sum(steady_totals) // len(steady_totals)
    steady_peak = max(steady_totals)
    pct_50 = steady_mean * 100.0 / CPC_50HZ_FRAME_T
    fps_est = 50.0 * CPC_50HZ_FRAME_T / max(1, steady_mean)
    print(
        f"\n[PERF] {label}: steady_mean={steady_mean:,}T (~{min(50.0, fps_est):.1f} FPS, {pct_50:.1f}% of 50Hz) "
        f"steady_peak={steady_peak:,}T frame0_peak={peak['total']:,}T "
        f"[upd={peak['update']:,} col={peak['collisions']:,} ren={peak['render']:,} "
        f"hud={peak['hud']:,} aud={peak['audio']:,}]"
    )
    return mean_t, peak["total"], steady_mean, steady_peak


def test_perf_audio_isr_50hz_overhead(vm: TradAmsVM) -> None:
    """Verify 50Hz music + SFX ISR overhead stays under 4,000 T-states (<5% of a PAL frame)."""
    peak_audio = 0
    for theme in (0, 1, 2):
        vm.call("music_set_theme_asm", a=theme)
        vm.call("sfx_play_shot_asm")
        for _ in range(6):
            t = vm.call("music_update_asm") + vm.call("sfx_update_asm")
            peak_audio = max(peak_audio, t)
        vm.call("sfx_play_explosion_asm")
        for _ in range(6):
            t = vm.call("music_update_asm") + vm.call("sfx_update_asm")
            peak_audio = max(peak_audio, t)
    print(f"\n[PERF] Audio 50Hz ISR (3 themes + shot/explosion SFX): peak={peak_audio:,}T ({peak_audio*100/CPC_50HZ_FRAME_T:.2f}% of 50Hz)")
    assert peak_audio < 4_000


def test_perf_stress_lv16_tactical_room_chaos(vm: TradAmsVM) -> None:
    """Verify Lv 16 tactical room with 4 obstacles, 4 enemies, 3x shots, dash, and mine stays within 25Hz budget."""
    _init_playfield(vm, level=16, room_type=1)  # CONNECTOR_ROOM
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    vm.call("set_enemies_room_asm")
    vm.write_u8(vm.addr("player_shot_flags"), 0x07)  # PIERCE | PARABOLIC | BOUNCE
    vm.write_u8(vm.addr("player_bag") + 2, 5)  # 5 mines

    frames = []
    for f in range(8):
        # Move right + shoot + dash on frame 0 + mine on frame 2
        action = 0x04 | 0x10  # RIGHT + SPACE
        if f == 0:
            action |= 0x80  # DASH
        if f == 2:
            action |= 0x40  # MINE
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv16 Tactical Chaos (4 obs + 4 enemies + 3x shots + dash + mine)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 350_000


def test_perf_stress_snake_boss_6_entities(vm: TradAmsVM) -> None:
    """Verify Lv 15 Snake boss (6 segments + shots + Boss HP bar) stays within 25Hz steady-state budget."""
    _init_playfield(vm, level=15, room_type=9)  # BOSSES_ROOM
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)  # PIERCE | BOUNCE

    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x08 | 0x10)  # LEFT + SPACE
        frames.append(run_full_game_frame(vm))

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv15 Snake Boss (6 entities + shots + Boss HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 350_000


def test_perf_stress_overlord_enraged_lv16(vm: TradAmsVM) -> None:
    """Verify Lv 16 Mainframe Overlord Enraged stays within 25Hz steady-state budget."""
    _init_playfield(vm, level=16, room_type=9)  # BOSSES_ROOM
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("get_enemy_skills", c=0)
    vm.write_u8(vm.cpu.hl + 2, 40)  # Trigger Boss HP bar + RAGE label

    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x04 | 0x10)  # RIGHT + SPACE
        frames.append(run_full_game_frame(vm))

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv16 Mainframe Overlord Enraged (3x1 + RAGE HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 320_000


def test_perf_stress_burrower_boss_3x1_lv14(vm: TradAmsVM) -> None:
    """Verify Lv 14 Burrower boss (3x1 + shots + mine + HP bar) stays within 25Hz steady-state budget."""
    _init_playfield(vm, level=14, room_type=9)  # BOSSES_ROOM
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_burrower_boss_asm")
    vm.write_u8(vm.addr("player_bag") + 2, 3)

    frames = []
    for f in range(10):
        action = 0x02 | 0x10  # UP + SPACE
        if f == 1:
            action |= 0x40  # MINE
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv14 Burrower Boss (3x1 + shots + mine + HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 320_000


def test_perf_stress_mine_blast_worst_case_spike(vm: TradAmsVM) -> None:
    """Verify a single mine destroying 4 clustered obstacles completes within frame spike bounds."""
    _init_playfield(vm, level=12, room_type=1)
    obs_addr = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 4)
    # Cluster all 4 obstacles around (36, 90) so a single mine blasts all 4 at once
    vm.write_bytes(obs_addr + 0, [30, 4, 30, 84, 16, 84])
    vm.write_bytes(obs_addr + 6, [40, 4, 40, 84, 16, 84])
    vm.write_bytes(obs_addr + 12, [30, 4, 30, 100, 16, 100])
    vm.write_bytes(obs_addr + 18, [40, 4, 40, 100, 16, 100])

    # Place 1 active mine with timer=1 about to detonate at (35, 92)
    mines_addr = vm.addr("player_mines")
    vm.write_bytes(mines_addr, [1, 1, 35, 2, 35, 92, 8, 92])
    vm.write_u8(vm.addr("player_mines_active"), 1)

    frame = run_full_game_frame(vm)
    _report("Mine Blast Worst-Case Spike (4 obstacles destroyed simultaneously)", [frame])
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 0
    assert frame["update"] < 50_000
    assert frame["total"] < 280_000


@pytest.mark.parametrize("enemy_count", [1, 2, 3, 4, 5, 6, 7, 8])
def test_perf_scaling_1_to_8_enemies_with_player_and_bullets(
    vm: TradAmsVM, enemy_count: int
) -> None:
    """Verify frame time scaling from 1 to 8 simultaneous active enemies with obstacles and shots."""
    _init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    spawn_n_active_enemies(vm, enemy_count)
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)  # PIERCE | BOUNCE

    frames = []
    for f in range(8):
        action = (0x04 if f % 2 == 0 else 0x08) | 0x10  # strafe + shoot
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    _, _, steady_mean, steady_peak = _report(f"Scaling {enemy_count} enemies + 4 obs + shots", frames)
    # Even at hard engine cap of 8 simultaneous enemies, steady-state stays playable (< 2x 25Hz ceiling)
    assert steady_mean < 210_000
    assert steady_peak < 290_000


def test_perf_stress_bullet_hell_max_projectiles(vm: TradAmsVM) -> None:
    """Verify saturated projectile load (6 enemy bullets + 3 mines + 4 enemies + dash) stays within 25Hz."""
    _init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    spawn_n_active_enemies(vm, 4)
    vm.write_u8(vm.addr("player_shot_flags"), 0x07)
    vm.write_u8(vm.addr("player_bag") + 2, 3)

    # Saturate all 6 enemy hazard slots with active bullets
    for slot in range(6):
        vm.call(
            "spawn_enemy_bullet_asm",
            d=16 + slot * 8,
            e=56 + (slot % 3) * 28,
            b=1 if slot % 2 == 0 else 255,
            c=0 if slot < 3 else 2,
        )

    # Place 3 player mines (MAX_PLAYER_MINES = 3)
    mines_addr = vm.addr("player_mines")
    for m in range(3):
        vm.write_bytes(mines_addr + m * 8, [1, 30, 20 + m * 14, 2, 20 + m * 14, 110, 8, 110])
    vm.write_u8(vm.addr("player_mines_active"), 3)

    frames = []
    for f in range(8):
        action = 0x04 | 0x10 | (0x80 if f == 0 else 0x00)
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    _, _, steady_mean, steady_peak = _report(
        "Bullet Hell (6 enemy bullets + 3 mines + 4 enemies + player dash/shots)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 235_000


def test_perf_micro_optimizations_impact(vm: TradAmsVM) -> None:
    """Verify fast-path cycle savings for floor_heal, dirty_groups, boss HP bar, and ZX7B decrunch."""
    _init_playfield(vm, level=8, room_type=1)

    # 1. Floor heal idle vs dirty
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    t_floor_idle = vm.call("redraw_room_floor_art_asm")
    vm.write_u8(vm.addr("floor_heal_needed"), 1)
    t_floor_dirty = vm.call("redraw_room_floor_art_asm")

    # 2. Observer dirty_groups skip vs active object draw
    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    t_obj_skip = vm.call("draw_objects_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0x02)
    t_obj_draw = vm.call("draw_objects_asm")

    # 3. Boss HP bar dirty skip vs redraw
    vm.write_u8(vm.addr("actual_room") + 2, 9)
    vm.call("set_overlord_boss_asm")
    t_bar_draw = vm.call("hud_draw_boss_bar_asm")
    t_bar_skip = vm.call("hud_draw_boss_bar_asm")

    # 4. ZX7B boss decrunch
    t_zx7b = vm.call(
        "cpct_zx7b_decrunch_s_asm",
        hl=vm.addr("JUMPER_PACK_ZX7B_END"),
        de=0xA17F,
    )

    print(
        f"\n[PERF] Micro-optimizations: floor_heal({t_floor_idle}T vs {t_floor_dirty}T) | "
        f"observer_obj({t_obj_skip}T vs {t_obj_draw}T) | "
        f"boss_bar({t_bar_skip}T vs {t_bar_draw}T) | zx7b_3x1_boss={t_zx7b:,}T"
    )
    assert t_floor_idle < 100
    assert t_obj_skip < 100
    assert t_obj_draw < 100
    assert vm.read_u8(vm.addr("ext_obj_sprites_ready")) == 0
    assert t_bar_skip * 4 < t_bar_draw
    assert t_zx7b < 100_000


def test_fast_get_screen_ptr_matches_cpct_across_all_rows(vm: TradAmsVM) -> None:
    """Verify High-RAM VRAM_ROW_LUT (0x9800..0x99C7) matches cpct_getScreenPtr_asm on all 200 rows."""
    t_init = vm.call("init_mask_lut_asm")
    assert t_init < 35_000
    for y in range(200):
        for x in (0, 17, 40, 79):
            bc = (y << 8) | x
            vm.call("cpct_getScreenPtr_asm", de=0xC000, bc=bc)
            expected = vm.cpu.hl
            t_fast = vm.call("fast_get_screen_ptr_asm", bc=bc)
            assert vm.cpu.hl == expected
            assert t_fast < 120


def _spawn_typed_enemies(vm: TradAmsVM, types_and_dims: list[tuple[int, str, int, int]]) -> None:
    """Spawn a custom list of typed enemies (etype, sprite_sym, w, h) into slots 0..7."""
    vm.call("reset_enemies_room_asm")
    base = vm.addr("all_defined_enemies")
    for slot, (etype, spr_sym, w, h) in enumerate(types_and_dims):
        spr = vm.addr(spr_sym)
        x = 12 + (slot % 4) * 16
        y = 56 + (slot // 4) * 56
        vm.write_bytes(base + slot * 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, etype, slot & 3])
        vm.call("get_enemy_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=x, w=w, y=y, h=h, lx=x, ly=y)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0xFF)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("rebuild_active_enemies_asm")


def test_perf_mixed_bloque_c_6_enemies(vm: TradAmsVM) -> None:
    """Verify mixed Bloque C+ enemy roster (Hopper, Mole, Charger, Sentinel) stays within cycle bounds."""
    _init_playfield(vm, level=12, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    _spawn_typed_enemies(
        vm,
        [
            (10, "Tradams_Hopper_0", 3, 12),
            (10, "Tradams_Hopper_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
            (8, "Tradams_Charger_0", 4, 12),
            (9, "Tradams_Sentinel_0", 4, 12),
        ],
    )
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)

    frames = []
    for f in range(10):
        action = (0x04 if f % 2 == 0 else 0x08) | 0x10
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    _, _, steady_mean, steady_peak = _report(
        "Bloque C+ Mixed (2 Hopper + 2 Mole + Charger + Sentinel + shots)", frames
    )
    assert steady_mean < 190_000
    assert steady_peak < 260_000


def test_perf_hopper_mole_chaos_4v4(vm: TradAmsVM) -> None:
    """Verify 8 modular Bloque C+ enemies (4 Hoppers + 4 Moles) stay within cycle bounds."""
    _init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    _spawn_typed_enemies(
        vm,
        [
            (10, "Tradams_Hopper_0", 3, 12),
            (10, "Tradams_Hopper_0", 3, 12),
            (10, "Tradams_Hopper_0", 3, 12),
            (10, "Tradams_Hopper_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
            (11, "Tradams_Mole_0", 3, 12),
        ],
    )
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)

    frames = []
    for f in range(10):
        action = (0x04 if f % 2 == 0 else 0x08) | 0x10
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))

    _, _, steady_mean, steady_peak = _report(
        "Bloque C+ Chaos (4 Hoppers + 4 Moles = 8 modular enemies)", frames
    )
    assert steady_mean < 210_000
    assert steady_peak < 290_000


def test_perf_dirty_obstacles_clean_fast_exit_and_single_redraw(vm: TradAmsVM) -> None:
    """Verify draw_dirty_obstacles_asm exits in <30T when clean and redraws only 1 hit obstacle out of 8."""
    _init_playfield(vm, level=16, room_type=1)
    obs_addr = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 8)
    coords = (
        (16, 58),
        (28, 58),
        (40, 58),
        (52, 58),
        (16, 124),
        (28, 124),
        (40, 124),
        (52, 124),
    )
    for idx, (ox, oy) in enumerate(coords):
        vm.write_entity(obs_addr + idx * 6, x=ox, w=4, y=oy, h=16)

    # Clean fast-path must exit in < 30 T-states
    vm.write_u8(vm.addr("obstacle_dirty_mask"), 0)
    t_clean = vm.call("draw_dirty_obstacles_asm")
    assert t_clean < 30, f"draw_dirty_obstacles_asm clean path took {t_clean}T (expected <30T)"

    # Place 1 enemy bullet at (39, 62) moving right (+1, 0) into obstacle slot 2 at (40, 58)
    vm.write_bytes(vm.addr("enemy_hazards"), [1, 1, 0, 45, 39, 1, 39, 62, 4, 62])
    vm.write_u8(vm.addr("enemy_hazards_active"), 1)
    t_upd = vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == (1 << 2)

    t_one = vm.call("draw_dirty_obstacles_asm")
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 0

    t_all = vm.call("draw_room_obstacles_asm")
    print(
        f"\n[PERF] Dirty obstacles: clean={t_clean}T | 1-hit update={t_upd:,}T | "
        f"1-dirty redraw={t_one:,}T vs 8-obstacle full={t_all:,}T"
    )
    assert t_one * 4 < t_all, f"Expected 1-obstacle redraw ({t_one}T) << 8-obstacle redraw ({t_all}T)"


def test_perf_attack_indexing_and_idle_early_out(vm: TradAmsVM) -> None:
    """Verify constant-time get_attack_position across slots 0..9, idle early-outs, and active_attack_count guards."""
    _init_playfield(vm, level=8, room_type=1)
    base_pos = vm.addr("all_attack_position")

    # 1. Constant-time get_attack_position across slots 0..9 + register preservation
    times: list[int] = []
    for slot in range(10):
        bc_in = 0x5A00 | slot
        t = vm.call(
            "get_attack_position",
            bc=bc_in,
            de=0x1234,
            ix=0x2345,
            iy=0x3456,
        )
        assert vm.cpu.hl == base_pos + slot * 6
        assert vm.cpu.bc == bc_in
        assert vm.cpu.de == 0x1234
        assert vm.cpu.ix == 0x2345
        assert vm.cpu.iy == 0x3456
        assert t <= 70, f"get_attack_position(slot={slot}) too slow: {t}T"
        times.append(t)
    assert max(times) - min(times) <= 8, f"get_attack_position not constant-time: {times}"

    # 2. Idle early-out when active_attack_count == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0
    t_upd_idle = vm.call("update_attacks_asm")
    t_drw_idle = vm.call("draw_attack_asm")
    spawn_n_active_enemies(vm, 4)
    t_col_idle = vm.call("enemies_bullet_collision_asm")
    assert t_upd_idle < 50, f"update_attacks_asm idle too slow: {t_upd_idle}T"
    assert t_drw_idle < 50, f"draw_attack_asm idle too slow: {t_drw_idle}T"
    assert t_col_idle < 50, f"enemies_bullet_collision_asm idle too slow: {t_col_idle}T"

    # 3. active_attack_count lifecycle: spawn -> disable -> underflow guard -> reset
    vm.write_entity(vm.addr("player_position"), x=36, w=4, y=92, h=16, lx=36, ly=92)
    vm.write_u8(vm.addr("player_vision"), 2)  # RIGHT
    vm.call(
        "set_attack_into_screen",
        hl=vm.addr("player_vision"),
        ix=vm.addr("player_skills"),
        de=vm.addr("player_position"),
    )
    assert vm.read_u8(vm.addr("active_attack_count")) == 1

    atk0 = vm.addr("all_attacks")
    vm.call("get_attack_position", bc=0)
    pos0 = vm.cpu.hl
    vm.call("disabled_actual_attack", ix=atk0, iy=pos0)
    assert vm.read_u8(atk0) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0

    # Calling disabled_actual_attack again on an already-inactive slot must not underflow
    vm.call("disabled_actual_attack", ix=atk0, iy=pos0)
    assert vm.read_u8(atk0) == 0
    assert vm.read_u8(vm.addr("active_attack_count")) == 0

    # Reset clears active_attack_count even after spawning multiple shots
    vm.call(
        "set_attack_into_screen",
        hl=vm.addr("player_vision"),
        ix=vm.addr("player_skills"),
        de=vm.addr("player_position"),
    )
    assert vm.read_u8(vm.addr("active_attack_count")) == 1
    vm.call("reset_attacks_asm")
    assert vm.read_u8(vm.addr("active_attack_count")) == 0


def test_perf_active_enemy_dirty_gate_and_death_rebuild(vm: TradAmsVM) -> None:
    """Verify steady-state ensure_active_enemies_asm skips 8-slot scans and rebuilds on death."""
    _init_playfield(vm, level=8, room_type=1)
    spawn_n_active_enemies(vm, 4)
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert vm.read_u8(vm.addr("active_enemy_count")) == 4

    # Clean path must early-out in < 75T while preserving BC/DE/HL/IX/IY and returning count in A
    t_clean = vm.call(
        "ensure_active_enemies_asm",
        bc=0x1122,
        de=0x3344,
        hl=0x5566,
        ix=0x7788,
        iy=0x99AA,
    )
    assert vm.cpu.a == 4
    assert vm.cpu.bc == 0x1122
    assert vm.cpu.de == 0x3344
    assert vm.cpu.hl == 0x5566
    assert vm.cpu.ix == 0x7788
    assert vm.cpu.iy == 0x99AA
    assert t_clean < 75, f"ensure_active_enemies_asm clean path took {t_clean}T (expected <75T)"

    # Dirty path executes full rebuild and clears active_enemies_dirty
    vm.write_u8(vm.addr("active_enemies_dirty"), 1)
    t_dirty = vm.call("ensure_active_enemies_asm")
    assert vm.cpu.a == 4
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0
    assert t_dirty > t_clean * 4

    # Killing an enemy in enemies_update_asm marks dirty and rebuilds active_enemy_count on exit
    vm.call("get_enemy_skills", c=2)
    vm.write_u8(vm.cpu.hl + 2, 0)
    vm.call("enemies_update_asm")
    assert vm.read_u8(vm.addr("active_enemy_count")) == 3
    assert vm.read_u8(vm.addr("active_enemies_dirty")) == 0


def test_perf_hazard_and_mine_zero_count_early_outs(vm: TradAmsVM) -> None:
    """Verify zero-count early-outs in hazards.s and enemy_hazards_active lifecycle."""
    _init_playfield(vm, level=8, room_type=1)
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 0
    assert vm.read_u8(vm.addr("player_mines_active")) == 0

    t_eh_upd = vm.call("update_enemy_hazards_asm")
    t_eh_drw = vm.call("draw_enemy_hazards_asm")
    t_pm_upd = vm.call("update_player_mines_asm")
    assert t_eh_upd < 50, f"update_enemy_hazards_asm idle too slow: {t_eh_upd}T"
    assert t_eh_drw < 50, f"draw_enemy_hazards_asm idle too slow: {t_eh_drw}T"
    assert t_pm_upd < 50, f"update_player_mines_asm idle too slow: {t_pm_upd}T"

    # Spawn 1 enemy bullet and 1 enemy mine -> enemy_hazards_active == 2
    shooter = 0x9000
    vm.write_entity(shooter, x=36, w=4, y=80, h=16)
    vm.call("spawn_enemy_bullet_asm", iy=shooter, a=0)
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 1
    vm.call("spawn_enemy_mine_asm", iy=shooter)
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 2
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 1

    # Expire both hazards -> counter returns to 0 cleanly
    hz = vm.addr("enemy_hazards")
    vm.write_u8(hz + 3, 1)
    vm.write_u8(hz + 10 + 3, 1)
    vm.call("update_enemy_hazards_asm")
    assert vm.read_u8(vm.addr("enemy_hazards_active")) == 0
    assert vm.read_u8(vm.addr("enemy_mines_active")) == 0


def test_perf_bomber_slot_staggering_spreads_updates(vm: TradAmsVM) -> None:
    """Verify multiple ENEMY_BOMBER units update on staggered frames instead of synchronizing."""
    _init_playfield(vm, level=8, room_type=1)
    base = vm.addr("all_defined_enemies")
    spr = vm.addr("ENEMY_BOMBER_SPRITE")
    bomber_slots = (0, 3, 6)
    coords = ((16, 60), (40, 60), (60, 120))
    for slot, (x, y) in zip(bomber_slots, coords):
        vm.write_bytes(base + slot * 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, 0, 0])
        vm.call("get_enemy_position", c=slot)
        vm.write_entity(vm.cpu.hl, x=x, w=4, y=y, h=16, lx=x, ly=y)
        vm.call("get_enemy_skills", c=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 12, 12, 1, 20, 2, 12])
        vm.write_u8(vm.addr("enemy_attack_timer") + slot, 10)
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("miner_ai_tick"), 2)

    # Track which bomber slots decrement their attack timer on each of 3 consecutive frames
    active_per_frame: list[list[int]] = []
    for _ in range(3):
        before = [vm.read_u8(vm.addr("enemy_attack_timer") + s) for s in bomber_slots]
        vm.call("enemies_update_asm")
        after = [vm.read_u8(vm.addr("enemy_attack_timer") + s) for s in bomber_slots]
        ran = [s for s, b, a in zip(bomber_slots, before, after) if a != b]
        active_per_frame.append(ran)

    assert all(len(ran) == 1 for ran in active_per_frame), (
        f"Expected 1 bomber per frame across 3 ticks, got {active_per_frame}"
    )
    assert sorted(ran[0] for ran in active_per_frame) == list(bomber_slots)


def test_perf_overlord_patrol_suppresses_center_emblem_redraws(vm: TradAmsVM) -> None:
    """Verify Overlord patrol over X=34..44 uses fast draw and skips EMBLEM_BOSS_SKULL redraws."""
    _init_playfield(vm, level=16, room_type=9)
    vm.clear_playfield_vram()
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)

    # Patrol 1 step from X=34 -> X=35 (directly overlapping center emblem X=35..45, Y=86..114)
    vm.write_u8(vm.addr("overlord_dir_x"), 1)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("overlord_state_machine")
    vm.call("clean_moved_enemies_asm")

    # Overlord should have taken _cme_fast_draw (not deferred to draw_all_enemies_asm)
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # redraw_room_floor_art_asm must suppress bit 6 while Overlord is active and exit fast
    t_floor = vm.call("redraw_room_floor_art_asm")
    assert t_floor < 150, f"Overlord center-emblem heal was not suppressed: {t_floor}T"
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0


def test_perf_cached_draw_y_sort_ordering_and_clean_count(vm: TradAmsVM) -> None:
    """Verify draw_all_enemies_asm sorts by cached Y (Snake Head=255 last) and clears _dae_draw_count when clean."""
    _init_playfield(vm, level=15, room_type=9)
    vm.clear_playfield_vram()
    base = vm.addr("all_defined_enemies")
    spr = vm.addr("ENEMY_ROBOT_SPRITE")
    # Slot 0: Snake Head at Y=50 (must sort LAST with priority 255)
    # Slot 1: Robot at Y=140, Slot 2: Robot at Y=60, Slot 3: Robot at Y=100
    specs = [
        (0, 5, 50),
        (1, 1, 140),
        (2, 1, 60),
        (3, 1, 100),
    ]
    for slot, etype, y in specs:
        vm.write_bytes(base + slot * 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, etype, 0])
        vm.call("get_enemy_position", c=slot)
        vm.write_entity(vm.cpu.hl, x=16 + slot * 12, w=4, y=y, h=16, lx=16 + slot * 12, ly=y)
    vm.call("rebuild_active_enemies_asm")
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x0F)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    vm.call("draw_all_enemies_asm")

    assert vm.read_u8(vm.addr("_dae_draw_count")) == 4
    order = list(vm.read_bytes(vm.addr("enemy_draw_order"), 4))
    assert order == [2, 3, 1, 0], f"Expected Y-sorted order [2, 3, 1, 0], got {order}"

    # Clean call clears _dae_draw_count to 0 so draw_front_mines_asm skips stale checks
    vm.call("draw_all_enemies_asm")
    assert vm.read_u8(vm.addr("_dae_draw_count")) == 0


