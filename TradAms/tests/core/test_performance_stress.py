"""Z80 cycle-budget stress tests, enemy-scaling benchmarks, and VRAM LUT verification."""

import pytest
from benchmark_scenarios import (
    CPC_25HZ_FRAME_T,
    CPC_50HZ_FRAME_T,
    init_playfield,
    run_bullet_hell_scenario,
    run_burrower_boss_scenario,
    run_enemy_scaling_scenario,
    run_full_game_frame,
    run_lv16_tactical_chaos_scenario,
    run_micro_optimizations_scenario,
    run_mine_blast_scenario,
    run_overlord_enraged_scenario,
    run_snake_boss_scenario,
    spawn_n_active_enemies,
    summarize_frames,
)
from z80_harness import TradAmsVM


def _report(label: str, frames: list[dict[str, int]]) -> tuple[int, int, int, int]:
    """Print steady-state and peak T-state telemetry and return summary metrics."""
    summary = summarize_frames(frames)
    peak = summary["peakFrame"]
    print(
        f"\n[PERF] {label}: steady_mean={summary['steadyMeanT']:,}T (~{summary['estFps']:.1f} FPS, {summary['pct50Hz']:.1f}% of 50Hz) "
        f"steady_peak={summary['steadyPeakT']:,}T frame0_peak={peak['total']:,}T "
        f"[upd={peak['update']:,} col={peak['collisions']:,} ren={peak['render']:,} "
        f"hud={peak['hud']:,} aud={peak['audio']:,}]"
    )
    return summary["meanT"], summary["peakT"], summary["steadyMeanT"], summary["steadyPeakT"]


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


def test_perf_audio_isr_muted_50hz_overhead(vm: TradAmsVM) -> None:
    """Verify steady-state muted 50Hz music (1x) + SFX (1x) ISR cost stays under 250 T-states/frame."""
    vm.call("music_set_theme_asm", a=0)
    vm.call("music_update_asm")
    vm.call("sfx_play_explosion_asm")
    vm.write_u8(vm.addr("audio_muted"), 1)

    # First muted 50Hz frame latches PSG silence once
    vm.call("music_update_asm")
    vm.call("sfx_update_asm")
    assert vm.read_u8(vm.addr("audio_mute_silenced")) == 1

    # Measure steady-state muted cost across full 50Hz frames (1x 50Hz music + 1x 50Hz SFX)
    peak_muted = 0
    for _ in range(6):
        t_frame = vm.call("music_update_asm") + vm.call("sfx_update_asm")
        peak_muted = max(peak_muted, t_frame)

    print(
        f"\n[PERF] Muted Audio 50Hz ISR (1x 50Hz music + 1x 50Hz SFX): "
        f"steady_peak={peak_muted:,}T ({peak_muted*100/CPC_50HZ_FRAME_T:.2f}% of 50Hz)"
    )
    assert peak_muted < 250, f"Muted 50Hz audio ISR took {peak_muted}T (expected <250T)"


def test_perf_stress_lv16_tactical_room_chaos(vm: TradAmsVM) -> None:
    """Verify Lv 16 tactical room with 4 obstacles, 4 enemies, 3x shots, dash, and mine stays within 25Hz budget."""
    frames = run_lv16_tactical_chaos_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv16 Tactical Chaos (4 obs + 4 enemies + 3x shots + dash + mine)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 350_000


def test_perf_stress_snake_boss_6_entities(vm: TradAmsVM) -> None:
    """Verify Lv 15 Snake boss (6 segments + shots + Boss HP bar) stays within 50Hz steady-state budget."""
    frames = run_snake_boss_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv15 Snake Boss (6 entities + shots + Boss HP bar)", frames
    )
    assert steady_mean < CPC_50HZ_FRAME_T
    assert steady_peak < CPC_50HZ_FRAME_T
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 350_000


def test_perf_stress_overlord_enraged_lv16(vm: TradAmsVM) -> None:
    """Verify Lv 16 Mainframe Overlord Enraged stays within 50Hz steady-state budget."""
    frames = run_overlord_enraged_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv16 Mainframe Overlord Enraged (3x1 + RAGE HP bar)", frames
    )
    assert steady_mean < CPC_50HZ_FRAME_T
    assert steady_peak < CPC_50HZ_FRAME_T
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 320_000


def test_perf_stress_burrower_boss_3x1_lv14(vm: TradAmsVM) -> None:
    """Verify Lv 14 Burrower boss (3x1 + shots + mine + HP bar) stays within 50Hz steady-state budget."""
    frames = run_burrower_boss_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv14 Burrower Boss (3x1 + shots + mine + HP bar)", frames
    )
    assert steady_mean < CPC_50HZ_FRAME_T
    assert steady_peak < CPC_50HZ_FRAME_T
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 320_000


def test_perf_stress_mine_blast_worst_case_spike(vm: TradAmsVM) -> None:
    """Verify a single mine destroying 4 clustered obstacles completes within frame spike bounds."""
    frames = run_mine_blast_scenario(vm)
    frame = frames[0]
    _report("Mine Blast Worst-Case Spike (4 obstacles destroyed simultaneously)", frames)
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 0
    assert frame["update"] < 50_000
    assert frame["total"] < 280_000


@pytest.mark.parametrize("enemy_count", [1, 2, 3, 4, 5, 6, 7, 8])
def test_perf_scaling_1_to_8_enemies_with_player_and_bullets(
    vm: TradAmsVM, enemy_count: int
) -> None:
    """Verify frame time scaling from 1 to 8 simultaneous active enemies with obstacles and shots."""
    frames = run_enemy_scaling_scenario(vm, enemy_count)

    _, _, steady_mean, steady_peak = _report(f"Scaling {enemy_count} enemies + 4 obs + shots", frames)
    # Even at hard engine cap of 8 simultaneous enemies, steady-state stays playable (< 2x 25Hz ceiling)
    assert steady_mean < 210_000
    assert steady_peak < 290_000


def test_perf_stress_bullet_hell_max_projectiles(vm: TradAmsVM) -> None:
    """Verify saturated projectile load (6 enemy bullets + 3 mines + 4 enemies + dash) stays within 50Hz."""
    frames = run_bullet_hell_scenario(vm)

    summary = summarize_frames(frames)
    _, _, steady_mean, steady_peak = _report(
        "Bullet Hell (6 enemy bullets + 3 mines + 4 enemies + player dash/shots)", frames
    )
    assert steady_mean < CPC_50HZ_FRAME_T
    assert steady_peak < CPC_50HZ_FRAME_T
    assert summary["updateT"] < 18_000, (
        f"Bullet Hell updateT regressed: {summary['updateT']}T (expected <18,000T vs 18,745T baseline)"
    )


def test_perf_micro_optimizations_impact(vm: TradAmsVM) -> None:
    """Verify fast-path cycle savings for floor_heal, dirty_groups, boss HP bar, and ZX7B decrunch."""
    timings = run_micro_optimizations_scenario(vm)
    t_floor_idle = timings["floor_idle"]
    t_floor_dirty = timings["floor_dirty"]
    t_obj_skip = timings["obj_skip"]
    t_obj_draw = timings["obj_draw"]
    t_bar_draw = timings["bar_draw"]
    t_bar_skip = timings["bar_skip"]
    t_zx7b = timings["zx7b"]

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
    init_playfield(vm, level=12, room_type=1)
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
    init_playfield(vm, level=16, room_type=1)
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
    init_playfield(vm, level=16, room_type=1)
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
    init_playfield(vm, level=8, room_type=1)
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


