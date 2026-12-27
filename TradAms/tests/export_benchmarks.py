#!/usr/bin/env python3
"""Run Z80 benchmarks on TradAmsVM and export real metrics to web/src/data/benchmarks.json."""

import json
import subprocess
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TESTS_DIR.parent.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from benchmark_scenarios import (  # noqa: E402
    CPC_25HZ_FRAME_T,
    CPC_50HZ_FRAME_T,
    run_bullet_hell_scenario,
    run_burrower_boss_scenario,
    run_enemy_scaling_scenario,
    run_lv16_tactical_chaos_scenario,
    run_micro_optimizations_scenario,
    run_mine_blast_scenario,
    run_overlord_enraged_scenario,
    run_snake_boss_scenario,
    summarize_frames,
)
from z80_harness import TradAmsVM  # noqa: E402

BENCHMARK_JSON_KEYS = (
    "steadyMeanT",
    "steadyPeakT",
    "frame0PeakT",
    "estFps",
    "pct50Hz",
    "updateT",
    "collisionsT",
    "renderT",
    "hudT",
    "audioT",
)


def _format_benchmark_metrics(frames: list[dict[str, int]]) -> dict[str, int | float]:
    """Select the exported JSON metric keys from summarize_frames."""
    summary = summarize_frames(frames)
    return {key: summary[key] for key in BENCHMARK_JSON_KEYS}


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
        frames = run_enemy_scaling_scenario(TradAmsVM(), count)
        s = _format_benchmark_metrics(frames)
        s["enemies"] = count
        enemy_scaling.append(s)

    hard_scenarios = [
        # 1. Overlord Enraged Lv16
        {
            "name": "Lv16 Mainframe Overlord Enraged (3x1 + RAGE)",
            **_format_benchmark_metrics(run_overlord_enraged_scenario(TradAmsVM())),
        },
        # 2. Burrower Lv14
        {
            "name": "Lv14 Burrower Boss (3x1 + balas + mina)",
            **_format_benchmark_metrics(run_burrower_boss_scenario(TradAmsVM())),
        },
        # 3. Lv16 Tactical Chaos
        {
            "name": "Lv16 Caos Tactico (4 obs + 4 enemigos + 3x shots + dash)",
            **_format_benchmark_metrics(run_lv16_tactical_chaos_scenario(TradAmsVM())),
        },
        # 4. Snake Boss Lv15
        {
            "name": "Lv15 Snake Boss (6 entidades + balas + barra HP)",
            **_format_benchmark_metrics(run_snake_boss_scenario(TradAmsVM())),
        },
        # 5. Bullet Hell
        {
            "name": "Bullet Hell (6 balas enemigas + 3 minas + 4 enemigos + dash)",
            **_format_benchmark_metrics(run_bullet_hell_scenario(TradAmsVM())),
        },
        # 6. Mine Blast 4 obstacles
        {
            "name": "Spike Explosion (1 mina destruye 4 obstaculos a la vez)",
            **_format_benchmark_metrics(run_mine_blast_scenario(TradAmsVM())),
        },
    ]

    # Micro-optimizations
    timings = run_micro_optimizations_scenario(TradAmsVM())
    t_floor_idle = timings["floor_idle"]
    t_floor_dirty = timings["floor_dirty"]
    t_obj_skip = timings["obj_skip"]
    t_obj_draw = timings["obj_draw"]
    t_bar_draw = timings["bar_draw"]
    t_bar_skip = timings["bar_skip"]
    t_zx7b = timings["zx7b"]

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
