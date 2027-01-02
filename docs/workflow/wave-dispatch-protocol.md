# Wave Dispatch & Hotspot Surface Batching Protocol

This document defines the pre-dispatch grouping protocol for coordinating parallel improvement loops in `Gaspar1992/Tradams`.

## 1. Purpose

Parallel loops previously launched overlapping coding tasks that collided on shared files (for example, 6 concurrent PRs on `web/src/pages/index.astro`, 6 on `TradAms/tests/core/test_performance_stress.py`, 4 on `TradAms/src/entities/enemies.s`, 3 on `TradAms/src/entities/enemy_render.s`, and 3 on `web/src/utils/virtualGamepad.ts`) and caused mid-wave `LOW_RAM_HEADROOM_MIN` threshold reversals in `TradAms/cfg/build_config.mk`.

This protocol eliminates avoidable merge conflicts and manual PR consolidation by grouping overlapping candidate tasks by **hotspot surface** before coding task dispatch, while preserving parallel throughput for disjoint surfaces.

## 2. Hotspot Surface Registry

The authoritative, versioned mapping of high-contention files and folders to named surfaces lives in:

- [`docs/workflow/hotspot-surfaces.json`](./hotspot-surfaces.json)

Registered surfaces:

| Surface ID | Subsystem | Phase | Concurrency Cap | Mapped Paths |
| :--- | :--- | :--- | :---: | :--- |
| `web-play-index` | `web` | `wave` | 1 | `web/src/pages/index.astro` |
| `web-virtual-gamepad` | `web` | `wave` | 1 | `web/src/utils/virtualGamepad.ts`, `web/src/utils/virtualGamepadConfig.ts`, `web/src/utils/virtualGamepadLazy.ts`, `web/src/styles/virtualGamepad.css`, `web/tests/virtual-gamepad.test.mjs` |
| `web-lazy-overlay-and-guide` | `web` | `wave` | 1 | `web/src/utils/lazyStylesheet.ts`, `web/src/utils/guideDrawerClient.ts`, `web/src/utils/guideDrawerLazy.ts`, `web/tests/lazy-assets.test.mjs`, `web/tests/guide-drawer.test.mjs` |
| `web-i18n-play` | `web` | `wave` | 1 | `web/src/utils/i18nPlay.ts`, `web/tests/i18n.test.mjs` |
| `z80-player-core` | `z80` | `wave` | 1 | `TradAms/src/entities/player.s` |
| `z80-entity-integrity-tests` | `z80` | `wave` | 1 | `TradAms/tests/entities/test_vram_and_ai_integrity.py` |
| `z80-enemies-core` | `z80` | `wave` | 1 | `TradAms/src/entities/enemies.s`, `TradAms/src/entities/enemy_constants.inc`, `TradAms/src/entities/enemy_ai.s`, `TradAms/src/entities/enemy_combat.s` |
| `z80-enemy-render` | `z80` | `wave` | 1 | `TradAms/src/entities/enemy_render.s`, `TradAms/src/entities/enemies_sprites.s` |
| `z80-perf-stress-tests` | `z80` | `wave` | 1 | `TradAms/tests/core/test_performance_stress.py`, `TradAms/tests/benchmark_scenarios.py` |
| `z80-test-harness` | `z80` | `wave` | 1 | `TradAms/tests/z80_harness.py` |
| `z80-hazards` | `z80` | `wave` | 1 | `TradAms/src/entities/hazards.s` |
| `z80-world-room-door` | `z80` | `wave` | 1 | `TradAms/src/world/room.s`, `TradAms/src/world/door.s` |
| `z80-core-tools` | `z80` | `wave` | 1 | `TradAms/src/core/Tools.s` |
| `ci-workflows` | `ci-governance` | `wave` | 1 | `.github/workflows/ci.yml`, `.github/workflows/pages.yml` |
| `ci-governance-docs` | `ci-governance` | `wave` | 1 | `AGENTS.md`, `docs/README.md` |
| `z80-build-headroom-config` | `z80` | `post_wave` | 1 | `TradAms/cfg/build_config.mk` (`LOW_RAM_HEADROOM_MIN`, `LOW_RAM_CEILING`) |

Files not listed in a shared hotspot surface (for example, `web/src/utils/controlsConfig.ts` or `TradAms/src/bosses/snake.s`) remain isolated and eligible for parallel dispatch across waves.

## 3. Mandatory Pre-Dispatch Declaration

Before calling coding task dispatch, every loop dispatcher **must** declare target file surfaces for each candidate task in a structured wave manifest:

```json
{
  "in_flight_surfaces": [],
  "in_flight_subsystems": [],
  "in_flight_files": [],
  "tasks": [
    {
      "id": "perf-01",
      "title": "Optimize enemy active-list scan",
      "loop": "performance",
      "subsystem": "z80",
      "priority": "P1",
      "target_files": ["TradAms/src/entities/enemies.s"],
      "surfaces": ["z80-enemies-core"],
      "conflicts_with": [],
      "modifies_headroom_floor": false
    }
  ]
}
```

