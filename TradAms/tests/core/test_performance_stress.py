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
    """Verify Lv 15 Snake boss (6 segments + shots + Boss HP bar) stays within 25Hz steady-state budget."""
    frames = run_snake_boss_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv15 Snake Boss (6 entities + shots + Boss HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 350_000


def test_perf_stress_overlord_enraged_lv16(vm: TradAmsVM) -> None:
    """Verify Lv 16 Mainframe Overlord Enraged stays within 25Hz steady-state budget."""
    frames = run_overlord_enraged_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv16 Mainframe Overlord Enraged (3x1 + RAGE HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
    assert mean_t < CPC_25HZ_FRAME_T
    assert peak_t < 320_000


def test_perf_stress_burrower_boss_3x1_lv14(vm: TradAmsVM) -> None:
    """Verify Lv 14 Burrower boss (3x1 + shots + mine + HP bar) stays within 25Hz steady-state budget."""
    frames = run_burrower_boss_scenario(vm)

    mean_t, peak_t, steady_mean, steady_peak = _report(
        "Lv14 Burrower Boss (3x1 + shots + mine + HP bar)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 175_000  # 6-segment simultaneous step spike (~165k T)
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
    """Verify saturated projectile load (6 enemy bullets + 3 mines + 4 enemies + dash) stays within 25Hz."""
    frames = run_bullet_hell_scenario(vm)

    _, _, steady_mean, steady_peak = _report(
        "Bullet Hell (6 enemy bullets + 3 mines + 4 enemies + player dash/shots)", frames
    )
    assert steady_mean < CPC_25HZ_FRAME_T
    assert steady_peak < 235_000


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
    assert f1["hud"] < 250, f"Clean-frame hudT={f1['hud']}T (expected <250T)"
    assert f_cool["hud"] < 250, f"Clean cooling-frame hudT={f_cool['hud']}T (expected <250T)"
    assert f0["hud"] < 36_000, f"Full HUD redraw hudT={f0['hud']:,}T (expected << 44,112T baseline)"
    assert t_text12 < 7_000, f"12-char text draw_sentence took {t_text12:,}T"
    assert t_digits12 < 7_000, f"12-digit draw_sentence took {t_digits12:,}T"