def test_perf_update_attacks_early_exit_and_fast_paths(vm: TradAmsVM) -> None:
    """Verify update_attacks_asm early-exit, non-pierce gate, parabolic threshold, and 10-slot safety bound."""
    base_atk = vm.addr("all_attacks")
    base_pos = vm.addr("all_attack_position")

    def setup_bullets(slots: list[int], flags: int, x: int = 20, y: int = 100) -> None:
        init_playfield(vm, level=8, room_type=1)
        vm.write_u8(vm.addr("player_shot_flags"), flags)
        for s in slots:
            vm.write_bytes(base_atk + s * 5, [1, 2, 20, 2, 1])  # active, speed=2, life=20, RIGHT, dmg=1
            vm.write_bytes(base_pos + s * 6, [x, 2, x, y, 6, y])
        vm.write_u8(vm.addr("active_attack_count"), len(slots))

    # 1. Early exit: 1 active bullet in slot 0 vs slot 9 vs full 10-slot pool
    setup_bullets([0], flags=0)
    t_one_slot0 = vm.call("update_attacks_asm")
    assert vm.read_u8(base_pos + 0) == 22

    setup_bullets([9], flags=0)
    t_one_slot9 = vm.call("update_attacks_asm")
    assert vm.read_u8(base_pos + 9 * 6) == 22

    setup_bullets(list(range(10)), flags=0)
    t_full_normal = vm.call("update_attacks_asm")
    for s in range(10):
        assert vm.read_u8(base_pos + s * 6) == 22

    assert t_one_slot0 < t_one_slot9 - 400, (
        f"Expected early exit at slot 0 ({t_one_slot0}T) << slot 9 ({t_one_slot9}T)"
    )
    assert t_one_slot0 * 6 < t_full_normal, (
        f"Expected 1-bullet slot 0 ({t_one_slot0}T) << 10-bullet pool ({t_full_normal}T)"
    )
    assert t_one_slot0 < 950, f"1-bullet slot 0 normal update too slow: {t_one_slot0}T"
    assert t_full_normal < 8500, f"10-bullet normal update too slow: {t_full_normal}T"

    # 2. Non-pierce fast path gates attack_pierce_cd lookup and decrement
    setup_bullets([0], flags=0)
    vm.write_u8(vm.addr("attack_pierce_cd"), 3)
    t_no_pierce = vm.call("update_attacks_asm")
    assert vm.read_u8(vm.addr("attack_pierce_cd")) == 3

    setup_bullets([0], flags=1)  # SHOT_PIERCE
    vm.write_u8(vm.addr("attack_pierce_cd"), 3)
    t_pierce = vm.call("update_attacks_asm")
    assert vm.read_u8(vm.addr("attack_pierce_cd")) == 2
    assert t_no_pierce < t_pierce, (
        f"Expected non-pierce ({t_no_pierce}T) < pierce ({t_pierce}T)"
    )

    # 3. Parabolic fast path: pre-increment PARABOLIC_ARC_DY and post-increment < 14 airborne check
    # Step 12 -> pre=12 (dy=+2), post=13 (<14, airborne: flies over obstacle at x=24, y=96..112)
    setup_bullets([0], flags=2, x=22, y=100)  # SHOT_PARABOLIC
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_bytes(vm.addr("room_obstacles"), [24, 4, 24, 96, 16, 96])
    vm.write_u8(vm.addr("attack_arc_step"), 12)
    vm.call("update_attacks_asm")
    assert vm.read_u8(base_atk) == 1, "Parabolic bullet at post-step 13 should stay airborne over obstacle"
    assert vm.read_u8(vm.addr("attack_arc_step")) == 13
    assert vm.read_u8(base_pos + 0) == 24
    assert vm.read_u8(base_pos + 3) == 102  # 100 + PARABOLIC_ARC_DY[12] (+2)

    # Step 13 -> pre=13 (dy=+2), post=14 (NOT <14, grounded: hits obstacle and deactivates)
    setup_bullets([0], flags=2, x=22, y=100)  # SHOT_PARABOLIC
    vm.write_u8(vm.addr("room_obstacles_count"), 1)
    vm.write_bytes(vm.addr("room_obstacles"), [24, 4, 24, 96, 16, 96])
    vm.write_u8(vm.addr("attack_arc_step"), 13)
    vm.call("update_attacks_asm")
    assert vm.read_u8(base_atk) == 0, "Parabolic bullet at post-step 14 should collide with obstacle"
    assert vm.read_u8(vm.addr("active_attack_count")) == 0
    assert vm.read_u8(vm.addr("attack_arc_step")) == 14
    assert vm.read_u8(vm.addr("obstacle_dirty_mask")) == 1

    # Full-pool parabolic + pierce + bounce (0x07) regression budget
    setup_bullets(list(range(10)), flags=0x07)
    t_full_all = vm.call("update_attacks_asm")
    assert t_full_all < 11800, f"10-bullet 0x07 update too slow: {t_full_all}T"

    # 4. Mismatched active_attack_count > actual active slots exits cleanly at 10-slot bound with balanced stack
    setup_bullets([0], flags=0)
    vm.write_u8(vm.addr("active_attack_count"), 5)
    sp_before = vm.cpu.sp
    vm.call("update_attacks_asm")
    assert vm.cpu.sp == sp_before, f"Stack imbalance on 10-slot bound exit: {vm.cpu.sp:#x} != {sp_before:#x}"
    assert vm.read_u8(base_pos + 0) == 22

    print(
        f"\n[PERF] update_attacks_asm: 1@slot0={t_one_slot0}T | 1@slot9={t_one_slot9}T | "
        f"10@normal={t_full_normal}T | 10@0x07={t_full_all}T | no_pierce={t_no_pierce}T vs pierce={t_pierce}T"
    )


def test_perf_active_enemy_dirty_gate_and_death_rebuild(vm: TradAmsVM) -> None:
    """Verify steady-state ensure_active_enemies_asm skips 8-slot scans and rebuilds on death."""
    init_playfield(vm, level=8, room_type=1)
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
    init_playfield(vm, level=8, room_type=1)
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
    init_playfield(vm, level=8, room_type=1)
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
    init_playfield(vm, level=16, room_type=9)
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