Required fields per candidate task:

- `id`: Unique task identifier.
- `title`: Concise human-readable description of the approved task.
- `loop`: Originating loop name (e.g., `performance`, `accessibility`, `code-health`, `security`, `competitor-parity`).
- `subsystem`: Must be `z80`, `web`, or `ci-governance`.
- `target_files`: Non-empty list of repository-relative file paths the task expects to modify (or explicit `surfaces` if file list is resolved from the manifest).

Optional fields:

- `surfaces`: Pre-declared surface IDs (validated against `docs/workflow/hotspot-surfaces.json` and merged with surfaces resolved from `target_files`).
- `priority`: `P0`, `P1`, `P2`, or `P3` (used to order tasks deterministically without changing strategic priorities).
- `conflicts_with`: List of task IDs whose behavioral changes conflict with this task and therefore must not be merged into the same work block.
- `modifies_headroom_floor`: Boolean flag (`true` if the task modifies `LOW_RAM_HEADROOM_MIN` or `LOW_RAM_CEILING` in `TradAms/cfg/build_config.mk`).

## 4. Grouping, Concurrency, and Post-Wave Rules

1. **Same-Subsystem Grouping**: Candidate tasks that share a hotspot surface (or exact target file) are grouped into a single scoped work block when they belong to the same subsystem (`z80`, `web`, or `ci-governance`), do not conflict in behavior (`conflicts_with`), and keep the block within `max_tasks_per_block` (default `5`).
2. **Per-Surface and In-Flight File Concurrency Cap (`1` per wave)**: At most **one** active coding task (work block) may target any registered hotspot surface per wave. Extra tasks on that surface (due to behavioral conflict, block size cap, subsystem mismatch, or an already open in-flight PR on that surface) are placed in `next_wave_queue` rather than launched in parallel. Open PR file paths passed via `--in-flight-file` or `in_flight_files` also defer colliding tasks on unregistered files (`in_flight_file_cap`), resolve any matching registered surface into `in_flight_surfaces`, and activate subsystem gates (such as the post-wave `z80` headroom floor gate).
3. **Parallelism for Disjoint Surfaces**: Tasks touching disjoint surfaces (for example, `web/src/utils/controlsConfig.ts` and `TradAms/src/bosses/snake.s`) form separate active work blocks and dispatch in parallel.
4. **Post-Wave Headroom Floor Gating**: Any task touching `TradAms/cfg/build_config.mk` or setting `modifies_headroom_floor: true` (`LOW_RAM_HEADROOM_MIN` or `LOW_RAM_CEILING`) is classified as a **post-wave** task:
   - While any Z80 wave block or in-flight Z80 PR is active, the headroom floor task is held in `post_wave_queue`.
   - It is dispatched only after all active Z80 PRs in the wave merge and `.github/workflows/ci.yml` passes:
     - `make -C TradAms DEBUG=1 STRICT_HEADROOM_FLOOR=1 check-ceiling`
     - `make -C TradAms DEBUG=0 STRICT_HEADROOM_FLOOR=1 check-ceiling`
5. **Cross-Loop Maintainer Approval Gate**: Whenever a grouped work block combines tasks from **more than one loop**, the planner marks `requires_maintainer_approval: true`. The coordinator must present the proposed wave grouping summary to the maintainer and obtain approval before dispatching any cross-loop block.

## 5. Running the Pre-Dispatch Planner

Validate the hotspot registry manifest against repository paths:

```bash
python3 scripts/wave_dispatch_planner.py --check-manifest
```

Generate a maintainer-readable Markdown wave grouping summary:

```bash
python3 scripts/wave_dispatch_planner.py --input wave-candidates.json --format markdown
```

Generate a machine-readable JSON dispatch plan for automated loop dispatchers:

```bash
python3 scripts/wave_dispatch_planner.py --input wave-candidates.json --format json
```

Pass currently open PR surfaces, modified file paths, or active Z80 PRs when dispatching incrementally:

```bash
python3 scripts/wave_dispatch_planner.py \
  --input wave-candidates.json \
  --in-flight-surface web-play-index \
  --in-flight-file TradAms/src/entities/player.s \
  --in-flight-subsystem z80
```

## 6. Guardrails

- **No Dropped Work**: Queued tasks in `next_wave_queue` and `post_wave_queue` remain approved for subsequent waves; the protocol never drops approved work or alters strategic priorities without explicit maintainer approval.
- **No Unverified Auto-Merges**: Every grouped block PR must still be reviewed by maintainers and pass all checks in `.github/workflows/ci.yml`.
- **Reviewable Scope**: Each work block stays focused on one coherent subsystem surface so diffs remain reviewable and revertible.
- **Out of Scope**: Automated merge queues and GitHub branch protection rewrites are outside the scope of this protocol.
