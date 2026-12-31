# Repository Agent & Loop Coordination Instructions (`Gaspar1992/Tradams`)

All automated agents and workspace loops operating on `Gaspar1992/Tradams` must follow the cross-loop domain boundaries and guardrails defined in [`docs/loop-ownership-matrix.md`](docs/loop-ownership-matrix.md).

## Cross-Loop Domain Ownership Summary

| Loop ID | Loop Name | Exclusive Ownership | Must Defer / Reference |
| :--- | :--- | :--- | :--- |
| **`znVfSpVHVMQ`** | Optimize System Performance | Z80 & web runtime performance audits, `z80-8-enemy-frame-time`, canonical worst-case frame-spike metric | Defer non-perf refactors to `4n1EOkKEnrY`; defer bug/RAM-headroom ownership to `HdIOsViJOig` |
| **`HdIOsViJOig`** | Mantener estabilidad y rendimiento | Bug fixes, input & stability regressions, RAM headroom reliability tracking | Reference `znVfSpVHVMQ` for frame-time/50Hz metrics (retire duplicate perf metrics only after maintainer approval, preserving history) |
| **`4n1EOkKEnrY`** | Improve Code Health | Structural deduplication, helper extraction, dead-code/`.globl` cleanup, refactoring | **Mandatory Pre-Run Sibling Check** before editing shared Z80/web modules; defer perf audits to `znVfSpVHVMQ` and bugs to `HdIOsViJOig` |
| **`E3nZ7sv0y8Y`** | Elevate Amstrad RetroDev quality | Amstrad RetroDev craftsmanship, tooling, documentation, and polish | Reference `znVfSpVHVMQ` for 50Hz budgets and `HdIOsViJOig` for Z80 bug fixes instead of running parallel audits |

Loops outside Z80 performance and stability (`6mcYDTmbkeI`, `Wet-cyWV6Ps`, `X6cbCueEBCU`) remain unchanged unless they touch shared Z80 (`TradAms/src/**`) or web (`web/src/**`) modules.

## Mandatory Pre-Run Sibling Check (`4n1EOkKEnrY` & Shared Modules)

Before proposing a task or opening a PR that modifies shared Z80 or web files (such as `TradAms/src/entities/hazards.s`, `TradAms/src/world/room.s`, `TradAms/src/world/door.s`, `TradAms/src/core/Tools.s`, or `TradAms/src/entities/enemies.s`):

1. Check open PRs and active tasks/branches from `znVfSpVHVMQ` and `HdIOsViJOig`.
2. If a sibling loop already touches a target file, **defer** the cleanup until the sibling PR merges or **link** it to the active work instead of opening a colliding PR.
3. Exclude colliding files upfront rather than creating parallel PRs on the same source files.

## Guardrails

- **No silent strategic changes (`E4lt4v7SG3s`):** Never alter any loop's objective, metric definition, or strategic priority without explicit maintainer approval of [`docs/loop-ownership-matrix.md`](docs/loop-ownership-matrix.md).
- **Preserve metric history:** When retiring duplicate performance metrics in `HdIOsViJOig` after approval, keep historical measurements readable and auditable.
- **Technical verification required:** Never implement game features or merge pull requests automatically without build verification (`DEBUG=0` and `DEBUG=1`, `STRICT_HEADROOM_FLOOR=1 check-ceiling`) and passing test coverage (`pytest` in `TradAms/` and web checks in `web/` as applicable).
