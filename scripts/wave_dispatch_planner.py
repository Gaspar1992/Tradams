#!/usr/bin/env python3
"""Pre-dispatch wave grouping planner for Gaspar1992/Tradams.

Validates candidate loop tasks against the versioned hotspot surface registry
(docs/workflow/hotspot-surfaces.json), groups overlapping same-subsystem
non-conflicting tasks into scoped work blocks, enforces a concurrency cap of
one active coding task per hotspot surface per wave, holds build_config.mk
headroom floor updates for post-wave execution, and flags cross-loop blocks
for maintainer approval.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import fnmatch
import json
from pathlib import Path, PurePosixPath
import sys
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST_PATH = REPO_ROOT / "docs" / "workflow" / "hotspot-surfaces.json"

PRIORITY_ORDER: dict[str, int] = {
    "P0": 0,
    "P1": 1,
    "P2": 2,
    "P3": 3,
}

HEADROOM_CONFIG_FILE = "TradAms/cfg/build_config.mk"
HEADROOM_SURFACE_ID = "z80-build-headroom-config"


class ValidationError(ValueError):
    """Raised when a manifest or candidate task declaration is invalid."""


@dataclass(frozen=True)
class SurfaceSpec:
    id: str
    subsystem: str
    phase: str
    concurrency_cap: int
    patterns: tuple[str, ...]
    guarded_symbols: tuple[str, ...] = ()
    rationale: str = ""


@dataclass(frozen=True)
class HotspotManifest:
    schema_version: str
    version: str
    subsystems: tuple[str, ...]
    surfaces: dict[str, SurfaceSpec]
    defaults: dict[str, Any]
    post_wave_rules: dict[str, Any]


@dataclass(frozen=True)
class CandidateTask:
    id: str
    title: str
    loop: str
    subsystem: str
    target_files: tuple[str, ...]
    hotspot_surfaces: tuple[str, ...]
    isolated_files: tuple[str, ...]
    phase: str
    priority: str = "P2"
    conflicts_with: tuple[str, ...] = ()
    modifies_headroom_floor: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "loop": self.loop,
            "subsystem": self.subsystem,
            "priority": self.priority,
            "phase": self.phase,
            "target_files": list(self.target_files),
            "hotspot_surfaces": list(self.hotspot_surfaces),
            "isolated_files": list(self.isolated_files),
            "conflicts_with": list(self.conflicts_with),
            "modifies_headroom_floor": self.modifies_headroom_floor,
        }


@dataclass(frozen=True)
class WorkBlock:
    block_id: str
    subsystem: str
    phase: str
    tasks: tuple[CandidateTask, ...]
    hotspot_surfaces: tuple[str, ...]
    isolated_files: tuple[str, ...]
    loops: tuple[str, ...]
    requires_maintainer_approval: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "subsystem": self.subsystem,
            "phase": self.phase,
            "hotspot_surfaces": list(self.hotspot_surfaces),
            "isolated_files": list(self.isolated_files),
            "loops": list(self.loops),
            "requires_maintainer_approval": self.requires_maintainer_approval,
            "task_ids": [t.id for t in self.tasks],
            "tasks": [t.to_dict() for t in self.tasks],
        }


@dataclass(frozen=True)
class QueuedTask:
    task: CandidateTask
    queue: str
    reason: str
    details: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task.id,
            "title": self.task.title,
            "loop": self.task.loop,
            "subsystem": self.task.subsystem,
            "priority": self.task.priority,
            "hotspot_surfaces": list(self.task.hotspot_surfaces),
            "target_files": list(self.task.target_files),
            "queue": self.queue,
            "reason": self.reason,
            "details": self.details,
        }


@dataclass(frozen=True)
class WavePlan:
    manifest_version: str
    active_wave_blocks: tuple[WorkBlock, ...]
    next_wave_queue: tuple[QueuedTask, ...]
    post_wave_queue: tuple[QueuedTask, ...]
    in_flight_surfaces: tuple[str, ...]
    in_flight_subsystems: tuple[str, ...]
    in_flight_files: tuple[str, ...]
    requires_maintainer_approval: bool
    ci_workflow: str
    headroom_ci_checks: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_version": self.manifest_version,
            "summary": {
                "active_wave_blocks": len(self.active_wave_blocks),
                "active_wave_tasks": sum(len(b.tasks) for b in self.active_wave_blocks),
                "next_wave_queued_tasks": len(self.next_wave_queue),
                "post_wave_queued_tasks": len(self.post_wave_queue),
                "cross_loop_blocks": sum(
                    1 for b in self.active_wave_blocks if b.requires_maintainer_approval
                ),
                "requires_maintainer_approval": self.requires_maintainer_approval,
            },
            "in_flight_surfaces": list(self.in_flight_surfaces),
            "in_flight_subsystems": list(self.in_flight_subsystems),
            "in_flight_files": list(self.in_flight_files),
            "ci_guardrails": {
                "workflow": self.ci_workflow,
                "headroom_checks": list(self.headroom_ci_checks),
                "auto_merge_allowed": False,
            },
            "active_wave_blocks": [b.to_dict() for b in self.active_wave_blocks],
            "next_wave_queue": [q.to_dict() for q in self.next_wave_queue],
            "post_wave_queue": [q.to_dict() for q in self.post_wave_queue],
        }


@dataclass
class _MutableBlock:
    subsystem: str
    phase: str
    tasks: list[CandidateTask] = field(default_factory=list)
    hotspot_surfaces: set[str] = field(default_factory=set)
    isolated_files: set[str] = field(default_factory=set)


def normalize_repo_path(path_str: str) -> str:
    """Normalize a repository-relative path and reject traversal or empty values."""
    if not isinstance(path_str, str):
        raise ValidationError(f"Target file path must be a string, got {type(path_str).__name__}")
    cleaned = path_str.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = cleaned.lstrip("/")
    if not cleaned:
        raise ValidationError("Target file path must not be empty")
    posix = PurePosixPath(cleaned)
    if ".." in posix.parts:
        raise ValidationError(f"Target file path must not contain '..': {path_str!r}")
    return posix.as_posix()


def infer_subsystem_from_path(file_path: str) -> str | None:
    """Infer subsystem ('web', 'z80', or 'ci-governance') from a normalized repo-relative path."""
    if file_path.startswith("web/"):
        return "web"
    if file_path.startswith("TradAms/"):
        return "z80"
    if file_path.startswith((".github/", "docs/", "scripts/")) or file_path == "AGENTS.md":
        return "ci-governance"
    return None


def load_manifest(manifest_path: Path = DEFAULT_MANIFEST_PATH) -> HotspotManifest:
    """Load and validate the hotspot surface registry manifest."""
    if not manifest_path.is_file():
        raise ValidationError(f"Hotspot manifest not found: {manifest_path}")
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in manifest {manifest_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValidationError("Hotspot manifest root must be a JSON object")

    schema_version = str(raw.get("schema_version", "")).strip()
    version = str(raw.get("version", "")).strip()
    if not schema_version or not version:
        raise ValidationError("Hotspot manifest must define non-empty 'schema_version' and 'version'")

    subsystems_raw = raw.get("subsystems")
    if not isinstance(subsystems_raw, list) or not subsystems_raw:
        raise ValidationError("Hotspot manifest must define a non-empty 'subsystems' list")
    subsystems = tuple(str(s).strip() for s in subsystems_raw if str(s).strip())

    surfaces_raw = raw.get("surfaces")
    if not isinstance(surfaces_raw, list) or not surfaces_raw:
        raise ValidationError("Hotspot manifest must define a non-empty 'surfaces' list")

    surfaces: dict[str, SurfaceSpec] = {}
    for entry in surfaces_raw:
        if not isinstance(entry, dict):
            raise ValidationError("Each surface entry must be an object")
        surface_id = str(entry.get("id", "")).strip()
        subsystem = str(entry.get("subsystem", "")).strip()
        phase = str(entry.get("phase", "wave")).strip()
        cap = entry.get("concurrency_cap", 1)
        patterns_raw = entry.get("patterns")

        if not surface_id:
            raise ValidationError("Surface entry is missing 'id'")
        if surface_id in surfaces:
            raise ValidationError(f"Duplicate surface id in manifest: {surface_id!r}")
        if subsystem not in subsystems:
            raise ValidationError(
                f"Surface {surface_id!r} has unknown subsystem {subsystem!r}; expected one of {subsystems}"
            )
        if phase not in {"wave", "post_wave"}:
            raise ValidationError(f"Surface {surface_id!r} has invalid phase {phase!r}")
        if not isinstance(cap, int) or cap < 1:
            raise ValidationError(f"Surface {surface_id!r} must have integer concurrency_cap >= 1")
        if not isinstance(patterns_raw, list) or not patterns_raw:
            raise ValidationError(f"Surface {surface_id!r} must declare at least one file pattern")

        patterns = tuple(normalize_repo_path(p) for p in patterns_raw)
        guarded_raw = entry.get("guarded_symbols", [])
        guarded_symbols = tuple(str(sym) for sym in guarded_raw) if isinstance(guarded_raw, list) else ()
        rationale = str(entry.get("rationale", "")).strip()

        surfaces[surface_id] = SurfaceSpec(
            id=surface_id,
            subsystem=subsystem,
            phase=phase,
            concurrency_cap=cap,
            patterns=patterns,
            guarded_symbols=guarded_symbols,
            rationale=rationale,
        )

    defaults = raw.get("defaults", {})
    if not isinstance(defaults, dict):
        raise ValidationError("Manifest 'defaults' must be an object")

    post_wave_rules = raw.get("post_wave_rules", {})
    if not isinstance(post_wave_rules, dict):
        raise ValidationError("Manifest 'post_wave_rules' must be an object")

    return HotspotManifest(
        schema_version=schema_version,
        version=version,
        subsystems=subsystems,
        surfaces=surfaces,
        defaults=defaults,
        post_wave_rules=post_wave_rules,
    )


def validate_manifest_paths(manifest: HotspotManifest, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return any concrete (non-glob) manifest patterns that do not exist in repo_root."""
    missing: list[str] = []
    glob_chars = set("*?[")
    for surface in manifest.surfaces.values():
        for pattern in surface.patterns:
            if any(ch in pattern for ch in glob_chars):
                continue
            if not (repo_root / pattern).exists():
                missing.append(pattern)
    return missing


