"""Shared Z80 benchmark helpers, frame summary math, and stress-test scenarios."""

from typing import Any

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


def init_playfield(vm: TradAmsVM, level: int, room_type: int) -> None:
    """Reset player, room, objects, hazards, and LUT state for a clean benchmark frame."""
    vm.call("init_mask_lut_asm")
    vm.call("init_world_sprites_asm")
    vm.call("init_core_sprites_asm")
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


def summarize_frames(frames: list[dict[str, int]]) -> dict[str, Any]:
    """Aggregate per-frame T-state timings into steady-state, overall, and peak metrics."""
    totals = [f["total"] for f in frames]
    mean_t = sum(totals) // len(totals)
    peak_i = max(range(len(frames)), key=lambda i: frames[i]["total"])
    peak_frame = frames[peak_i]

    # Exclude frame 0 (cold cache / initial spawn spike) when multiple frames exist
    steady = frames[1:] if len(frames) > 1 else frames
    steady_totals = [f["total"] for f in steady]
    steady_mean = sum(steady_totals) // len(steady_totals)
    steady_peak = max(steady_totals)
    frame0_peak = frames[0]["total"]
    est_fps = round(min(50.0, 50.0 * CPC_50HZ_FRAME_T / max(1, steady_mean)), 1)
    pct_50hz = round(steady_mean * 100.0 / CPC_50HZ_FRAME_T, 1)
    rep = steady[-1]
    return {
        "steadyMeanT": steady_mean,
        "steadyPeakT": steady_peak,
        "frame0PeakT": frame0_peak,
        "meanT": mean_t,
        "peakT": peak_frame["total"],
        "peakFrame": peak_frame,
        "estFps": est_fps,
        "pct50Hz": pct_50hz,
        "updateT": rep["update"],
        "collisionsT": rep["collisions"],
        "renderT": rep["render"],
        "hudT": rep["hud"],
        "audioT": rep["audio"],
    }


def run_enemy_scaling_scenario(vm: TradAmsVM, enemy_count: int) -> list[dict[str, int]]:
    """Run 8 frames with 1..8 simultaneous active enemies, obstacles, and player shots."""
    init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    spawn_n_active_enemies(vm, enemy_count)
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)  # PIERCE | BOUNCE

    frames = []
    for f in range(8):
        action = (0x04 if f % 2 == 0 else 0x08) | 0x10  # strafe + shoot
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))
    return frames


def run_overlord_enraged_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 10 frames of Lv 16 Mainframe Overlord Enraged (3x1 boss + RAGE HP bar)."""
    init_playfield(vm, level=16, room_type=9)  # BOSSES_ROOM
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("get_enemy_skills", c=0)
    vm.write_u8(vm.cpu.hl + 2, 40)  # Trigger Boss HP bar + RAGE label

    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x04 | 0x10)  # RIGHT + SPACE
        frames.append(run_full_game_frame(vm))
    return frames


def run_burrower_boss_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 10 frames of Lv 14 Burrower boss (3x1 + shots + mine + HP bar)."""
    init_playfield(vm, level=14, room_type=9)  # BOSSES_ROOM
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
    return frames


def run_lv16_tactical_chaos_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 8 frames of Lv 16 tactical room chaos (4 obstacles + 4 enemies + 3x shots + dash + mine)."""
    init_playfield(vm, level=16, room_type=1)  # CONNECTOR_ROOM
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
    return frames


def run_snake_boss_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 10 frames of Lv 15 Snake boss (6 segments + shots + Boss HP bar)."""
    init_playfield(vm, level=15, room_type=9)  # BOSSES_ROOM
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)  # PIERCE | BOUNCE

    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x08 | 0x10)  # LEFT + SPACE
        frames.append(run_full_game_frame(vm))
    return frames


def run_bullet_hell_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 8 frames of saturated projectile load (6 enemy bullets + 3 mines + 4 enemies + dash)."""
    init_playfield(vm, level=16, room_type=1)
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
    return frames


def run_mine_blast_scenario(vm: TradAmsVM) -> list[dict[str, int]]:
    """Run 1 frame where a single mine destroys 4 clustered obstacles simultaneously."""
    init_playfield(vm, level=12, room_type=1)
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

    return [run_full_game_frame(vm)]


def run_micro_optimizations_scenario(vm: TradAmsVM) -> dict[str, int]:
    """Measure fast-path cycle savings for floor_heal, dirty_groups, boss HP bar, and ZX7B decrunch."""
    init_playfield(vm, level=8, room_type=1)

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
    return {
        "floor_idle": t_floor_idle,
        "floor_dirty": t_floor_dirty,
        "obj_skip": t_obj_skip,
        "obj_draw": t_obj_draw,
        "bar_draw": t_bar_draw,
        "bar_skip": t_bar_skip,
        "zx7b": t_zx7b,
    }