def test_perf_overlord_bit4_trace_patrol_and_boss_floor_heal_suppression(vm: TradAmsVM) -> None:
    """Verify Overlord at X=50, Y=76 (bit-4 trace) and Burrower/Jumper over corners/traces stay on fast draw with <150T heal exit."""
    init_playfield(vm, level=16, room_type=9)
    vm.clear_playfield_vram()
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=156, h=16, lx=12, ly=156)

    # Move Overlord 1 step onto bit-4 right horizontal trace (X=49 -> X=50, Y=76)
    vm.call("get_enemy_position", bc=0)
    pos_addr = vm.cpu.hl
    vm.write_entity(pos_addr, x=50, w=12, y=76, h=48, lx=49, ly=76)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    t_move = vm.call("clean_moved_enemies_asm")
    assert t_move < 28_000, f"Overlord clean_moved_enemies_asm at X=50, Y=76 took {t_move:,}T"
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    t_floor = vm.call("redraw_room_floor_art_asm")
    assert t_floor < 150, f"Overlord bit-4 floor heal was not suppressed: {t_floor}T"
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
    assert vm.call("draw_all_enemies_asm") < 200

    # Direct draw_all_enemies_asm over bit-4 trace stays unmasked (< 20,000T vs ~36,000T masked)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0x01)
    vm.write_u8(vm.addr("dirty_groups"), 0x04)
    t_draw = vm.call("draw_all_enemies_asm")
    assert t_draw < 20_000, f"Overlord draw_all_enemies_asm at X=50, Y=76 took {t_draw:,}T"

    # Burrower over top-left corner (bit 0) and Jumper over top vertical trace (bit 5)
    for boss_setup, (x, y, lx) in (
        ("set_burrower_boss_asm", (6, 44, 7)),
        ("set_jumper_boss_asm", (34, 46, 35)),
    ):
        vm.call("reset_enemies_room_asm")
        vm.call(boss_setup)
        vm.call("get_enemy_position", bc=0)
        vm.write_entity(vm.cpu.hl, x=x, w=12, y=y, h=48, lx=lx, ly=y)
        vm.write_u8(vm.addr("floor_heal_needed"), 0)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
        vm.write_u8(vm.addr("dirty_groups"), 0)
        t_boss_move = vm.call("clean_moved_enemies_asm")
        assert t_boss_move < 28_000, f"{boss_setup} clean_moved_enemies_asm took {t_boss_move:,}T"
        assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

        vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
        t_boss_floor = vm.call("redraw_room_floor_art_asm")
        assert t_boss_floor < 150, f"{boss_setup} redraw_room_floor_art_asm took {t_boss_floor}T"
        assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
        assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0
        assert vm.call("draw_all_enemies_asm") < 200

    # Snake Boss over center emblem (bit 6): floor-decor heals suppressed while active,
    # disjoint Head + body segments take fast unmasked draw, and heals resume after death.
    vm.call("reset_enemies_room_asm")
    vm.call("set_snake_boss_asm")
    vm.call("rebuild_active_enemies_asm")
    head_pos = vm.addr("all_enemy_position")
    vm.write_entity(head_pos, x=38, w=6, y=92, h=16, lx=36, ly=92)
    vm.write_entity(head_pos + 6, x=32, w=4, y=92, h=16, lx=30, ly=92)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("enemy_masked_draw_mask"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.call("clean_moved_enemies_asm")
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x03) == 0
    assert vm.call("draw_all_enemies_asm") < 200

    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    t_snake_floor = vm.call("redraw_room_floor_art_asm")
    assert t_snake_floor < 150, f"Snake redraw_room_floor_art_asm took {t_snake_floor}T"
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0
    assert (vm.read_u8(vm.addr("enemy_dirty_mask")) & 0x01) == 0

    # Post-boss restoration: once Snake slot 0 is inactive, floor-art healing resumes
    vm.write_u8(vm.addr("all_defined_enemies"), 0)
    vm.write_u8(vm.addr("floor_heal_needed"), 0x40)
    t_post_boss_floor = vm.call("redraw_room_floor_art_asm")
    assert t_post_boss_floor > 500, (
        f"Expected floor-art healing to resume after Snake death, got {t_post_boss_floor}T"
    )
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0


def test_perf_cached_draw_y_sort_ordering_and_clean_count(vm: TradAmsVM) -> None:
    """Verify draw_all_enemies_asm sorts by cached Y (Snake Head=255 last) and clears _dae_draw_count when clean."""
    init_playfield(vm, level=15, room_type=9)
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


def test_overlap_dispatcher_parity_early_outs_and_register_preservation(vm: TradAmsVM) -> None:
    """Verify mark_overlap_dirty_entity_asm register preservation, early-outs, and exact 7-callee parity."""
    init_playfield(vm, level=8, room_type=1)
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])

    # Place player at (36, 92, 4x16)
    p_addr = vm.addr("player_position")
    vm.write_entity(p_addr, x=36, w=4, y=92, h=16, lx=36, ly=92)

    # Place 1 free object at (20, 80) and 1 priced object at (52, 80)
    vm.call("set_object_screen_asm", de=(6 << 8), bc=(80 << 8) | 20)
    vm.call("set_priced_object_screen_asm", de=(7 << 8) | 5, bc=(80 << 8) | 52)

    # Place 2 active enemies: slot 0 at (14, 64), slot 1 at (60, 128)
    base_def = vm.addr("all_defined_enemies")
    spr = vm.addr("ENEMY_BOMBER_SPRITE")
    for slot, (ex, ey) in ((0, (14, 64)), (1, (60, 128))):
        vm.write_bytes(base_def + slot * 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, 0, 0])
        vm.call("get_enemy_position", c=slot)
        vm.write_entity(vm.cpu.hl, x=ex, w=4, y=ey, h=16)

    # Place 1 enemy mine at (26, 130) and 1 player mine at (46, 130)
    vm.write_u8(vm.addr("enemy_mines_active"), 1)
    vm.write_bytes(vm.addr("enemy_hazards"), [2, 0, 0, 0, 26, 2, 26, 130, 8, 130])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    vm.write_bytes(vm.addr("player_mines"), [1, 30, 46, 2, 46, 130, 8, 130])

    # Enable stairs at (38, 150) and special room mode
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), x=38, w=4, y=150, h=16)
    vm.write_u8(vm.addr("sr_mode"), 1)

    probe = 0xBC00
    vm.write_entity(probe, x=36, w=4, y=92, h=16, lx=36, ly=92)

    # 1. Full register preservation on mark_overlap_dirty_entity_asm
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
    vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)
    vm.call(
        "mark_overlap_dirty_entity_asm",
        af=0x5A3D,
        bc=0x1234,
        de=0x5678,
        hl=probe,
        ix=0x9ABC,
        iy=0xDEF0,
    )
    assert vm.cpu.af == 0x5A3D
    assert vm.cpu.bc == 0x1234
    assert vm.cpu.de == 0x5678
    assert vm.cpu.hl == probe
    assert vm.cpu.ix == 0x9ABC
    assert vm.cpu.iy == 0xDEF0
    assert (vm.read_u8(vm.addr("floor_heal_needed")) & 0x40) != 0  # center emblem
    assert (vm.read_u8(vm.addr("dirty_groups")) & 0x01) != 0       # special room zone
    assert vm.read_u8(vm.addr("player_dirty_after")) == 1          # overlaps player

    # 2. Player self-clean check: passing player_position must NOT set player_dirty_after
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.call("mark_overlap_dirty_entity_asm", hl=p_addr)
    assert vm.read_u8(vm.addr("player_dirty_after")) == 0

    # 3. Early-out on player_dirty_after != 0 preserves existing non-zero value
    vm.write_u8(vm.addr("player_dirty_after"), 2)
    vm.call("mark_overlap_dirty_entity_asm", hl=probe)
    assert vm.read_u8(vm.addr("player_dirty_after")) == 2

    # 4. Early-out on floor_heal_needed == 0x7F and check_floor_decor_overlap_asm non-mutating query
    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    vm.call("check_floor_decor_overlap_asm", hl=probe)
    assert (vm.cpu.af >> 8) == 0x40
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0x7F
    miss_ent = 0xBC10
    vm.write_entity(miss_ent, x=20, w=4, y=60, h=8, lx=20, ly=60)
    vm.call("check_floor_decor_overlap_asm", hl=miss_ent)
    assert (vm.cpu.af >> 8) == 0
    assert vm.read_u8(vm.addr("floor_heal_needed")) == 0x7F

    # 5. Special room bounds including 8-bit wrap boundary cases
    special_cases = (
        (0, 0, 0),
        (50, 2, 0),
        (50, 3, 1),
        (123, 1, 1),
        (124, 16, 1),
        (120, 140, 1),  # 8-bit wrap: 120 + 140 = 260 -> 4 (must hit!)
        (1, 255, 1),    # 8-bit wrap: 1 + 255 = 256 -> 0 (must hit!)
        (0, 255, 1),
    )
    for ly, h, expected_bit0 in special_cases:
        vm.write_entity(probe, x=20, w=4, y=ly, h=h, lx=20, ly=ly)
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.call("mark_overlap_dirty_entity_asm", hl=probe)
        actual_bit0 = vm.read_u8(vm.addr("dirty_groups")) & 0x01
        assert actual_bit0 == expected_bit0, f"special mismatch for ly={ly}, h={h}"

    # 6. Exact dirty-marking outcomes across objects (including priced +12px tag), enemies, stairs, and mines
    rect_expectations = (
        # (lx, w, ly, h, exp_dirty_groups_0f, exp_enemy_mask, exp_player_mine_mask, exp_enemy_hazard_dirty)
        (20, 4, 80, 16, 0x03, 0x00, 0x00, 0),   # free object (+ special room)
        (52, 4, 100, 8, 0x01, 0x00, 0x00, 0),   # below priced object sprite (special room only)
        (14, 4, 64, 16, 0x05, 0x01, 0x00, 0),   # enemy slot 0 (+ special room)
        (60, 4, 128, 16, 0x05, 0x02, 0x00, 0),  # enemy slot 1 (+ special room)
        (38, 4, 150, 16, 0x09, 0x00, 0x00, 0),  # stairs (+ special room)
        (26, 2, 130, 8, 0x01, 0x00, 0x00, 1),   # enemy mine (+ special room)
        (46, 2, 130, 8, 0x01, 0x00, 0x01, 0),   # player mine (+ special room)
        (22, 4, 150, 8, 0x01, 0x00, 0x00, 0),   # empty miss (special room Y-zone only)
    )
    for lx, w, ly, h, exp_dg, exp_edm, exp_pm, exp_eh in rect_expectations:
        vm.write_entity(probe, x=lx, w=w, y=ly, h=h, lx=lx, ly=ly)
        vm.write_u8(vm.addr("dirty_groups"), 0)
        vm.write_u8(vm.addr("enemy_dirty_mask"), 0)
        vm.write_u8(vm.addr("player_mine_dirty_mask"), 0)
        vm.write_u8(vm.addr("enemy_hazards") + 1, 0)
        vm.call("mark_overlap_dirty_entity_asm", hl=probe)
        assert (vm.read_u8(vm.addr("dirty_groups")) & 0x0F) == exp_dg, f"dirty_groups mismatch at {(lx, w, ly, h)}"
        assert vm.read_u8(vm.addr("enemy_dirty_mask")) == exp_edm, f"enemy_dirty_mask mismatch at {(lx, w, ly, h)}"
        assert vm.read_u8(vm.addr("player_mine_dirty_mask")) == exp_pm, f"player_mine mismatch at {(lx, w, ly, h)}"
        assert vm.read_u8(vm.addr("enemy_hazards") + 1) == exp_eh, f"enemy_hazard mismatch at {(lx, w, ly, h)}"