def match_file_to_surfaces(file_path: str, manifest: HotspotManifest) -> list[SurfaceSpec]:
    """Match a normalized repository-relative file path against registered surfaces."""
    matched: list[SurfaceSpec] = []
    for surface in manifest.surfaces.values():
        for pattern in surface.patterns:
            if file_path == pattern or fnmatch.fnmatchcase(file_path, pattern):
                matched.append(surface)
                break
    return matched


def validate_and_tag_tasks(
    raw_tasks: Sequence[dict[str, Any]],
    manifest: HotspotManifest,
) -> list[CandidateTask]:
    """Validate candidate task declarations and tag each task with surface labels."""
    if not isinstance(raw_tasks, Sequence) or isinstance(raw_tasks, (str, bytes)):
        raise ValidationError("Candidate tasks input must be a list of task objects")

    seen_ids: set[str] = set()
    tagged: list[CandidateTask] = []

    for idx, raw in enumerate(raw_tasks):
        if not isinstance(raw, dict):
            raise ValidationError(f"Task at index {idx} must be a JSON object")

        task_id = str(raw.get("id", "")).strip()
        title = str(raw.get("title", "")).strip()
        loop = str(raw.get("loop", "")).strip()
        subsystem = str(raw.get("subsystem", "")).strip()
        priority = str(raw.get("priority", "P2")).strip().upper()

        if not task_id:
            raise ValidationError(f"Task at index {idx} is missing required field 'id'")
        if task_id in seen_ids:
            raise ValidationError(f"Duplicate task id: {task_id!r}")
        seen_ids.add(task_id)

        if not title:
            raise ValidationError(f"Task {task_id!r} is missing required field 'title'")
        if not loop:
            raise ValidationError(f"Task {task_id!r} is missing required field 'loop'")
        if subsystem not in manifest.subsystems:
            raise ValidationError(
                f"Task {task_id!r} has invalid subsystem {subsystem!r}; expected one of {manifest.subsystems}"
            )
        if priority not in PRIORITY_ORDER:
            raise ValidationError(
                f"Task {task_id!r} has invalid priority {priority!r}; expected one of {tuple(PRIORITY_ORDER)}"
            )

        raw_files = raw.get("target_files", [])
        raw_surfaces = raw.get("surfaces", [])
        if not isinstance(raw_files, list):
            raise ValidationError(f"Task {task_id!r} field 'target_files' must be a list")
        if not isinstance(raw_surfaces, list):
            raise ValidationError(f"Task {task_id!r} field 'surfaces' must be a list")

        if not raw_files and not raw_surfaces:
            raise ValidationError(
                f"Task {task_id!r} must declare non-empty 'target_files' or 'surfaces' before dispatch"
            )

        normalized_files = tuple(dict.fromkeys(normalize_repo_path(p) for p in raw_files))
        declared_surfaces: set[str] = set()
        for surf in raw_surfaces:
            surf_id = str(surf).strip()
            if surf_id not in manifest.surfaces:
                raise ValidationError(
                    f"Task {task_id!r} declares unknown surface {surf_id!r}"
                )
            surf_spec = manifest.surfaces[surf_id]
            if surf_spec.subsystem != subsystem:
                raise ValidationError(
                    f"Task {task_id!r} (subsystem={subsystem!r}) declares surface {surf_id!r} "
                    f"which belongs to subsystem {surf_spec.subsystem!r}"
                )
            declared_surfaces.add(surf_id)

        resolved_surfaces: set[str] = set(declared_surfaces)
        isolated_files: list[str] = []

        for file_path in normalized_files:
            inferred = infer_subsystem_from_path(file_path)
            if inferred is not None and inferred != subsystem:
                raise ValidationError(
                    f"Task {task_id!r} (subsystem={subsystem!r}) targets {file_path!r} "
                    f"which belongs to subsystem {inferred!r}; split cross-subsystem work into separate tasks"
                )
            matched = match_file_to_surfaces(file_path, manifest)
            if matched:
                for spec in matched:
                    if spec.subsystem != subsystem:
                        raise ValidationError(
                            f"Task {task_id!r} (subsystem={subsystem!r}) matched surface {spec.id!r} "
                            f"of subsystem {spec.subsystem!r}"
                        )
                    resolved_surfaces.add(spec.id)
            else:
                isolated_files.append(file_path)

        modifies_headroom = bool(raw.get("modifies_headroom_floor", False))
        if HEADROOM_CONFIG_FILE in normalized_files or HEADROOM_SURFACE_ID in resolved_surfaces:
            modifies_headroom = True
            if HEADROOM_SURFACE_ID in manifest.surfaces:
                resolved_surfaces.add(HEADROOM_SURFACE_ID)

        if modifies_headroom and subsystem != "z80":
            raise ValidationError(
                f"Task {task_id!r} modifies Low-RAM headroom floor and must belong to subsystem 'z80'"
            )

        is_post_wave = modifies_headroom or any(
            manifest.surfaces[s].phase == "post_wave" for s in resolved_surfaces
        )
        phase = "post_wave" if is_post_wave else "wave"

        raw_conflicts = raw.get("conflicts_with", [])
        if not isinstance(raw_conflicts, list):
            raise ValidationError(f"Task {task_id!r} field 'conflicts_with' must be a list")
        conflicts = tuple(dict.fromkeys(str(c).strip() for c in raw_conflicts if str(c).strip()))

        tagged.append(
            CandidateTask(
                id=task_id,
                title=title,
                loop=loop,
                subsystem=subsystem,
                target_files=normalized_files,
                hotspot_surfaces=tuple(sorted(resolved_surfaces)),
                isolated_files=tuple(sorted(isolated_files)),
                phase=phase,
                priority=priority,
                conflicts_with=conflicts,
                modifies_headroom_floor=modifies_headroom,
            )
        )

    return tagged


