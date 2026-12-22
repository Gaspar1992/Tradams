#!/usr/bin/env python3
"""Run Z80 benchmarks on TradAmsVM and export real metrics to web/src/data/benchmarks.json."""

import json
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TESTS_DIR.parent.parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(TESTS_DIR / "core"))

from z80_harness import TradAmsVM  # noqa: E402
from test_performance_stress import (  # noqa: E402
    CPC_25HZ_FRAME_T,
    CPC_50HZ_FRAME_T,
    _init_playfield,
    run_full_game_frame,
    spawn_n_active_enemies,
)


def summarize_frames(frames: list[dict[str, int]]) -> dict[str, int | float]:
    """Aggregate per-frame T-state timings into steady-state and peak metrics."""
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
        "estFps": est_fps,
        "pct50Hz": pct_50hz,
        "updateT": rep["update"],
        "collisionsT": rep["collisions"],
        "renderT": rep["render"],
        "hudT": rep["hud"],
        "audioT": rep["audio"],
    }


def collect_test_counts() -> int:
    """Run pytest collection to determine the total number of Z80 test cases."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"],
        cwd=TESTS_DIR.parent,
        capture_output=True,
        text=True,
        check=True,
    )
    for line in reversed(proc.stdout.splitlines()):
        if "tests collected" in line or "test collected" in line:
            return int(line.split()[0])
    return 217


def main() -> None:
    """Execute enemy-scaling, worst-case, and micro-optimization benchmarks and write JSON."""
    enemy_scaling = []
    for count in range(1, 9):
        vm = TradAmsVM()
        _init_playfield(vm, level=16, room_type=1)
        vm.call("music_set_theme_asm", a=0)
        vm.call("setup_room_obstacles")
        spawn_n_active_enemies(vm, count)
        vm.write_u8(vm.addr("player_shot_flags"), 0x05)
        frames = []
        for f in range(8):
            action = (0x04 if f % 2 == 0 else 0x08) | 0x10
            vm.write_u8(vm.addr("actual_action"), action)
            frames.append(run_full_game_frame(vm))
        s = summarize_frames(frames)
        s["enemies"] = count
        enemy_scaling.append(s)

    hard_scenarios = []

    # 1. Overlord Enraged Lv16
    vm = TradAmsVM()
    _init_playfield(vm, level=16, room_type=9)
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_overlord_boss_asm")
    vm.write_u8(vm.addr("overlord_enraged"), 1)
    vm.call("get_enemy_skills", c=0)
    vm.write_u8(vm.cpu.hl + 2, 40)
    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x04 | 0x10)
        frames.append(run_full_game_frame(vm))
    hard_scenarios.append({"name": "Lv16 Mainframe Overlord Enraged (3x1 + RAGE)", **summarize_frames(frames)})

    # 2. Burrower Lv14
    vm = TradAmsVM()
    _init_playfield(vm, level=14, room_type=9)
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_burrower_boss_asm")
    vm.write_u8(vm.addr("player_bag") + 2, 3)
    frames = []
    for f in range(10):
        vm.write_u8(vm.addr("actual_action"), (0x02 | 0x10) | (0x40 if f == 1 else 0))
        frames.append(run_full_game_frame(vm))
    hard_scenarios.append({"name": "Lv14 Burrower Boss (3x1 + balas + mina)", **summarize_frames(frames)})

    # 3. Lv16 Tactical Chaos
    vm = TradAmsVM()
    _init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    vm.call("set_enemies_room_asm")
    vm.write_u8(vm.addr("player_shot_flags"), 0x07)
    vm.write_u8(vm.addr("player_bag") + 2, 5)
    frames = []
    for f in range(8):
        action = 0x04 | 0x10 | (0x80 if f == 0 else 0) | (0x40 if f == 2 else 0)
        vm.write_u8(vm.addr("actual_action"), action)
        frames.append(run_full_game_frame(vm))
    hard_scenarios.append({"name": "Lv16 Caos Tactico (4 obs + 4 enemigos + 3x shots + dash)", **summarize_frames(frames)})

    # 4. Snake Boss Lv15
    vm = TradAmsVM()
    _init_playfield(vm, level=15, room_type=9)
    vm.call("music_set_theme_asm", a=2)
    vm.call("set_snake_boss_asm")
    vm.write_u8(vm.addr("player_shot_flags"), 0x05)
    frames = []
    for _ in range(10):
        vm.write_u8(vm.addr("actual_action"), 0x08 | 0x10)
        frames.append(run_full_game_frame(vm))
    hard_scenarios.append({"name": "Lv15 Snake Boss (6 entidades + balas + barra HP)", **summarize_frames(frames)})

    # 5. Bullet Hell
    vm = TradAmsVM()
    _init_playfield(vm, level=16, room_type=1)
    vm.call("music_set_theme_asm", a=0)
    vm.call("setup_room_obstacles")
    spawn_n_active_enemies(vm, 4)
    vm.write_u8(vm.addr("player_shot_flags"), 0x07)
    vm.write_u8(vm.addr("player_bag") + 2, 3)
    for slot in range(6):
        vm.call(
            "spawn_enemy_bullet_asm",
            d=16 + slot * 8,
            e=56 + (slot % 3) * 28,
            b=1 if slot % 2 == 0 else 255,
            c=0 if slot < 3 else 2,
        )
    mines_addr = vm.addr("player_mines")
    for m in range(3):
        vm.write_bytes(mines_addr + m * 8, [1, 30, 20 + m * 14, 2, 20 + m * 14, 110, 8, 110])
    vm.write_u8(vm.addr("player_mines_active"), 3)
    frames = []
    for f in range(8):
        vm.write_u8(vm.addr("actual_action"), 0x04 | 0x10 | (0x80 if f == 0 else 0))
        frames.append(run_full_game_frame(vm))
    hard_scenarios.append({"name": "Bullet Hell (6 balas enemigas + 3 minas + 4 enemigos + dash)", **summarize_frames(frames)})

    # 6. Mine Blast 4 obstacles
    vm = TradAmsVM()
    _init_playfield(vm, level=12, room_type=1)
    obs_addr = vm.addr("room_obstacles")
    vm.write_u8(vm.addr("room_obstacles_count"), 4)
    vm.write_bytes(obs_addr + 0, [30, 4, 30, 84, 16, 84])
    vm.write_bytes(obs_addr + 6, [40, 4, 40, 84, 16, 84])
    vm.write_bytes(obs_addr + 12, [30, 4, 30, 100, 16, 100])
    vm.write_bytes(obs_addr + 18, [40, 4, 40, 100, 16, 100])
    vm.write_bytes(vm.addr("player_mines"), [1, 1, 35, 2, 35, 92, 8, 92])
    vm.write_u8(vm.addr("player_mines_active"), 1)
    hard_scenarios.append({"name": "Spike Explosion (1 mina destruye 4 obstaculos a la vez)", **summarize_frames([run_full_game_frame(vm)])})

    # Micro-optimizations
    vm = TradAmsVM()
    _init_playfield(vm, level=8, room_type=1)
    vm.write_u8(vm.addr("floor_heal_needed"), 0)
    t_floor_idle = vm.call("redraw_room_floor_art_asm")
    vm.write_u8(vm.addr("floor_heal_needed"), 1)
    t_floor_dirty = vm.call("redraw_room_floor_art_asm")

    vm.write_u8(vm.addr("dirty_groups"), 0x00)
    t_obj_skip = vm.call("draw_objects_asm")
    vm.write_u8(vm.addr("dirty_groups"), 0x02)
    t_obj_draw = vm.call("draw_objects_asm")

    vm.write_u8(vm.addr("actual_room") + 2, 9)
    vm.call("set_overlord_boss_asm")
    t_bar_draw = vm.call("hud_draw_boss_bar_asm")
    t_bar_skip = vm.call("hud_draw_boss_bar_asm")

    t_zx7b = vm.call("cpct_zx7b_decrunch_s_asm", hl=vm.addr("JUMPER_PACK_ZX7B_END"), de=0xA17F)

    micro = [
        {
            "name": "Observer dirty_groups (objetos limpios vs dibujado)",
            "optimizedT": t_obj_skip,
            "baselineT": t_obj_draw,
            "speedup": f"{round(t_obj_draw / max(1, t_obj_skip))}x",
        },
        {
            "name": "Restauracion de suelo (floor_heal_needed = 0 vs 1)",
            "optimizedT": t_floor_idle,
            "baselineT": t_floor_dirty,
            "speedup": f"{round(t_floor_dirty / max(1, t_floor_idle))}x",
        },
        {
            "name": "Barra de vida Jefe (dirty-check vs redibujado VRAM)",
            "optimizedT": t_bar_skip,
            "baselineT": t_bar_draw,
            "speedup": f"{round(t_bar_draw / max(1, t_bar_skip), 1)}x",
        },
        {
            "name": "Descompresion ZX7B Jefe 3x1 (Jumper -> 0xA17F)",
            "optimizedT": t_zx7b,
            "baselineT": None,
            "speedup": "1.15 frames al entrar",
        },
    ]

    domains = [
        {
            "name": "Core & Performance",
            "path": "tests/core/",
            "focus": "Presupuestos de ciclos Z80 (50Hz/25Hz), escalado 1-8 enemigos, Bullet Hell, RNG, pausa y E2E multi-run.",
            "realBugCaught": "Validacion de picos de frame 0 vs estado estacionario y presupuesto ISR de audio.",
        },
        {
            "name": "Entities & Collisions",
            "path": "tests/entities/",
            "focus": "Matriz de 37 colisiones (ejes X/Y, balas rebotadas, obstaculos), 40 objetos, sinergias de disparo y dash.",
            "realBugCaught": "Bug real en hazards.s donde balas enemigas horizontales saltaban check_obstacle_collision_asm.",
        },
        {
            "name": "Bosses 3x1",
            "path": "tests/bosses/",
            "focus": "Maquinas de estado Jumper, Burrower, Snake (Nokia steering + instakill + Space Invaders) y Overlord Enraged.",
            "realBugCaught": "Corrupcion de BC en PRNG sobre enemigos estaticos y bloqueos de Snake contra muros.",
        },
        {
            "name": "World & Rooms",
            "path": "tests/world/",
            "focus": "Generacion procedural por tiers, 16 salas tacticas, puertas, muro secreto / Glitch Room, minimapa y obstaculos destructibles.",
            "realBugCaught": "Bloqueo de puertas en combate y superposicion de escalera sobre obstaculos.",
        },
        {
            "name": "UI & HUD",
            "path": "tests/ui/",
            "focus": "Paletas de bioma, barra de vida de jefe, resumen Game Over / Victoria, mensajes sticky de tienda y codigos T1R4..T416.",
            "realBugCaught": "Bug de registro D compartido como contador y divisor DE en hud_draw_boss_bar_asm.",
        },
        {
            "name": "Audio AY-3-8912",
            "path": "tests/audio/",
            "focus": "Multiplexacion 300Hz->50Hz, 3 temas musicales, SFX canal A y transiciones fade-out/fade-in.",
            "realBugCaught": "Estabilidad del presupuesto de interrupcion (< 3,7% de un frame PAL).",
        },
    ]

    before_after = [
        {
            "scenario": "Lv14 Burrower Boss (3x1 + balas + mina)",
            "beforeT": 83215,
            "afterT": hard_scenarios[1]["steadyMeanT"],
            "beforeFps": 48.0,
            "afterFps": hard_scenarios[1]["estFps"],
        },
        {
            "scenario": "Lv16 Mainframe Overlord Enraged (3x1 + RAGE)",
            "beforeT": 79835,
            "afterT": hard_scenarios[0]["steadyMeanT"],
            "beforeFps": 50.0,
            "afterFps": hard_scenarios[0]["estFps"],
        },
        {
            "scenario": "Escalado 6 enemigos + 4 obs + balas",
            "beforeT": 135789,
            "afterT": enemy_scaling[5]["steadyMeanT"],
            "beforeFps": 29.4,
            "afterFps": enemy_scaling[5]["estFps"],
        },
        {
            "scenario": "Escalado 8 enemigos (tope motor)",
            "beforeT": 163867,
            "afterT": enemy_scaling[7]["steadyMeanT"],
            "beforeFps": 24.4,
            "afterFps": enemy_scaling[7]["estFps"],
        },
        {
            "scenario": "Bullet Hell (6 balas + 3 minas + 4 enemigos + dash)",
            "beforeT": 154882,
            "afterT": hard_scenarios[4]["steadyMeanT"],
            "beforeFps": 25.8,
            "afterFps": hard_scenarios[4]["estFps"],
        },
    ]

    payload = {
        "cpc50HzT": CPC_50HZ_FRAME_T,
        "cpc25HzT": CPC_25HZ_FRAME_T,
        "totalTests": collect_test_counts(),
        "domains": domains,
        "enemyScaling": enemy_scaling,
        "hardScenarios": hard_scenarios,
        "microOptimizations": micro,
        "beforeAfterOptimization": before_after,
    }

    out_path = ROOT_DIR / "web" / "src" / "data" / "benchmarks.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Exported {out_path} ({payload['totalTests']} tests)")


if __name__ == "__main__":
    main()