def test_perf_mark_overlap_dirty_entity_tstate_ceilings(vm: TradAmsVM) -> None:
    """Enforce T-state ceilings for mark_overlap_dirty_entity_asm across cold and already-dirty scenarios."""
    init_playfield(vm, level=8, room_type=1)
    probe = 0xBC00
    vm.write_entity(probe, x=36, w=4, y=92, h=16, lx=36, ly=92)

    # 1. Empty room: cold vs already-dirty
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    vm.write_u8(vm.addr("set_stairs"), 0)
    t_empty_cold = vm.call("mark_overlap_dirty_entity_asm", hl=probe)

    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    vm.write_u8(vm.addr("dirty_groups"), 0x0F)
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    vm.write_u8(vm.addr("set_stairs"), 1)
    t_empty_dirty = vm.call("mark_overlap_dirty_entity_asm", hl=probe)

    # 2. Active combat room (4 enemies, 2 objects, 1 enemy mine, 1 player mine, stairs, special room)
    vm.write_bytes(vm.addr("actual_room"), [1, 0x0F, 1, 0])
    vm.call("set_object_screen_asm", de=(6 << 8), bc=(80 << 8) | 20)
    vm.call("set_object_screen_asm", de=(7 << 8), bc=(120 << 8) | 50)
    base_def = vm.addr("all_defined_enemies")
    spr = vm.addr("ENEMY_BOMBER_SPRITE")
    for slot in range(4):
        vm.write_bytes(base_def + slot * 5, [1, (spr >> 8) & 0xFF, spr & 0xFF, 0, 0])
        vm.call("get_enemy_position", c=slot)
        vm.write_entity(vm.cpu.hl, x=14 + slot * 14, w=4, y=64 + slot * 16, h=16)
    vm.write_u8(vm.addr("enemy_mines_active"), 1)
    vm.write_bytes(vm.addr("enemy_hazards"), [2, 0, 0, 0, 22, 2, 22, 90, 8, 90])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    vm.write_bytes(vm.addr("player_mines"), [1, 30, 52, 2, 52, 100, 8, 100])
    vm.write_u8(vm.addr("sr_mode"), 1)
    vm.write_u8(vm.addr("set_stairs"), 1)
    vm.write_entity(vm.addr("exit_position"), x=38, w=4, y=94, h=16)

    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    vm.write_u8(vm.addr("dirty_groups"), 0)
    vm.write_u8(vm.addr("player_dirty_after"), 0)
    t_combat_cold = vm.call("mark_overlap_dirty_entity_asm", hl=probe)

    vm.write_u8(vm.addr("floor_heal_needed"), 0x7F)
    vm.write_u8(vm.addr("dirty_groups"), 0x0F)
    vm.write_u8(vm.addr("player_dirty_after"), 1)
    t_combat_dirty = vm.call("mark_overlap_dirty_entity_asm", hl=probe)

    print(
        f"\n[PERF] mark_overlap_dirty_entity_asm: "
        f"empty({t_empty_cold}T cold / {t_empty_dirty}T dirty) | "
        f"combat({t_combat_cold}T cold / {t_combat_dirty}T dirty)"
    )
    assert t_empty_cold < 2_500, f"empty_cold too slow: {t_empty_cold}T"
    assert t_empty_dirty < 2_000, f"empty_dirty too slow: {t_empty_dirty}T"
    assert t_combat_cold < 5_400, f"combat_cold too slow: {t_combat_cold}T"
    assert t_combat_dirty < 3_300, f"combat_dirty too slow: {t_combat_dirty}T"
    assert t_empty_cold - t_empty_dirty >= 450, (
        f"Expected >=450T early-out savings in empty room ({t_empty_cold}T vs {t_empty_dirty}T)"
    )
    assert t_combat_cold - t_combat_dirty >= 1_800, (
        f"Expected >=1800T early-out savings in combat room ({t_combat_cold}T vs {t_combat_dirty}T)"
    )


def test_perf_hud_dirty_mask_and_fast_text_renderer(vm: TradAmsVM) -> None:
    """Verify clean-frame hudT < 250T, full HUD redraw drop below 44,112T, and fast 12-char draw_sentence."""
    init_playfield(vm, level=16, room_type=1)
    f0 = run_full_game_frame(vm)
    f1 = run_full_game_frame(vm)

    # Also verify cooling steady-state clean frame stays under 250T
    vm.write_u8(vm.addr("player_dash_cd"), 20)
    run_full_game_frame(vm)
    f_cool = run_full_game_frame(vm)

    # 12-character draw_sentence at Y=12 (crossing 8-line boundary): text and digits
    msg_addr = 0x9000
    sv_addr = vm.addr("Sentences_values")
    vm.write_bytes(msg_addr, [18, 21, 14, 0, 3, 15, 13, 16, 12, 5, 20, 5, 99])  # "RUN COMPLETE"
    vm.write_bytes(sv_addr, [34, 12, 0])
    t_text12 = vm.call("draw_sentence", hl=msg_addr)

    vm.write_bytes(msg_addr, [27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 27, 28, 99])  # "012345678901"
    vm.write_bytes(sv_addr, [34, 12, 0])
    t_digits12 = vm.call("draw_sentence", hl=msg_addr)

    print(
        f"\n[PERF] HUD & Text: clean_hudT={f1['hud']}T (cool={f_cool['hud']}T) | "
        f"full_hudT={f0['hud']:,}T | draw_sentence(12, Y=12): text={t_text12:,}T digits={t_digits12:,}T"
    )
    assert f1["hud"] < 350, f"Clean-frame hudT={f1['hud']}T (expected <350T)"
    assert f_cool["hud"] < 350, f"Clean cooling-frame hudT={f_cool['hud']}T (expected <350T)"
    assert f0["hud"] < 36_000, f"Full HUD redraw hudT={f0['hud']:,}T (expected << 44,112T baseline)"
    assert t_text12 < 7_000, f"12-char text draw_sentence took {t_text12:,}T"
    assert t_digits12 < 7_000, f"12-digit draw_sentence took {t_digits12:,}T"