def _build_conflict_map(tasks: Sequence[CandidateTask]) -> dict[str, set[str]]:
    conflicts: dict[str, set[str]] = {t.id: set() for t in tasks}
    for task in tasks:
        for other_id in task.conflicts_with:
            conflicts.setdefault(task.id, set()).add(other_id)
            conflicts.setdefault(other_id, set()).add(task.id)
    return conflicts


def _has_conflict(task: CandidateTask, block: _MutableBlock, conflict_map: dict[str, set[str]]) -> list[str]:
    task_conflicts = conflict_map.get(task.id, set())
    return [existing.id for existing in block.tasks if existing.id in task_conflicts]


def _blocks_have_conflict(
    blocks: Sequence[_MutableBlock],
    conflict_map: dict[str, set[str]],
) -> bool:
    all_tasks = [t for b in blocks for t in b.tasks]
    for i, task_a in enumerate(all_tasks):
        a_conflicts = conflict_map.get(task_a.id, set())
        for task_b in all_tasks[i + 1 :]:
            if task_b.id in a_conflicts:
                return True
    return False


def _schedule_phase_tasks(
    tasks: Sequence[CandidateTask],
    phase: str,
    conflict_map: dict[str, set[str]],
    in_flight_surfaces: set[str],
    in_flight_files: set[str],
    max_tasks_per_block: int,
    active_blocks: list[_MutableBlock],
    claimed_surfaces: dict[str, _MutableBlock],
    claimed_files: dict[str, _MutableBlock],
    next_wave_queue: list[QueuedTask],
) -> None:
    for task in tasks:
        blocked_in_flight = sorted(s for s in task.hotspot_surfaces if s in in_flight_surfaces)
        if blocked_in_flight:
            next_wave_queue.append(
                QueuedTask(
                    task=task,
                    queue="next_wave",
                    reason="in_flight_surface_cap",
                    details=(
                        f"Hotspot surface(s) {', '.join(blocked_in_flight)} already have an "
                        f"active in-flight PR (concurrency cap = 1)."
                    ),
                )
            )
            continue

        blocked_in_flight_files = sorted(f for f in task.isolated_files if f in in_flight_files)
        if blocked_in_flight_files:
            next_wave_queue.append(
                QueuedTask(
                    task=task,
                    queue="next_wave",
                    reason="in_flight_file_cap",
                    details=(
                        f"File(s) {', '.join(blocked_in_flight_files)} already have an "
                        f"active in-flight PR (concurrency cap = 1)."
                    ),
                )
            )
            continue

        overlapping_blocks: list[_MutableBlock] = []
        seen_block_ids: set[int] = set()
        for surface in task.hotspot_surfaces:
            blk = claimed_surfaces.get(surface)
            if blk is not None and id(blk) not in seen_block_ids:
                overlapping_blocks.append(blk)
                seen_block_ids.add(id(blk))
        for file_path in task.isolated_files:
            blk = claimed_files.get(file_path)
            if blk is not None and id(blk) not in seen_block_ids:
                overlapping_blocks.append(blk)
                seen_block_ids.add(id(blk))

        if not overlapping_blocks:
            new_block = _MutableBlock(
                subsystem=task.subsystem,
                phase=phase,
                tasks=[task],
                hotspot_surfaces=set(task.hotspot_surfaces),
                isolated_files=set(task.isolated_files),
            )
            active_blocks.append(new_block)
            for surface in task.hotspot_surfaces:
                claimed_surfaces[surface] = new_block
            for file_path in task.isolated_files:
                claimed_files[file_path] = new_block
            continue

        if any(blk.subsystem != task.subsystem for blk in overlapping_blocks):
            next_wave_queue.append(
                QueuedTask(
                    task=task,
                    queue="next_wave",
                    reason="subsystem_mismatch",
                    details="Cannot merge tasks from different subsystems into one work block.",
                )
            )
            continue

        conflicting_ids: list[str] = []
        for blk in overlapping_blocks:
            conflicting_ids.extend(_has_conflict(task, blk, conflict_map))
        if conflicting_ids or (
            len(overlapping_blocks) > 1 and _blocks_have_conflict(overlapping_blocks, conflict_map)
        ):
            conflict_desc = ", ".join(sorted(set(conflicting_ids))) or "existing active block tasks"
            next_wave_queue.append(
                QueuedTask(
                    task=task,
                    queue="next_wave",
                    reason="behavioral_conflict",
                    details=(
                        f"Shares surface with active block but conflicts with {conflict_desc}; "
                        f"queued to enforce concurrency cap of 1 per surface."
                    ),
                )
            )
            continue

        combined_task_count = sum(len(blk.tasks) for blk in overlapping_blocks) + 1
        if combined_task_count > max_tasks_per_block:
            next_wave_queue.append(
                QueuedTask(
                    task=task,
                    queue="next_wave",
                    reason="block_size_cap",
                    details=(
                        f"Adding task would exceed max_tasks_per_block={max_tasks_per_block} on "
                        f"shared surface; queued for next wave to keep PR diffs reviewable."
                    ),
                )
            )
            continue

        primary = overlapping_blocks[0]
        for extra_blk in overlapping_blocks[1:]:
            primary.tasks.extend(extra_blk.tasks)
            primary.hotspot_surfaces.update(extra_blk.hotspot_surfaces)
            primary.isolated_files.update(extra_blk.isolated_files)
            for surface in extra_blk.hotspot_surfaces:
                claimed_surfaces[surface] = primary
            for file_path in extra_blk.isolated_files:
                claimed_files[file_path] = primary
            active_blocks.remove(extra_blk)

        primary.tasks.append(task)
        primary.hotspot_surfaces.update(task.hotspot_surfaces)
        primary.isolated_files.update(task.isolated_files)
        for surface in task.hotspot_surfaces:
            claimed_surfaces[surface] = primary
        for file_path in task.isolated_files:
            claimed_files[file_path] = primary


