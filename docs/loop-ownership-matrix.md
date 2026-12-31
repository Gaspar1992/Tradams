# Cross-Loop Domain Ownership Matrix (`Gaspar1992/Tradams`)

> **Governance Status:** Proposed for explicit maintainer approval (merging this document onto `master` constitutes maintainer approval; amendments may be requested during review).
>
> **Approval Gate (`E4lt4v7SG3s` Guardrail):** Do **not** alter any loop objective, priority metric definition, or strategic priority until the maintainer explicitly approves or amends this matrix.

## 1. Purpose & Problem Context

Multiple automated workspace loops currently audit overlapping Z80 and web scopes in `Gaspar1992/Tradams` without exclusive boundaries:

- **Duplicate & divergent performance metrics:** Both `HdIOsViJOig` and `znVfSpVHVMQ` track `z80-8-enemy-frame-time` (71,494 T vs 79,872 T target) and divergent worst-case frame-spike definitions (`125,310 T` vs `83,299 T` at commit `58bba0a`), while `E3nZ7sv0y8Y` also targets Z80 50Hz budgets and Z80 bugs.
- **Colliding pull requests on shared modules:**
  - `TradAms/src/entities/hazards.s` (`check_mine_collision_asm`): PR #251 (`4n1EOkKEnrY`) and PR #260 (`znVfSpVHVMQ`) opened 5 minutes apart on 2026-12-30; PR #251 closed unmerged when PR #266 (commit `da834ed`) consolidated Block N and superseded #251 via #260.
  - `TradAms/src/world/room.s` (`draw_room_tile`) and `TradAms/src/world/door.s` (secret-wall crack drawing): PR #285 (`4n1EOkKEnrY`) and PR #287 (`znVfSpVHVMQ`) opened 4 seconds apart on 2026-12-31; PR #287 (commit `02095cc`) merged first, forcing PR #285 (commit `f1ef75b`) to drop both files and merge only `TradAms/src/ui/sms.s`.
  - Eight unmerged PRs (#247, #250, #251, #252, #260, #263, #264, #265) across the last 50 closed PRs required manual consolidation into Block N (PR #266) and Block O (PR #267).

This matrix establishes exclusive domain boundaries, single-owner metric definitions, and a mandatory pre-run sibling-loop check so every loop reads the same rules on future runs.

---

## 2. Exclusive Domain Ownership Matrix

| Loop ID | Loop Name | Exclusive Domain Scope | Exclusive Metrics Owned | Explicitly Out of Scope (Defer / Reference) |
| :--- | :--- | :--- | :--- | :--- |
| **`znVfSpVHVMQ`** | Optimize System Performance | Z80 CPU/T-state performance audits, 50Hz frame-budget optimization, hot-path blitting/collision optimizations, and web runtime performance audits (`web/`). | `z80-8-enemy-frame-time`, canonical worst-case frame-spike metric (T-states), and web runtime performance metrics. | Pure structural refactoring without measured performance impact (defer to `4n1EOkKEnrY`); functional/input bug fixes and RAM headroom reliability ownership (defer to `HdIOsViJOig`). |
| **`HdIOsViJOig`** | Mantener estabilidad y rendimiento | Bug fixes, gameplay/input/state stability regressions, Z80/web reliability hardening, and Low-RAM / High-RAM headroom reliability tracking (`check-ceiling`, `STRICT_HEADROOM_FLOOR`). | Stability & regression reliability metrics, Low-RAM / High-RAM headroom reliability metrics. *(Retires duplicate `z80-8-enemy-frame-time` and frame-spike definitions only after maintainer approval; see §4.)* | Parallel Z80 50Hz / web runtime performance audits and frame-time metric tracking (reference `znVfSpVHVMQ`); non-bug structural deduplication (defer to `4n1EOkKEnrY`). |
| **`4n1EOkKEnrY`** | Improve Code Health | Structural deduplication, shared helper extraction, dead-code and `.globl` hygiene cleanup, test fixture cleanup, and maintainability refactoring across `TradAms/` and `web/`. | Code health & maintainability metrics (duplication, dead code, lint/hygiene). | Performance optimization audits & frame-time metrics (defer to `znVfSpVHVMQ`); active bug/regression fixes (defer to `HdIOsViJOig`). **Must run the Pre-Run Sibling Check (§3) before proposing edits to shared modules.** |
| **`E3nZ7sv0y8Y`** | Elevate Amstrad RetroDev quality | Amstrad CPC RetroDev craftsmanship, tooling/developer ergonomics, documentation quality, release packaging, and holistic RetroDev polish. | RetroDev quality metrics that do not duplicate frame-time, RAM headroom, or code-health metrics. | **Do not run parallel Z80 50Hz budget audits or parallel Z80 bug hunts.** Reference `znVfSpVHVMQ` for 50Hz frame budgets/benchmarks and `HdIOsViJOig` for Z80 bug fixes and RAM headroom reliability. |

### Unchanged Sibling Loops

The following loops operate outside Z80 performance and stability and **remain unchanged** under this matrix unless a task touches shared Z80 (`TradAms/src/**`) or web (`web/src/**`) modules:

- **`6mcYDTmbkeI`**
- **`Wet-cyWV6Ps`**
- **`X6cbCueEBCU`**

If any of these loops needs to edit a shared Z80 or web module, it must follow the same Pre-Run Sibling Check (§3) to avoid pull request collisions.

---

## 3. Mandatory Pre-Run Sibling Check (`4n1EOkKEnrY` & Shared Modules)

Before `4n1EOkKEnrY` (or any sibling loop) proposes a task, insight, or pull request that edits shared Z80 or web modules — especially high-churn files such as `TradAms/src/entities/hazards.s`, `TradAms/src/world/room.s`, `TradAms/src/world/door.s`, `TradAms/src/core/Tools.s`, or `TradAms/src/entities/enemies.s` — it **must** perform the following check:

1. **Inspect open pull requests** on `Gaspar1992/Tradams` to list all files currently modified by open PRs (particularly PRs from `znVfSpVHVMQ` and `HdIOsViJOig`).
2. **Inspect active sibling tasks/branches** (e.g., open `stitch/*` branches and active tasks in `znVfSpVHVMQ` and `HdIOsViJOig`) targeting the same source files.
3. **Resolve overlaps before editing:**
   - If a sibling loop already has an open PR or active task touching a target file, **defer** structural edits to that file until the sibling PR merges, or **link** the cleanup proposal to the active sibling work instead of opening a parallel PR.
   - If only a subset of planned files collides (as happened in PR #285 vs PR #287), exclude the colliding files upfront rather than opening a conflicting PR.
4. **Record the check result** in the task/PR summary (noting that open sibling PRs/tasks were checked and no active file overlap exists).

---

## 4. Metric Retirement & History Preservation Policy

Once the maintainer explicitly approves this matrix:

- **`znVfSpVHVMQ`** becomes the sole canonical owner of `z80-8-enemy-frame-time` and the canonical worst-case frame-spike metric.
- **`HdIOsViJOig`** removes its duplicate `z80-8-enemy-frame-time` and worst-case frame-spike metric definitions from active tracking **without deleting historical measurements**. Past measurements in `HdIOsViJOig` must remain readable and auditable (marked retired/superseded with a pointer to `znVfSpVHVMQ`).
- **`E3nZ7sv0y8Y`** cites `znVfSpVHVMQ`'s canonical 50Hz metrics and `HdIOsViJOig`'s stability/RAM-headroom metrics rather than defining parallel ones.

---

## 5. Guardrails & Non-Negotiable Constraints

1. **Maintainer approval required (`E4lt4v7SG3s`):** No automated loop may modify any loop's objective, strategic priority, or metric definitions without explicit maintainer approval of this matrix.
2. **No unverified code or automatic merges:** Do not implement game features or merge pull requests automatically without technical verification and test coverage (including CPCtelera `DEBUG=0` / `DEBUG=1` builds, `STRICT_HEADROOM_FLOOR=1 check-ceiling`, and `pytest` Z80 test suite / web tests as applicable).
3. **Auditable metric history:** Retired duplicate metrics must preserve historical data for auditability.
4. **Minimal blast radius for unrelated loops:** Loops `6mcYDTmbkeI`, `Wet-cyWV6Ps`, and `X6cbCueEBCU` stay untouched unless they modify shared Z80 or web modules.

---

## 6. Post-Approval Rollout Checklist

After the maintainer approves (or amends and merges) this matrix:

- [ ] **Maintainer approval recorded** (PR approved/merged on `Gaspar1992/Tradams`).
- [ ] **`znVfSpVHVMQ`**: Confirm exclusive ownership of `z80-8-enemy-frame-time` and the single canonical worst-case frame-spike metric definition.
- [ ] **`HdIOsViJOig`**: Update charter to focus on bugs, input/stability regressions, and RAM headroom reliability; retire duplicate frame-time/frame-spike metric definitions while preserving historical measurement records.
- [ ] **`4n1EOkKEnrY`**: Enforce the Pre-Run Sibling Check (§3) against open PRs and active tasks in `znVfSpVHVMQ` and `HdIOsViJOig` before opening tasks or PRs on shared modules.
- [ ] **`E3nZ7sv0y8Y`**: Update charter to reference `znVfSpVHVMQ` for 50Hz budgets and `HdIOsViJOig` for Z80 bug fixes instead of running parallel audits.
- [ ] **Verification**: Confirm subsequent runs of `HdIOsViJOig`, `znVfSpVHVMQ`, and `4n1EOkKEnrY` produce zero duplicate frame-time metrics and zero PRs closed unmerged due to sibling-loop file collisions.