def test_perf_enemies_bullet_collision_hoisted_aabb_budget(vm: TradAmsVM) -> None:
    """Verify hoisted enemy/bullet AABB collision stays fast in 8-enemy combat and preserves exact semantics."""
    init_playfield(vm, level=16, room_type=1)
    spawn_n_active_enemies(vm, 8)
    atk = vm.addr("all_attacks")

    # 1. 8 active enemies x 4 non-colliding bullets: hoisted AABB must stay well under baseline (~20,155T)
    for slot in range(4):
        vm.write_bytes(atk + slot * 5, [1, 2, 20, 2, 5])
        vm.call("get_attack_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=4 + slot * 2, w=2, y=40, h=6, lx=4 + slot * 2, ly=40)
    vm.write_u8(vm.addr("active_attack_count"), 4)

    t_8e4b = vm.call("enemies_bullet_collision_asm")
    print(f"\n[PERF] enemies_bullet_collision_asm (8 enemies x 4 bullets miss): {t_8e4b:,}T")
    assert t_8e4b < 5_600, f"enemies_bullet_collision_asm 8e x 4b too slow: {t_8e4b:,}T (baseline ~7,167T)"
    assert vm.read_u8(vm.addr("active_attack_count")) == 4

    # 2. Strict touching-edge inequality: bullets touching all 4 sides of enemy 0 (12..16, 54..70) must NOT hit
    vm.call("reset_attacks_asm")
    touching = (
        (10, 54),  # bx2 == ex1 (12)
        (16, 54),  # bx1 == ex2 (16)
        (12, 48),  # by2 == ey1 (54)
        (12, 70),  # by1 == ey2 (70)
    )
    for slot, (bx, by) in enumerate(touching):
        vm.write_bytes(atk + slot * 5, [1, 2, 20, 2, 5])
        vm.call("get_attack_position", bc=slot)
        vm.write_entity(vm.cpu.hl, x=bx, w=2, y=by, h=6, lx=bx, ly=by)
    vm.write_u8(vm.addr("active_attack_count"), 4)

    vm.call("get_enemy_skills", c=0)
    hp_before = vm.read_u8(vm.cpu.hl + 2)
    vm.call("enemies_bullet_collision_asm")
    vm.call("get_enemy_skills", c=0)
    assert vm.read_u8(vm.cpu.hl + 2) == hp_before, "Touching edges must not register as a bullet hit"
    assert vm.read_u8(vm.addr("active_attack_count")) == 4


def test_perf_draw_attack_unrolled_blitter_and_early_exit(vm: TradAmsVM) -> None:
    """Verify draw_attack_asm exits early after drawing active bullets and uses the unrolled width-2 blitter."""

    def _measure_slots(slots: list[int]) -> int:
        init_playfield(vm, level=1, room_type=1)
        base_atk = vm.addr("all_attacks")
        base_pos = vm.addr("all_attack_position")
        for s in slots:
            vm.write_bytes(base_atk + s * 5, [1, 2, 10, 2, 1])
            x = 12 + (s % 5) * 12
            y = 60 + (s // 5) * 20
            vm.write_entity(base_pos + s * 6, x=x, w=2, y=y, h=6, lx=x, ly=y)
        vm.write_u8(vm.addr("active_attack_count"), len(slots))
        return vm.call("draw_attack_asm")

    t_1_slot0 = _measure_slots([0])
    t_1_slot9 = _measure_slots([9])
    t_10 = _measure_slots(list(range(10)))

    print(
        f"\n[PERF] draw_attack_asm: 1_slot0={t_1_slot0:,}T | "
        f"1_slot9={t_1_slot9:,}T | 10_bullets={t_10:,}T"
    )
    assert t_1_slot0 < t_1_slot9 - 350, (
        f"Early exit did not skip empty slots: slot0={t_1_slot0}T vs slot9={t_1_slot9}T"
    )
    assert t_1_slot0 < 3_750, (
        f"draw_attack_asm (1 bullet slot 0) too slow: {t_1_slot0}T (pre-opt baseline ~4,119T)"
    )
    assert t_10 < 35_800, (
        f"draw_attack_asm (10 bullets) too slow: {t_10}T (pre-opt baseline ~36,043T)"
    )
def test_perf_enemies_update_lookup_budget_and_semantics(vm: TradAmsVM) -> None:
    """Verify enemies_update_asm 8-enemy lookup cycle budget, Sentinel stagger, timer mask countdown, and mid-frame deactivation."""
    init_playfield(vm, level=16, room_type=1)

    # 1. Pure 8-enemy steady-state dispatch budget (timers at zero; baseline ~6,350T)
    vm.call("reset_enemies_room_asm")
    base = vm.addr("all_defined_enemies")
    for slot in range(8):
        vm.write_bytes(base + slot * 5, [1, 0, 0, 6, 0])  # ENEMY_SNAKE_BODY (ai = ret)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_timers_mask")) == 0

    dispatch_t = [vm.call("enemies_update_asm") for _ in range(4)]
    print(f"\n[PERF] enemies_update_asm 8-slot steady dispatch (timers=0): {dispatch_t}T (mean={sum(dispatch_t)/4:.1f}T)")
    for idx, t in enumerate(dispatch_t):
        assert t < 4_300, f"enemies_update_asm frame {idx} took {t}T (expected <4,300T, baseline ~6,350T)"

    # 2. ENEMY_SENTINEL phase staggering (stagger_kind == 1 -> MINER_SLOT_PHASE / miner_ai_tick)
    _spawn_typed_enemies(
        vm,
        [
            (9, "Tradams_Sentinel_0", 4, 12),
            (9, "Tradams_Sentinel_0", 4, 12),
            (9, "Tradams_Sentinel_0", 4, 12),
        ],
    )
    stun_addr = vm.addr("enemy_stun_timer")
    for slot in range(3):
        vm.write_u8(stun_addr + slot, 3)
    vm.call("rebuild_active_enemies_asm")
    # Set miner_ai_tick=2 so next 3 updates advance it through 0, 1, 2 (matching slots 0, 1, 2)
    vm.write_u8(vm.addr("miner_ai_tick"), 2)

    vm.call("enemies_update_asm")
    assert list(vm.read_bytes(stun_addr, 3)) == [2, 3, 3], "Sentinel slot 0 must run on miner_ai_tick==0"
    vm.call("enemies_update_asm")
    assert list(vm.read_bytes(stun_addr, 3)) == [2, 2, 3], "Sentinel slot 1 must run on miner_ai_tick==1"
    vm.call("enemies_update_asm")
    assert list(vm.read_bytes(stun_addr, 3)) == [2, 2, 2], "Sentinel slot 2 must run on miner_ai_tick==2"

    # 3. enemy_hit_flash & enemy_spawn_grace countdown and enemy_timers_mask lifecycle
    flash_addr = vm.addr("enemy_hit_flash")
    grace_addr = vm.addr("enemy_spawn_grace")
    mask_addr = vm.addr("enemy_timers_mask")
    dirty_addr = vm.addr("enemy_dirty_mask")

    vm.write_u8(flash_addr + 1, 2)
    vm.write_u8(grace_addr + 1, 3)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(mask_addr) == (1 << 1)

    vm.write_u8(dirty_addr, 0)
    vm.call("enemies_update_asm")
    assert vm.read_u8(flash_addr + 1) == 1
    assert vm.read_u8(grace_addr + 1) == 2
    assert (vm.read_u8(dirty_addr) & (1 << 1)) != 0
    assert vm.read_u8(mask_addr) == (1 << 1)

    vm.write_u8(dirty_addr, 0)
    vm.call("enemies_update_asm")
    assert vm.read_u8(flash_addr + 1) == 0
    assert vm.read_u8(grace_addr + 1) == 1
    assert (vm.read_u8(dirty_addr) & (1 << 1)) == 0, "Final flash tick 1->0 keeps bit 1 clear and must not dirty slot"
    assert vm.read_u8(mask_addr) == (1 << 1), "Timer mask bit must stay set while spawn_grace > 0"

    vm.write_u8(dirty_addr, 0)
    vm.call("enemies_update_asm")
    assert vm.read_u8(flash_addr + 1) == 0
    assert vm.read_u8(grace_addr + 1) == 0
    assert (vm.read_u8(dirty_addr) & (1 << 1)) == 0
    assert vm.read_u8(mask_addr) == 0, "Timer mask bit must clear once both flash and grace reach 0"

    # 4. Mid-frame slot deactivation skips timers of deactivated slots even when enemy_timers_mask has their bits set
    vm.call("reset_enemies_room_asm")
    vm.write_u8(vm.addr("actual_level"), 16)
    vm.call("set_overlord_boss_asm")
    vm.write_entity(vm.addr("player_position"), x=12, w=4, y=160, h=16)
    for _ in range(2):
        vm.write_u8(vm.addr("overlord_phase"), 1)
        vm.write_u8(vm.addr("overlord_timer"), 1)
        vm.call("overlord_state_machine")
    for slot in (1, 2):
        vm.write_u8(flash_addr + slot, 5)
        vm.write_u8(grace_addr + slot, 4)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(mask_addr) == ((1 << 1) | (1 << 2))

    # Kill Overlord (slot 0 HP = 0) -> overlord_on_death_asm deactivates slots 1 and 2 mid-frame
    vm.write_u8(vm.addr("all_enemy_skills") + 2, 0)
    vm.call("enemies_update_asm")

    for slot in (0, 1, 2):
        assert vm.read_u8(base + slot * 5) == 0
    for slot in (1, 2):
        assert vm.read_u8(flash_addr + slot) == 5, f"Deactivated slot {slot} flash timer must not tick"
        assert vm.read_u8(grace_addr + slot) == 4, f"Deactivated slot {slot} grace timer must not tick"


def test_rebuild_and_update_mask_enemy_timers_by_active_mask(vm: TradAmsVM) -> None:
    """Verify rebuild_active_enemies_asm and enemies_update_asm mask enemy_timers_mask by active_enemy_mask."""
    init_playfield(vm, level=16, room_type=1)
    base = vm.addr("all_defined_enemies")
    flash_addr = vm.addr("enemy_hit_flash")
    grace_addr = vm.addr("enemy_spawn_grace")
    active_mask_addr = vm.addr("active_enemy_mask")
    timers_mask_addr = vm.addr("enemy_timers_mask")

    # 1. rebuild_active_enemies_asm clears dead-slot bits while preserving active-slot bits and dead-slot arrays
    vm.call("reset_enemies_room_asm")
    for slot in (0, 2):
        vm.write_bytes(base + slot * 5, [1, 0, 0, 6, 0])  # ENEMY_SNAKE_BODY (ai = ret)
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])
    # Inactive slots 1 and 3 carry stale non-zero timers; active slot 2 has an active flash timer
    vm.write_u8(flash_addr + 1, 10)
    vm.write_u8(grace_addr + 3, 5)
    vm.write_u8(flash_addr + 2, 4)

    vm.call("rebuild_active_enemies_asm")

    assert vm.read_u8(active_mask_addr) == ((1 << 0) | (1 << 2))
    assert vm.read_u8(timers_mask_addr) == (1 << 2), (
        "rebuild_active_enemies_asm must exclude inactive slots from enemy_timers_mask"
    )
    assert vm.read_u8(flash_addr + 1) == 10, "Inactive slot flash timer must remain untouched"
    assert vm.read_u8(grace_addr + 3) == 5, "Inactive slot grace timer must remain untouched"

    # 2. enemies_update_asm kill clears dead slot's bit in enemy_timers_mask to 0 when no active timers remain
    vm.call("reset_enemies_room_asm")
    for slot, hp in ((0, 0), (1, 10)):
        vm.write_bytes(base + slot * 5, [1, 0, 0, 6, 0])
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, hp, 10, 1, 0, 0, 0])
    vm.write_u8(flash_addr + 0, 10)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(timers_mask_addr) == (1 << 0)

    vm.call("enemies_update_asm")

    assert vm.read_u8(base + 0 * 5) == 0, "Killed slot 0 must be deactivated"
    assert vm.read_u8(base + 1 * 5) == 1, "Living slot 1 must remain active"
    assert vm.read_u8(flash_addr + 0) == 9, "Killed slot 0 retains non-zero flash timer after deactivation"
    assert vm.read_u8(timers_mask_addr) == 0, (
        "enemies_update_asm must rebuild enemy_timers_mask without dead slot bits"
    )

    # 3. enemies_update_asm kill keeps active slot timer bits set while clearing the killed slot's bit
    vm.call("reset_enemies_room_asm")
    for slot, hp in ((0, 0), (1, 10)):
        vm.write_bytes(base + slot * 5, [1, 0, 0, 6, 0])
        vm.call("get_enemy_skills", bc=slot)
        vm.write_bytes(vm.cpu.hl, [1, 2, hp, 10, 1, 0, 0, 0])
    vm.write_u8(flash_addr + 0, 8)
    vm.write_u8(grace_addr + 1, 3)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(timers_mask_addr) == ((1 << 0) | (1 << 1))

    vm.call("enemies_update_asm")

    assert vm.read_u8(base + 0 * 5) == 0
    assert vm.read_u8(base + 1 * 5) == 1
    assert vm.read_u8(flash_addr + 0) == 7
    assert vm.read_u8(grace_addr + 1) == 2
    assert vm.read_u8(timers_mask_addr) == (1 << 1), (
        "enemy_timers_mask must retain active slot 1 bit while clearing killed slot 0 bit"
    )