def plan_wave(
    tasks: Sequence[CandidateTask],
    manifest: HotspotManifest,
    *,
    in_flight_surfaces: Sequence[str] = (),
    in_flight_subsystems: Sequence[str] = (),
    in_flight_files: Sequence[str] = (),
    max_tasks_per_block: int | None = None,
) -> WavePlan:
    """Group candidate tasks into wave work blocks while enforcing all protocol invariants."""
    effective_max_block = (
        max_tasks_per_block
        if max_tasks_per_block is not None
        else int(manifest.defaults.get("max_tasks_per_block", 5))
    )
    if effective_max_block < 1:
        raise ValidationError("max_tasks_per_block must be >= 1")

    in_flight_surface_set = set()
    for surf in in_flight_surfaces:
        surf_id = surf.strip()
        if not surf_id:
            continue
        if surf_id not in manifest.surfaces:
            raise ValidationError(f"Unknown in-flight surface: {surf_id!r}")
        in_flight_surface_set.add(surf_id)

    in_flight_subsystem_set = set()
    for sub in in_flight_subsystems:
        sub_id = sub.strip()
        if not sub_id:
            continue
        if sub_id not in manifest.subsystems:
            raise ValidationError(f"Unknown in-flight subsystem: {sub_id!r}")
        in_flight_subsystem_set.add(sub_id)

    in_flight_file_set: set[str] = set()
    for raw_file in in_flight_files:
        file_path = normalize_repo_path(raw_file)
        in_flight_file_set.add(file_path)
        for spec in match_file_to_surfaces(file_path, manifest):
            in_flight_surface_set.add(spec.id)
        inferred_sub = infer_subsystem_from_path(file_path)
        if inferred_sub is not None and inferred_sub in manifest.subsystems:
            in_flight_subsystem_set.add(inferred_sub)

    # Also mark the subsystem of any in-flight surface as active.
    for surf_id in in_flight_surface_set:
        in_flight_subsystem_set.add(manifest.surfaces[surf_id].subsystem)

    indexed = list(enumerate(tasks))
    sorted_tasks = [
        t for _, t in sorted(indexed, key=lambda pair: (PRIORITY_ORDER[pair[1].priority], pair[0]))
    ]
    conflict_map = _build_conflict_map(sorted_tasks)

    wave_candidates = [t for t in sorted_tasks if t.phase == "wave"]
    post_wave_candidates = [t for t in sorted_tasks if t.phase == "post_wave"]

    active_blocks: list[_MutableBlock] = []
    claimed_surfaces: dict[str, _MutableBlock] = {}
    claimed_files: dict[str, _MutableBlock] = {}
    next_wave_queue: list[QueuedTask] = []
    post_wave_queue: list[QueuedTask] = []

    _schedule_phase_tasks(
        wave_candidates,
        phase="wave",
        conflict_map=conflict_map,
        in_flight_surfaces=in_flight_surface_set,
        in_flight_files=in_flight_file_set,
        max_tasks_per_block=effective_max_block,
        active_blocks=active_blocks,
        claimed_surfaces=claimed_surfaces,
        claimed_files=claimed_files,
        next_wave_queue=next_wave_queue,
    )

    headroom_rule = manifest.post_wave_rules.get("z80_headroom_floor", {})
    blocked_subsystem = str(headroom_rule.get("blocked_by_subsystem", "z80"))
    ci_workflow = str(headroom_rule.get("required_ci_workflow", ".github/workflows/ci.yml"))
    headroom_checks = tuple(
        str(c)
        for c in headroom_rule.get(
            "required_ci_checks",
            [
                "make -C TradAms DEBUG=1 STRICT_HEADROOM_FLOOR=1 check-ceiling",
                "make -C TradAms DEBUG=0 STRICT_HEADROOM_FLOOR=1 check-ceiling",
            ],
        )
    )

    has_active_z80 = (blocked_subsystem in in_flight_subsystem_set) or any(
        blk.subsystem == blocked_subsystem for blk in active_blocks
    )

    if post_wave_candidates:
        if has_active_z80:
            for task in post_wave_candidates:
                post_wave_queue.append(
                    QueuedTask(
                        task=task,
                        queue="post_wave",
                        reason="post_wave_headroom_gate",
                        details=(
                            f"Held for post-wave execution because {blocked_subsystem} changes are active. "
                            f"Dispatch only after active {blocked_subsystem} wave PRs merge and pass "
                            f"{ci_workflow} ({'; '.join(headroom_checks)})."
                        ),
                    )
                )
        else:
            _schedule_phase_tasks(
                post_wave_candidates,
                phase="post_wave",
                conflict_map=conflict_map,
                in_flight_surfaces=in_flight_surface_set,
                in_flight_files=in_flight_file_set,
                max_tasks_per_block=effective_max_block,
                active_blocks=active_blocks,
                claimed_surfaces=claimed_surfaces,
                claimed_files=claimed_files,
                next_wave_queue=next_wave_queue,
            )

    finalized_blocks: list[WorkBlock] = []
    for idx, blk in enumerate(active_blocks, start=1):
        prefix = "post-wave-block" if blk.phase == "post_wave" else "wave-block"
        loops = tuple(sorted({t.loop for t in blk.tasks}))
        finalized_blocks.append(
            WorkBlock(
                block_id=f"{prefix}-{idx:02d}",
                subsystem=blk.subsystem,
                phase=blk.phase,
                tasks=tuple(blk.tasks),
                hotspot_surfaces=tuple(sorted(blk.hotspot_surfaces)),
                isolated_files=tuple(sorted(blk.isolated_files)),
                loops=loops,
                requires_maintainer_approval=len(loops) > 1,
            )
        )

    plan = WavePlan(
        manifest_version=manifest.version,
        active_wave_blocks=tuple(finalized_blocks),
        next_wave_queue=tuple(next_wave_queue),
        post_wave_queue=tuple(post_wave_queue),
        in_flight_surfaces=tuple(sorted(in_flight_surface_set)),
        in_flight_subsystems=tuple(sorted(in_flight_subsystem_set)),
        in_flight_files=tuple(sorted(in_flight_file_set)),
        requires_maintainer_approval=any(b.requires_maintainer_approval for b in finalized_blocks),
        ci_workflow=ci_workflow,
        headroom_ci_checks=headroom_checks,
    )

    _verify_plan_invariants(tasks, plan, blocked_subsystem=blocked_subsystem)
    return plan


