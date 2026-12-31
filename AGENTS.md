# Agent & Loop Dispatcher Guidelines (`Gaspar1992/Tradams`)

Before dispatching coding tasks across parallel loops in this repository, every loop dispatcher and coordinator must follow the hotspot surface batching protocol:

1. **Declare target file surfaces before dispatch**: Every candidate task must declare its `subsystem` (`z80` or `web`) and `target_files` (mapped against [`docs/workflow/hotspot-surfaces.json`](docs/workflow/hotspot-surfaces.json)).
2. **Run the pre-dispatch planner**: Run `python3 scripts/wave_dispatch_planner.py --input <candidates.json>` to group overlapping same-subsystem tasks into scoped work blocks and verify no hotspot surface exceeds the concurrency cap of **1 active coding task per wave**.
3. **Never run parallel PRs on tracked hotspot surfaces**: Do not launch two concurrent coding tasks touching `web/src/pages/index.astro`, `web/src/utils/virtualGamepad.ts`, `TradAms/src/entities/enemies.s`, `TradAms/src/entities/enemy_render.s`, `TradAms/tests/core/test_performance_stress.py`, or `TradAms/cfg/build_config.mk`. Queue extra tasks for the next wave instead of dropping them.
4. **Hold `TradAms/cfg/build_config.mk` headroom floor edits for post-wave**: Edits to `LOW_RAM_HEADROOM_MIN` or `LOW_RAM_CEILING` must run only after active Z80 wave PRs merge and pass `STRICT_HEADROOM_FLOOR=1 check-ceiling` (`DEBUG=1` and `DEBUG=0`) in `.github/workflows/ci.yml`.
5. **Request maintainer approval for cross-loop blocks**: Present the planner's wave grouping summary to the maintainer or coordinator before launching any work block that combines tasks from different loops.
6. **Preserve CI and review gates**: Never bypass `.github/workflows/ci.yml` or enable unverified auto-merges. Keep disjoint surfaces (such as `web/src/utils/controlsConfig.ts` and `TradAms/src/bosses/snake.s`) eligible for parallel dispatch.

See [`docs/workflow/wave-dispatch-protocol.md`](docs/workflow/wave-dispatch-protocol.md) for the full specification.