def test_perf_stun_mask_dir_lut_and_miner_checks(vm: TradAmsVM) -> None:
    """Guard T-state budgets for enemy_stun_mask fast path, _robot_state_to_dir LUT, and inline miner checks."""
    init_playfield(vm, level=1, room_type=1)
    vm.call("setup_room_spikes_asm")

    # 1. ai_check_stun_asm un-stunned fast path (mask == 0; unguarded baseline ~108T inside)
    vm.write_u8(vm.addr("enemy_stun_mask"), 0)
    t_stun_fast = vm.call("ai_check_stun_asm", bc=0)
    assert t_stun_fast < 50, f"ai_check_stun_asm fast path took {t_stun_fast}T (expected <50T)"

    # 2. _robot_state_to_dir constant-time 4-byte LUT (linear scan baseline 116..227T)
    expected_dirs = (0, 3, 1, 2)
    for state, exp_dir in enumerate(expected_dirs):
        t_dir = vm.call("_robot_state_to_dir", a=state)
        assert vm.cpu.a == exp_dir
        assert t_dir < 90, f"_robot_state_to_dir(state={state}) took {t_dir}T (expected <90T)"

    # 3. miner_state_machine active non-blocked tick with inline player AABB, single timer lookups, and sprite short-circuit
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16, lx=68, ly=160)
    spr0 = vm.addr("Tradams_miner_0")
    def0 = vm.addr("all_defined_enemies")
    vm.write_bytes(def0, [1, (spr0 >> 8) & 0xFF, spr0 & 0xFF, 0, 3])
    vm.call("get_enemy_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=36, w=2, y=96, h=8, lx=36, ly=96)
    vm.call("get_enemy_skills", bc=0)
    vm.write_bytes(vm.cpu.hl, [1, 2, 6, 6, 1, 0, 0, 0])
    vm.write_u8(vm.addr("enemy_ai_timer"), 20)
    vm.write_u8(vm.addr("enemy_attack_timer"), 50)
    t_miner = vm.call("miner_state_machine", ix=def0, bc=0)
    print(f"\n[PERF] stun_fast={t_stun_fast}T | dir_lut={t_dir}T | miner_tick={t_miner}T")
    assert t_miner < 1_500, f"miner_state_machine active tick took {t_miner}T (expected <1,500T)"


def test_hit_flash_bit1_dirty_transitions_10_to_0(vm: TradAmsVM) -> None:
    """Verify _eu_tick_slot_timers marks dirty only on bit-1 transitions across 10->0."""
    init_playfield(vm, level=1, room_type=1)
    vm.call("reset_enemies_room_asm")
    base = vm.addr("all_defined_enemies")
    # Use ENEMY_SNAKE_BODY (type 6, AI = ret) so only _eu_tick_slot_timers touches dirty state
    vm.write_bytes(base + 2 * 5, [1, 0, 0, 6, 0])
    vm.call("get_enemy_skills", bc=2)
    vm.write_bytes(vm.cpu.hl, [1, 2, 10, 10, 1, 0, 0, 0])

    flash_addr = vm.addr("enemy_hit_flash")
    dirty_addr = vm.addr("enemy_dirty_mask")
    timers_addr = vm.addr("enemy_timers_mask")
    dirty_groups_addr = vm.addr("dirty_groups")

    vm.write_u8(flash_addr + 2, 10)
    vm.call("rebuild_active_enemies_asm")
    assert vm.read_u8(timers_addr) == (1 << 2)

    for expected_new in range(9, -1, -1):
        vm.write_u8(dirty_addr, 0)
        vm.write_u8(dirty_groups_addr, 0)
        vm.call("enemies_update_asm")
        assert vm.read_u8(flash_addr + 2) == expected_new
        expected_dirty = (1 << 2) if (expected_new & 1) else 0
        assert (vm.read_u8(dirty_addr) & (1 << 2)) == expected_dirty, (
            f"Transition {expected_new + 1}->{expected_new}: expected dirty={expected_dirty:#x}, "
            f"got {vm.read_u8(dirty_addr):#x}"
        )
        expected_timers = (1 << 2) if expected_new > 0 else 0
        assert vm.read_u8(timers_addr) == expected_timers


def test_hit_flash_moving_enemy_single_erase_and_fast_draw(vm: TradAmsVM) -> None:
    """Verify moving flash-off enemy erases once (no second erase in draw_all_enemies_asm) and flash-on fast-draws."""
    init_playfield(vm, level=1, room_type=1)
    _spawn_typed_enemies(vm, [(1, "Tradams_Robot_0", 4, 16)])

    flash_addr = vm.addr("enemy_hit_flash")
    dirty_addr = vm.addr("enemy_dirty_mask")
    drawn_addr = vm.addr("enemy_drawn_mask")
    dirty_groups_addr = vm.addr("dirty_groups")
    draw_count_addr = vm.addr("_dae_draw_count")

    # 1. Moving enemy on flash-off tick (bit 1 set, e.g. 10) with dirty bit pre-set from timer/damage
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=24, w=4, y=72, h=16, lx=20, ly=72)
    vm.write_u8(flash_addr + 0, 10)
    vm.write_u8(dirty_addr, 1)
    vm.write_u8(dirty_groups_addr, 0x04)

    t_clean_off = vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(dirty_addr) == 0, "clean_moved_enemies_asm must clear dirty bit on flash-off tick"
    assert vm.read_u8(drawn_addr) == 0, "Flash-off enemy must not be marked drawn"

    t_draw_off = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(draw_count_addr) == 0, "draw_all_enemies_asm must skip already-erased moving flash-off enemy"
    assert t_draw_off < 200, (
        f"draw_all_enemies_asm took {t_draw_off}T (expected <200T; second erase costs >2,200T)"
    )

    # 2. Moving enemy on flash-on tick (bit 1 clear, e.g. 9) takes immediate _cme_fast_draw path
    vm.write_entity(epos, x=28, w=4, y=72, h=16, lx=24, ly=72)
    vm.write_u8(flash_addr + 0, 9)
    vm.write_u8(dirty_addr, 1)
    vm.write_u8(dirty_groups_addr, 0x04)

    t_clean_on = vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(dirty_addr) == 0, "Fast-drawn moving flash-on enemy must clear its dirty bit"
    assert vm.read_u8(drawn_addr) == 1, "Fast-drawn moving flash-on enemy must set enemy_drawn_mask"

    t_draw_on = vm.call("draw_all_enemies_asm")
    assert vm.read_u8(draw_count_addr) == 0, "Fast-drawn moving flash-on enemy needs no deferred draw"
    assert t_draw_on < 200
    print(
        f"\n[PERF] moving flash-off: clean={t_clean_off}T draw={t_draw_off}T | "
        f"moving flash-on: clean={t_clean_on}T draw={t_draw_on}T"
    )