def _verify_plan_invariants(
    input_tasks: Sequence[CandidateTask],
    plan: WavePlan,
    *,
    blocked_subsystem: str,
) -> None:
    """Assert core safety invariants before returning any dispatch plan."""
    assigned_ids: list[str] = []
    seen_surfaces: set[str] = set()
    in_flight_surface_set = set(plan.in_flight_surfaces)
    in_flight_file_set = set(plan.in_flight_files)

    for blk in plan.active_wave_blocks:
        for surface in blk.hotspot_surfaces:
            if surface in seen_surfaces:
                raise AssertionError(f"Concurrency cap violated for surface {surface!r}")
            if surface in in_flight_surface_set:
                raise AssertionError(f"Active block schedules in-flight surface {surface!r}")
            seen_surfaces.add(surface)
        for file_path in blk.isolated_files:
            if file_path in in_flight_file_set:
                raise AssertionError(f"Active block schedules in-flight file {file_path!r}")
        for task in blk.tasks:
            for file_path in task.target_files:
                if file_path in in_flight_file_set:
                    raise AssertionError(f"Active task {task.id!r} targets in-flight file {file_path!r}")
            assigned_ids.append(task.id)

    for queued in plan.next_wave_queue:
        assigned_ids.append(queued.task.id)
    for queued in plan.post_wave_queue:
        assigned_ids.append(queued.task.id)

    expected_ids = {t.id for t in input_tasks}
    if len(assigned_ids) != len(input_tasks) or set(assigned_ids) != expected_ids:
        raise AssertionError("Plan dropped or duplicated candidate tasks")

    has_active_wave_z80 = (blocked_subsystem in plan.in_flight_subsystems) or any(
        b.subsystem == blocked_subsystem and b.phase == "wave" for b in plan.active_wave_blocks
    )
    if has_active_wave_z80:
        for blk in plan.active_wave_blocks:
            if blk.phase == "post_wave" or HEADROOM_SURFACE_ID in blk.hotspot_surfaces:
                raise AssertionError(
                    "Post-wave headroom floor task scheduled concurrently with active Z80 wave changes"
                )


