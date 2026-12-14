from z80_harness import TradAmsVM

# Amstrad CPC PAL frame timing (4 MHz Z80A, 312 lines x 64 us = 19,968 us -> 79,872 T-states)
CPC_50HZ_FRAME_T = 79_872
CPC_25HZ_FRAME_T = 159_744


def _init_playfield(vm: TradAmsVM, level: int, room_type: int) -> None:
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
    vm.write_u8(vm.addr("Music_option"), 0)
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

    frame = run_full_game_frame(vm)
    _report("Mine Blast Worst-Case Spike (4 obstacles destroyed simultaneously)", [frame])
    assert vm.read_u8(vm.addr("room_obstacles_count")) == 0
    assert frame["update"] < 65_000
    assert frame["total"] < 290_000