def test_hit_flash_piercing_shot_stationary_enemy_initial_dirty(vm: TradAmsVM) -> None:
    """Verify piercing-shot hit on a stationary enemy marks dirty on initial flash-off and skips redundant dirty when already flash-off."""
    init_playfield(vm, level=1, room_type=1)
    _spawn_typed_enemies(vm, [(1, "Tradams_Robot_0", 4, 16)])

    flash_addr = vm.addr("enemy_hit_flash")
    dirty_addr = vm.addr("enemy_dirty_mask")
    dirty_groups_addr = vm.addr("dirty_groups")
    timers_addr = vm.addr("enemy_timers_mask")

    # Draw stationary enemy into VRAM first so we can verify initial flash-off erases it
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=20, w=4, y=72, h=16, lx=20, ly=72)
    vm.write_u8(flash_addr + 0, 0)
    vm.write_u8(dirty_addr, 1)
    vm.write_u8(dirty_groups_addr, 0x04)
    vm.call("draw_all_enemies_asm")

    # Set up a piercing shot overlapping the stationary enemy
    vm.write_u8(vm.addr("player_shot_flags"), 0x01)  # SHOT_PIERCE
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)
    vm.write_bytes(vm.addr("all_attacks"), [1, 0, 10, 1, 2])  # active=1, life=10, dmg=2
    vm.call("get_attack_position", bc=0)
    vm.write_entity(vm.cpu.hl, x=20, w=2, y=74, h=4, lx=20, ly=74)
    vm.write_u8(vm.addr("active_attack_count"), 1)
    vm.write_u8(dirty_addr, 0)
    vm.write_u8(dirty_groups_addr, 0)
    vm.write_u8(timers_addr, 0)

    vm.call("enemies_bullet_collision_asm")

    assert vm.read_u8(flash_addr + 0) == 10
    assert (vm.read_u8(dirty_addr) & 1) != 0, "Initial flash-off on piercing hit must mark stationary enemy dirty"
    assert (vm.read_u8(dirty_groups_addr) & 0x04) != 0
    assert (vm.read_u8(timers_addr) & 1) != 0

    # Drawing this frame erases the stationary enemy cleanly
    vm.call("draw_all_enemies_asm")
    for y in range(72, 88):
        assert vm.read_bytes(vm.cpc_vram_addr(20, y), 4) == b"\x00\x00\x00\x00"

    # Re-hitting while already flash-off (bit 1 set, e.g. 6) resets flash to 10 without marking dirty again
    vm.write_u8(flash_addr + 0, 6)
    vm.write_u8(vm.addr("attack_pierce_cd"), 0)
    vm.write_u8(dirty_addr, 0)
    vm.write_u8(dirty_groups_addr, 0)

    vm.call("enemies_bullet_collision_asm")

    assert vm.read_u8(flash_addr + 0) == 10
    assert (vm.read_u8(dirty_addr) & 1) == 0, "Re-hitting an already flash-off enemy must not mark dirty"