def render_markdown(plan: WavePlan) -> str:
    """Render a maintainer-friendly Markdown summary of the proposed wave dispatch."""
    lines: list[str] = [
        "# Wave Dispatch Grouping Summary",
        "",
        f"- **Hotspot Manifest Version:** `{plan.manifest_version}`",
        f"- **Active Work Blocks:** {len(plan.active_wave_blocks)} "
        f"({sum(len(b.tasks) for b in plan.active_wave_blocks)} tasks)",
        f"- **Queued for Next Wave:** {len(plan.next_wave_queue)} tasks",
        f"- **Held for Post-Wave (Headroom Floor Gate):** {len(plan.post_wave_queue)} tasks",
        f"- **Maintainer Approval Required Before Dispatch:** "
        f"{'**YES** (cross-loop block detected)' if plan.requires_maintainer_approval else 'No (all active blocks are single-loop)'}",
    ]

    if plan.in_flight_surfaces or plan.in_flight_subsystems or plan.in_flight_files:
        lines.append(
            f"- **In-Flight Context:** surfaces={list(plan.in_flight_surfaces)}, "
            f"subsystems={list(plan.in_flight_subsystems)}, "
            f"files={list(plan.in_flight_files)}"
        )

    lines.extend(["", "## Active Wave Blocks", ""])
    if not plan.active_wave_blocks:
        lines.append("_No active work blocks scheduled in this wave._")
    else:
        lines.append(
            "| Block | Subsystem | Phase | Surfaces / Isolated Files | Loops | Tasks | Approval Gate |"
        )
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for blk in plan.active_wave_blocks:
            targets = list(blk.hotspot_surfaces) + [f"`{f}`" for f in blk.isolated_files]
            targets_str = ", ".join(targets) if targets else "_none_"
            loops_str = ", ".join(blk.loops)
            tasks_str = "<br>".join(f"`{t.id}` ({t.priority}): {t.title}" for t in blk.tasks)
            approval = "**REQUIRED (cross-loop)**" if blk.requires_maintainer_approval else "Standard PR review"
            lines.append(
                f"| `{blk.block_id}` | `{blk.subsystem}` | `{blk.phase}` | {targets_str} | "
                f"{loops_str} | {tasks_str} | {approval} |"
            )

    if plan.next_wave_queue:
        lines.extend(["", "## Next-Wave Queue (Preserved Approved Work)", ""])
        lines.append("| Task | Loop | Subsystem | Surfaces | Reason | Details |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for q in plan.next_wave_queue:
            surfs = ", ".join(q.task.hotspot_surfaces) or ", ".join(f"`{f}`" for f in q.task.target_files)
            lines.append(
                f"| `{q.task.id}`: {q.task.title} | `{q.task.loop}` | `{q.task.subsystem}` | "
                f"{surfs} | `{q.reason}` | {q.details} |"
            )

    if plan.post_wave_queue:
        lines.extend(["", "## Post-Wave Queue (`TradAms/cfg/build_config.mk` Headroom Floor Gate)", ""])
        lines.append("| Task | Loop | Target Files | Gate Condition |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for q in plan.post_wave_queue:
            files = ", ".join(f"`{f}`" for f in q.task.target_files)
            lines.append(f"| `{q.task.id}`: {q.task.title} | `{q.task.loop}` | {files} | {q.details} |")

    lines.extend(
        [
            "",
            "## Guardrails",
            "",
            f"- Every grouped PR must pass all checks in `{plan.ci_workflow}` before merge (auto-merge disabled).",
            "- Disjoint surfaces remain parallel; no approved tasks were dropped.",
        ]
    )
    return "\n".join(lines) + "\n"


def _load_candidate_input(
    input_path: Path,
) -> tuple[list[dict[str, Any]], list[str], list[str], list[Any]]:
    if not input_path.is_file():
        raise ValidationError(f"Candidate input file not found: {input_path}")
    try:
        payload = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in candidate input {input_path}: {exc}") from exc

    if isinstance(payload, list):
        return payload, [], [], []
    if isinstance(payload, dict):
        tasks = payload.get("tasks")
        if not isinstance(tasks, list):
            raise ValidationError("Input JSON object must contain a 'tasks' list")
        in_flight_surfaces = payload.get("in_flight_surfaces", [])
        in_flight_subsystems = payload.get("in_flight_subsystems", [])
        in_flight_files = payload.get("in_flight_files", [])
        if (
            not isinstance(in_flight_surfaces, list)
            or not isinstance(in_flight_subsystems, list)
            or not isinstance(in_flight_files, list)
        ):
            raise ValidationError(
                "'in_flight_surfaces', 'in_flight_subsystems', and 'in_flight_files' must be lists"
            )
        return (
            tasks,
            [str(s) for s in in_flight_surfaces],
            [str(s) for s in in_flight_subsystems],
            list(in_flight_files),
        )

    raise ValidationError("Candidate input JSON must be a list of tasks or an object with 'tasks'")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Group candidate coding tasks by hotspot surface before wave dispatch."
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Path to hotspot-surfaces.json manifest.",
    )
    parser.add_argument(
        "--check-manifest",
        action="store_true",
        help="Validate the hotspot surface manifest and verify all concrete paths exist.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="Path to JSON file containing candidate tasks (list or {'tasks': [...]}).",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--in-flight-surface",
        action="append",
        default=[],
        help="Surface ID that already has an open in-flight PR (repeatable).",
    )
    parser.add_argument(
        "--in-flight-subsystem",
        action="append",
        default=[],
        help="Subsystem ('z80', 'web', or 'ci-governance') with an open in-flight PR (repeatable).",
    )
    parser.add_argument(
        "--in-flight-file",
        action="append",
        default=[],
        help="Repository-relative file path modified by an open in-flight PR (repeatable).",
    )
    parser.add_argument(
        "--max-tasks-per-block",
        type=int,
        default=None,
        help="Override maximum number of tasks grouped into a single work block.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        manifest = load_manifest(args.manifest)
    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.check_manifest:
        missing = validate_manifest_paths(manifest, REPO_ROOT)
        if missing:
            print(
                f"ERROR: Hotspot manifest references missing repository paths: {', '.join(missing)}",
                file=sys.stderr,
            )
            return 1
        print(
            f"OK: Manifest v{manifest.version} valid ({len(manifest.surfaces)} surfaces verified)."
        )
        if args.input is None:
            return 0

    if args.input is None:
        parser.error("Either --check-manifest or --input must be provided.")

    try:
        (
            raw_tasks,
            file_in_flight_surfaces,
            file_in_flight_subsystems,
            file_in_flight_files,
        ) = _load_candidate_input(args.input)
        tagged_tasks = validate_and_tag_tasks(raw_tasks, manifest)
        plan = plan_wave(
            tagged_tasks,
            manifest,
            in_flight_surfaces=[*file_in_flight_surfaces, *args.in_flight_surface],
            in_flight_subsystems=[*file_in_flight_subsystems, *args.in_flight_subsystem],
            in_flight_files=[*file_in_flight_files, *args.in_flight_file],
            max_tasks_per_block=args.max_tasks_per_block,
        )
    except ValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(plan.to_dict(), indent=2))
    else:
        print(render_markdown(plan), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