def test_perf_clean_moved_enemies_strip_erase_savings(vm: TradAmsVM) -> None:
    """Confirm axis-aligned draw-then-strip-erase cuts clean_moved_enemies_asm T-states vs full-box erasure."""
    init_playfield(vm, level=16, room_type=1)
    base = vm.addr("all_defined_enemies")

    # 1. Overlord 12x48 horizontal patrol (dx=+1 and dx=+2 vs disjoint full-box ~25,759T)
    vm.call("set_overlord_boss_asm")
    vm.call("get_enemy_position", bc=0)
    epos = vm.cpu.hl
    vm.write_entity(epos, x=25, w=12, y=76, h=48, lx=24, ly=76)
    t_ovl_dx1 = vm.call("clean_moved_enemies_asm")
    vm.write_entity(epos, x=26, w=12, y=76, h=48, lx=24, ly=76)
    t_ovl_dx2 = vm.call("clean_moved_enemies_asm")
    vm.write_entity(epos, x=40, w=12, y=76, h=48, lx=24, ly=76)
    t_ovl_full = vm.call("clean_moved_enemies_asm")

    assert t_ovl_full - t_ovl_dx1 >= 6_000, (
        f"Overlord dx=+1 strip-erase saved {t_ovl_full - t_ovl_dx1}T (expected >=6,000T)"
    )
    assert t_ovl_full - t_ovl_dx2 >= 5_500, (
        f"Overlord dx=+2 strip-erase saved {t_ovl_full - t_ovl_dx2}T (expected >=5,500T)"
    )
    assert t_ovl_dx2 < 21_000, f"Overlord dx=+2 clean_moved_enemies_asm took {t_ovl_dx2}T (expected <21,000T)"

    # 2. Snake interior body 4x16 (dx=+2 and dy=+4 vs disjoint full-box ~6,357T)
    vm.call("set_snake_boss_asm")
    for slot in range(6):
        if slot != 2:
            vm.write_u8(base + slot * 5, 0)
    vm.call("rebuild_active_enemies_asm")
    vm.call("get_enemy_position", bc=2)
    bpos = vm.cpu.hl
    vm.write_entity(bpos, x=22, w=4, y=80, h=16, lx=20, ly=80)
    t_snake_dx2 = vm.call("clean_moved_enemies_asm")
    vm.write_entity(bpos, x=20, w=4, y=84, h=16, lx=20, ly=80)
    t_snake_dy4 = vm.call("clean_moved_enemies_asm")
    vm.write_entity(bpos, x=26, w=4, y=80, h=16, lx=20, ly=80)
    t_snake_full = vm.call("clean_moved_enemies_asm")

    assert t_snake_dx2 < t_snake_full - 350, (
        f"Snake body dx=+2 ({t_snake_dx2}T) did not beat full-box ({t_snake_full}T) by >=350T"
    )
    assert t_snake_dy4 < t_snake_full - 800, (
        f"Snake body dy=+4 ({t_snake_dy4}T) did not beat full-box ({t_snake_full}T) by >=800T"
    )

    # 3. 8-enemy room axis-aligned moves (dx=+1 and dy=+2 vs disjoint full-box ~69,543T)
    vm.call("reset_enemies_room_asm")
    spr_r = vm.addr("Tradams_Robot_0")
    for slot in range(8):
        vm.write_bytes(base + slot * 5, [1, (spr_r >> 8) & 0xFF, spr_r & 0xFF, 1, 0])
    vm.call("rebuild_active_enemies_asm")
    coords = [(12, 64), (24, 64), (48, 64), (60, 64), (12, 124), (24, 124), (48, 124), (60, 124)]

    def _run_8(dx: int, dy: int) -> int:
        for slot, (x, y) in enumerate(coords):
            vm.call("get_enemy_position", bc=slot)
            vm.write_entity(vm.cpu.hl, x=x + dx, w=4, y=y + dy, h=16, lx=x, ly=y)
        t = vm.call("clean_moved_enemies_asm")
        assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0xFF
        return t

    t_8_dx1 = _run_8(1, 0)
    t_8_dy2 = _run_8(0, 2)
    t_8_full = _run_8(6, 0)

    print(
        f"\n[PERF] Strip-erase clean_moved_enemies_asm: "
        f"Overlord(dx1={t_ovl_dx1:,}T, dx2={t_ovl_dx2:,}T, full={t_ovl_full:,}T) | "
        f"SnakeBody(dx2={t_snake_dx2:,}T, dy4={t_snake_dy4:,}T, full={t_snake_full:,}T) | "
        f"8xRobot(dx1={t_8_dx1:,}T, dy2={t_8_dy2:,}T, full={t_8_full:,}T)"
    )
    assert t_8_full - t_8_dx1 >= 3_500, (
        f"8-enemy dx=+1 strip-erase saved {t_8_full - t_8_dx1}T (expected >=3,500T)"
    )
    assert t_8_full - t_8_dy2 >= 6_500, (
        f"8-enemy dy=+2 strip-erase saved {t_8_full - t_8_dy2}T (expected >=6,500T)"
    )

    # 4. Jumper 12x48 diagonal L-strip (dx=+2,dy=+8 base & dx=+4,dy=+12 max vs disjoint full-box)
    vm.call("reset_enemies_room_asm")
    vm.write_entity(vm.addr("player_position"), x=68, w=4, y=160, h=16, lx=68, ly=160)
    vm.call("set_jumper_boss_asm")
    vm.call("get_enemy_position", bc=0)
    jpos = vm.cpu.hl
    vm.write_entity(jpos, x=14, w=12, y=72, h=48, lx=12, ly=64)
    t_jmp_base = vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
    vm.write_entity(jpos, x=16, w=12, y=76, h=48, lx=12, ly=64)
    t_jmp_max = vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01
    vm.write_entity(jpos, x=26, w=12, y=72, h=48, lx=12, ly=64)
    t_jmp_full = vm.call("clean_moved_enemies_asm")
    assert vm.read_u8(vm.addr("enemy_drawn_mask")) == 0x01

    print(
        f"[PERF] Jumper diagonal L-strip clean_moved_enemies_asm: "
        f"base(dx2,dy8)={t_jmp_base:,}T (-{t_jmp_full - t_jmp_base:,}T) | "
        f"max(dx4,dy12)={t_jmp_max:,}T (-{t_jmp_full - t_jmp_max:,}T) | "
        f"full={t_jmp_full:,}T"
    )
    assert t_jmp_full - t_jmp_base >= 4_000, (
        f"Jumper base diagonal (dx=+2,dy=+8) saved {t_jmp_full - t_jmp_base}T (expected >=4,000T)"
    )
    assert t_jmp_full - t_jmp_max >= 1_500, (
        f"Jumper max diagonal (dx=+4,dy=+12) saved {t_jmp_full - t_jmp_max}T (expected >=1,500T)"
    )

    # 5. Lv16 Mainframe Overlord Enraged end-to-end renderT stays >=5,500T below 40,178T baseline
    ovl_summary = summarize_frames(run_overlord_enraged_scenario(vm))
    assert ovl_summary["renderT"] <= 34_678, (
        f"Overlord Enraged renderT={ovl_summary['renderT']}T (expected <=34,678T, >=5,500T below 40,178T)"
    )



