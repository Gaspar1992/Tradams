"""Unit tests for scripts/wave_dispatch_planner.py and docs/workflow/hotspot-surfaces.json."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "wave_dispatch_planner.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "workflow" / "hotspot-surfaces.json"
PROTOCOL_PATH = REPO_ROOT / "docs" / "workflow" / "wave-dispatch-protocol.md"


def _load_module():
    spec = importlib.util.spec_from_file_location("wave_dispatch_planner", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


wdp = _load_module()


def test_manifest_and_protocol_exist_and_cover_top_colliding_files() -> None:
    assert MANIFEST_PATH.is_file()
    assert PROTOCOL_PATH.is_file()

    manifest = wdp.load_manifest(MANIFEST_PATH)
    assert wdp.validate_manifest_paths(manifest, REPO_ROOT) == []

    required_files = [
        "web/src/pages/index.astro",
        "web/src/utils/virtualGamepad.ts",
        "TradAms/src/entities/enemies.s",
        "TradAms/src/entities/enemy_render.s",
        "TradAms/tests/core/test_performance_stress.py",
        "TradAms/cfg/build_config.mk",
    ]
    for file_path in required_files:
        matched = wdp.match_file_to_surfaces(file_path, manifest)
        assert matched, f"Expected {file_path} to map to a registered hotspot surface"
        assert all(s.concurrency_cap == 1 for s in matched)

    # Disjoint files must NOT be bundled into shared hotspot surfaces.
    assert wdp.match_file_to_surfaces("web/src/utils/controlsConfig.ts", manifest) == []
    assert wdp.match_file_to_surfaces("TradAms/src/bosses/snake.s", manifest) == []


def test_validation_requires_target_files_or_surfaces_and_consistent_subsystem() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)

    with pytest.raises(wdp.ValidationError, match="target_files"):
        wdp.validate_and_tag_tasks(
            [{"id": "t1", "title": "Missing targets", "loop": "perf", "subsystem": "z80"}],
            manifest,
        )

    with pytest.raises(wdp.ValidationError, match="unknown surface"):
        wdp.validate_and_tag_tasks(
            [
                {
                    "id": "t2",
                    "title": "Bad surface",
                    "loop": "perf",
                    "subsystem": "z80",
                    "surfaces": ["does-not-exist"],
                }
            ],
            manifest,
        )

    with pytest.raises(wdp.ValidationError, match="belongs to subsystem"):
        wdp.validate_and_tag_tasks(
            [
                {
                    "id": "t3",
                    "title": "Cross-subsystem target",
                    "loop": "a11y",
                    "subsystem": "web",
                    "target_files": ["TradAms/src/entities/enemies.s"],
                }
            ],
            manifest,
        )


def test_groups_overlapping_hotspot_tasks_and_keeps_disjoint_parallel() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        # Two web tasks colliding on index.astro from different loops -> 1 cross-loop block
        {
            "id": "a11y-1",
            "title": "Add landmark labels to play page",
            "loop": "accessibility",
            "subsystem": "web",
            "target_files": ["web/src/pages/index.astro"],
        },
        {
            "id": "perf-web-1",
            "title": "Defer non-critical play page script",
            "loop": "performance",
            "subsystem": "web",
            "target_files": ["web/src/pages/index.astro"],
        },
        # Three Z80 tasks colliding on test_performance_stress.py from same loop -> 1 single-loop block
        {
            "id": "perf-z80-1",
            "title": "Add enemy wave stress scenario",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/tests/core/test_performance_stress.py"],
        },
        {
            "id": "perf-z80-2",
            "title": "Assert bullet loop cycle ceiling",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/tests/core/test_performance_stress.py"],
        },
        # Two Z80 tasks colliding on enemies.s -> 1 block
        {
            "id": "health-z80-1",
            "title": "Deduplicate enemy timer mask helper",
            "loop": "code-health",
            "subsystem": "z80",
            "target_files": ["TradAms/src/entities/enemies.s"],
        },
        {
            "id": "perf-z80-3",
            "title": "Unroll enemy active slot scan",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/src/entities/enemies.s"],
        },
        # Disjoint tasks -> must stay parallel in separate blocks
        {
            "id": "web-disjoint",
            "title": "Refine keybinding defaults",
            "loop": "competitor-parity",
            "subsystem": "web",
            "target_files": ["web/src/utils/controlsConfig.ts"],
        },
        {
            "id": "z80-disjoint",
            "title": "Tighten snake boss turn check",
            "loop": "code-health",
            "subsystem": "z80",
            "target_files": ["TradAms/src/bosses/snake.s"],
        },
    ]

    tagged = wdp.validate_and_tag_tasks(raw_tasks, manifest)
    plan = wdp.plan_wave(tagged, manifest)

    assert len(plan.next_wave_queue) == 0
    assert len(plan.post_wave_queue) == 0
    assert len(plan.active_wave_blocks) == 5

    # Verify each tracked hotspot surface appears in at most 1 active block.
    surface_counts: dict[str, int] = {}
    for blk in plan.active_wave_blocks:
        for surf in blk.hotspot_surfaces:
            surface_counts[surf] = surface_counts.get(surf, 0) + 1
    assert surface_counts == {
        "web-play-index": 1,
        "z80-perf-stress-tests": 1,
        "z80-enemies-core": 1,
    }

    # Verify cross-loop approval gating.
    by_surface = {
        blk.hotspot_surfaces[0]: blk
        for blk in plan.active_wave_blocks
        if blk.hotspot_surfaces
    }
    assert by_surface["web-play-index"].requires_maintainer_approval is True
    assert by_surface["web-play-index"].loops == ("accessibility", "performance")
    assert by_surface["z80-perf-stress-tests"].requires_maintainer_approval is False
    assert by_surface["z80-enemies-core"].requires_maintainer_approval is True
    assert plan.requires_maintainer_approval is True

    # Verify disjoint tasks remain in separate parallel blocks.
    disjoint_blocks = [b for b in plan.active_wave_blocks if not b.hotspot_surfaces]
    assert len(disjoint_blocks) == 2
    assert {b.isolated_files for b in disjoint_blocks} == {
        ("web/src/utils/controlsConfig.ts",),
        ("TradAms/src/bosses/snake.s",),
    }


def test_behavioral_conflict_and_block_size_cap_queue_to_next_wave() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        {
            "id": "e1",
            "title": "Rewrite enemy AI state table",
            "loop": "performance",
            "subsystem": "z80",
            "priority": "P0",
            "target_files": ["TradAms/src/entities/enemies.s"],
            "conflicts_with": ["e2"],
        },
        {
            "id": "e2",
            "title": "Refactor enemy AI jump table",
            "loop": "code-health",
            "subsystem": "z80",
            "priority": "P1",
            "target_files": ["TradAms/src/entities/enemies.s"],
        },
        {
            "id": "e3",
            "title": "Cleanup enemy constants comments",
            "loop": "code-health",
            "subsystem": "z80",
            "priority": "P2",
            "target_files": ["TradAms/src/entities/enemy_constants.inc"],
        },
        {
            "id": "e4",
            "title": "Extra enemy cleanup overflowing max_tasks_per_block=2",
            "loop": "code-health",
            "subsystem": "z80",
            "priority": "P3",
            "target_files": ["TradAms/src/entities/enemy_combat.s"],
        },
    ]

    tagged = wdp.validate_and_tag_tasks(raw_tasks, manifest)
    plan = wdp.plan_wave(tagged, manifest, max_tasks_per_block=2)

    assert len(plan.active_wave_blocks) == 1
    assert [t.id for t in plan.active_wave_blocks[0].tasks] == ["e1", "e3"]

    queued_by_id = {q.task.id: q for q in plan.next_wave_queue}
    assert set(queued_by_id) == {"e2", "e4"}
    assert queued_by_id["e2"].reason == "behavioral_conflict"
    assert queued_by_id["e4"].reason == "block_size_cap"


def test_in_flight_surface_defers_new_tasks_on_that_surface() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        {
            "id": "gp-1",
            "title": "Add haptic toggle to virtual gamepad",
            "loop": "competitor-parity",
            "subsystem": "web",
            "target_files": ["web/src/utils/virtualGamepad.ts"],
        },
        {
            "id": "cfg-1",
            "title": "Add preset to controlsConfig",
            "loop": "competitor-parity",
            "subsystem": "web",
            "target_files": ["web/src/utils/controlsConfig.ts"],
        },
    ]

    tagged = wdp.validate_and_tag_tasks(raw_tasks, manifest)
    plan = wdp.plan_wave(tagged, manifest, in_flight_surfaces=["web-virtual-gamepad"])

    assert len(plan.active_wave_blocks) == 1
    assert plan.active_wave_blocks[0].tasks[0].id == "cfg-1"
    assert len(plan.next_wave_queue) == 1
    assert plan.next_wave_queue[0].task.id == "gp-1"
    assert plan.next_wave_queue[0].reason == "in_flight_surface_cap"


def test_headroom_floor_edit_held_post_wave_when_z80_active_and_released_when_clear() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    z80_and_headroom = [
        {
            "id": "z80-feat",
            "title": "Pack sprites to free Low-RAM",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/src/entities/enemy_render.s"],
        },
        {
            "id": "headroom-raise",
            "title": "Raise LOW_RAM_HEADROOM_MIN after wave",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/cfg/build_config.mk"],
        },
        {
            "id": "web-only",
            "title": "Improve index.astro contrast",
            "loop": "accessibility",
            "subsystem": "web",
            "target_files": ["web/src/pages/index.astro"],
        },
    ]

    tagged = wdp.validate_and_tag_tasks(z80_and_headroom, manifest)
    plan_with_z80 = wdp.plan_wave(tagged, manifest)

    assert len(plan_with_z80.post_wave_queue) == 1
    assert plan_with_z80.post_wave_queue[0].task.id == "headroom-raise"
    assert plan_with_z80.post_wave_queue[0].reason == "post_wave_headroom_gate"
    assert "STRICT_HEADROOM_FLOOR=1 check-ceiling" in plan_with_z80.post_wave_queue[0].details
    assert all(
        "z80-build-headroom-config" not in blk.hotspot_surfaces
        for blk in plan_with_z80.active_wave_blocks
    )

    # Also held if Z80 PR is already in flight even with no new Z80 wave tasks.
    headroom_only = wdp.validate_and_tag_tasks(z80_and_headroom[1:], manifest)
    plan_in_flight_z80 = wdp.plan_wave(headroom_only, manifest, in_flight_subsystems=["z80"])
    assert len(plan_in_flight_z80.post_wave_queue) == 1
    assert plan_in_flight_z80.post_wave_queue[0].task.id == "headroom-raise"

    # Released into a dedicated post-wave block when no Z80 wave or in-flight tasks exist.
    plan_clear_z80 = wdp.plan_wave(headroom_only, manifest)
    assert len(plan_clear_z80.post_wave_queue) == 0
    post_blocks = [b for b in plan_clear_z80.active_wave_blocks if b.phase == "post_wave"]
    assert len(post_blocks) == 1
    assert post_blocks[0].tasks[0].id == "headroom-raise"
    assert post_blocks[0].hotspot_surfaces == ("z80-build-headroom-config",)


def test_cli_check_manifest_and_json_markdown_outputs(tmp_path: Path) -> None:
    check_res = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--check-manifest"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert check_res.returncode == 0, check_res.stderr
    assert "OK: Manifest" in check_res.stdout

    input_file = tmp_path / "candidates.json"
    input_file.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "w1",
                        "title": "Fix toolbar focus order",
                        "loop": "accessibility",
                        "subsystem": "web",
                        "target_files": ["web/src/pages/index.astro"],
                    },
                    {
                        "id": "w2",
                        "title": "Preconnect CDN hint on index",
                        "loop": "performance",
                        "subsystem": "web",
                        "target_files": ["web/src/pages/index.astro"],
                    },
                    {
                        "id": "z1",
                        "title": "Optimize enemy render loop",
                        "loop": "performance",
                        "subsystem": "z80",
                        "target_files": ["TradAms/src/entities/enemy_render.s"],
                    },
                    {
                        "id": "z2",
                        "title": "Raise LOW_RAM_HEADROOM_MIN floor",
                        "loop": "performance",
                        "subsystem": "z80",
                        "target_files": ["TradAms/cfg/build_config.mk"],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    json_res = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(input_file), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert json_res.returncode == 0, json_res.stderr
    payload = json.loads(json_res.stdout)
    assert payload["summary"]["active_wave_blocks"] == 2
    assert payload["summary"]["post_wave_queued_tasks"] == 1
    assert payload["summary"]["requires_maintainer_approval"] is True

    md_res = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(input_file), "--format", "markdown"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert md_res.returncode == 0, md_res.stderr
    assert "# Wave Dispatch Grouping Summary" in md_res.stdout
    assert "REQUIRED (cross-loop)" in md_res.stdout
    assert "Post-Wave Queue" in md_res.stdout


def test_manifest_covers_expanded_z80_and_ci_governance_surfaces() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    assert "ci-governance" in manifest.subsystems
    assert wdp.validate_manifest_paths(manifest, REPO_ROOT) == []

    new_z80_files = [
        "TradAms/src/entities/hazards.s",
        "TradAms/src/world/room.s",
        "TradAms/src/world/door.s",
        "TradAms/src/core/Tools.s",
    ]
    for file_path in new_z80_files:
        matched = wdp.match_file_to_surfaces(file_path, manifest)
        assert matched, f"Expected {file_path} to map to a registered Z80 hotspot surface"
        assert all(s.subsystem == "z80" and s.phase == "wave" and s.concurrency_cap == 1 for s in matched)

    ci_gov_files = [
        ".github/workflows/ci.yml",
        ".github/workflows/pages.yml",
        "AGENTS.md",
        "docs/README.md",
    ]
    for file_path in ci_gov_files:
        matched = wdp.match_file_to_surfaces(file_path, manifest)
        assert matched, f"Expected {file_path} to map to a registered ci-governance hotspot surface"
        assert all(
            s.subsystem == "ci-governance" and s.phase == "wave" and s.concurrency_cap == 1
            for s in matched
        )


def test_infer_subsystem_from_path_maps_ci_governance_and_preserves_existing() -> None:
    assert wdp.infer_subsystem_from_path("web/src/pages/index.astro") == "web"
    assert wdp.infer_subsystem_from_path("TradAms/src/entities/hazards.s") == "z80"
    assert wdp.infer_subsystem_from_path(".github/workflows/ci.yml") == "ci-governance"
    assert wdp.infer_subsystem_from_path(".github/workflows/pages.yml") == "ci-governance"
    assert wdp.infer_subsystem_from_path("AGENTS.md") == "ci-governance"
    assert wdp.infer_subsystem_from_path("docs/README.md") == "ci-governance"
    assert wdp.infer_subsystem_from_path("scripts/wave_dispatch_planner.py") == "ci-governance"
    assert wdp.infer_subsystem_from_path("README.md") is None


def test_ci_governance_tasks_group_by_surface_and_enforce_concurrency_cap() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        {
            "id": "ci-1",
            "title": "Add headroom guardrail to ci.yml",
            "loop": "stability",
            "subsystem": "ci-governance",
            "target_files": [".github/workflows/ci.yml"],
        },
        {
            "id": "ci-2",
            "title": "Pin action SHA in pages.yml",
            "loop": "security",
            "subsystem": "ci-governance",
            "target_files": [".github/workflows/pages.yml"],
        },
        {
            "id": "docs-1",
            "title": "Update AGENTS.md hotspot list",
            "loop": "code-health",
            "subsystem": "ci-governance",
            "target_files": ["AGENTS.md"],
        },
        {
            "id": "docs-2",
            "title": "Add governance link to docs/README.md",
            "loop": "code-health",
            "subsystem": "ci-governance",
            "target_files": ["docs/README.md"],
        },
        {
            "id": "z80-room-1",
            "title": "Optimize draw_room_tile",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/src/world/room.s"],
        },
        {
            "id": "z80-door-1",
            "title": "Deduplicate secret-wall crack helper",
            "loop": "code-health",
            "subsystem": "z80",
            "target_files": ["TradAms/src/world/door.s"],
        },
    ]

    tagged = wdp.validate_and_tag_tasks(raw_tasks, manifest)
    plan = wdp.plan_wave(tagged, manifest)

    assert len(plan.next_wave_queue) == 0
    assert len(plan.active_wave_blocks) == 3

    by_surface = {blk.hotspot_surfaces[0]: blk for blk in plan.active_wave_blocks}
    assert set(by_surface) == {"ci-workflows", "ci-governance-docs", "z80-world-room-door"}
    assert [t.id for t in by_surface["ci-workflows"].tasks] == ["ci-1", "ci-2"]
    assert by_surface["ci-workflows"].requires_maintainer_approval is True
    assert [t.id for t in by_surface["ci-governance-docs"].tasks] == ["docs-1", "docs-2"]
    assert by_surface["ci-governance-docs"].requires_maintainer_approval is False
    assert [t.id for t in by_surface["z80-world-room-door"].tasks] == ["z80-room-1", "z80-door-1"]
    assert by_surface["z80-world-room-door"].requires_maintainer_approval is True


def test_cross_subsystem_mixing_tradams_with_github_or_docs_is_rejected() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)

    with pytest.raises(wdp.ValidationError, match="belongs to subsystem 'ci-governance'"):
        wdp.validate_and_tag_tasks(
            [
                {
                    "id": "mix-1",
                    "title": "Mix Z80 and CI workflow",
                    "loop": "stability",
                    "subsystem": "z80",
                    "target_files": [
                        "TradAms/src/entities/hazards.s",
                        ".github/workflows/ci.yml",
                    ],
                }
            ],
            manifest,
        )

    with pytest.raises(wdp.ValidationError, match="belongs to subsystem 'ci-governance'"):
        wdp.validate_and_tag_tasks(
            [
                {
                    "id": "mix-2",
                    "title": "Mix Z80 and docs",
                    "loop": "code-health",
                    "subsystem": "z80",
                    "target_files": [
                        "TradAms/src/core/Tools.s",
                        "docs/README.md",
                    ],
                }
            ],
            manifest,
        )

    with pytest.raises(wdp.ValidationError, match="belongs to subsystem 'z80'"):
        wdp.validate_and_tag_tasks(
            [
                {
                    "id": "mix-3",
                    "title": "Mix ci-governance and TradAms",
                    "loop": "code-health",
                    "subsystem": "ci-governance",
                    "target_files": [
                        "AGENTS.md",
                        "TradAms/src/world/room.s",
                    ],
                }
            ],
            manifest,
        )


def test_manifest_v1_2_0_covers_newly_registered_high_churn_files() -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    assert manifest.schema_version == "1.0"
    assert manifest.version == "1.2.0"
    assert len(manifest.surfaces) == 16
    assert wdp.validate_manifest_paths(manifest, REPO_ROOT) == []

    expected_surface_by_file = {
        "web/src/styles/virtualGamepad.css": ("web-virtual-gamepad", "web"),
        "TradAms/src/entities/player.s": ("z80-player-core", "z80"),
        "TradAms/tests/entities/test_vram_and_ai_integrity.py": (
            "z80-entity-integrity-tests",
            "z80",
        ),
        "web/src/utils/lazyStylesheet.ts": ("web-lazy-overlay-and-guide", "web"),
        "web/src/utils/guideDrawerClient.ts": ("web-lazy-overlay-and-guide", "web"),
        "web/src/utils/guideDrawerLazy.ts": ("web-lazy-overlay-and-guide", "web"),
        "web/tests/lazy-assets.test.mjs": ("web-lazy-overlay-and-guide", "web"),
        "web/tests/guide-drawer.test.mjs": ("web-lazy-overlay-and-guide", "web"),
        "web/src/utils/i18nPlay.ts": ("web-i18n-play", "web"),
        "web/tests/i18n.test.mjs": ("web-i18n-play", "web"),
    }
    assert len(expected_surface_by_file) == 10

    for file_path, (expected_surface, expected_subsystem) in expected_surface_by_file.items():
        matched = wdp.match_file_to_surfaces(file_path, manifest)
        assert [s.id for s in matched] == [expected_surface], (
            f"Expected {file_path} to match {expected_surface!r}, got {[s.id for s in matched]}"
        )
        assert matched[0].subsystem == expected_subsystem
        assert matched[0].phase == "wave"
        assert matched[0].concurrency_cap == 1

    # Disjoint files must remain unregistered for parallel dispatch.
    assert wdp.match_file_to_surfaces("web/src/utils/controlsConfig.ts", manifest) == []
    assert wdp.match_file_to_surfaces("TradAms/src/bosses/snake.s", manifest) == []


def test_in_flight_file_defers_unregistered_file_via_api_json_and_cli(tmp_path: Path) -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        {
            "id": "ctrl-1",
            "title": "Update default controls preset",
            "loop": "competitor-parity",
            "subsystem": "web",
            "target_files": ["web/src/utils/controlsConfig.ts"],
        },
        {
            "id": "snake-1",
            "title": "Adjust snake boss movement check",
            "loop": "code-health",
            "subsystem": "z80",
            "target_files": ["TradAms/src/bosses/snake.s"],
        },
    ]

    # Direct API call with normalized path prefix.
    tagged = wdp.validate_and_tag_tasks(raw_tasks, manifest)
    plan = wdp.plan_wave(
        tagged,
        manifest,
        in_flight_files=["./web/src/utils/controlsConfig.ts"],
    )
    assert plan.in_flight_files == ("web/src/utils/controlsConfig.ts",)
    assert plan.in_flight_subsystems == ("web",)
    assert len(plan.active_wave_blocks) == 1
    assert plan.active_wave_blocks[0].tasks[0].id == "snake-1"
    assert len(plan.next_wave_queue) == 1
    assert plan.next_wave_queue[0].task.id == "ctrl-1"
    assert plan.next_wave_queue[0].reason == "in_flight_file_cap"

    plan_dict = plan.to_dict()
    assert plan_dict["in_flight_files"] == ["web/src/utils/controlsConfig.ts"]
    md = wdp.render_markdown(plan)
    assert "files=['web/src/utils/controlsConfig.ts']" in md

    # JSON in_flight_files via CLI.
    json_input = tmp_path / "candidates_in_flight_files.json"
    json_input.write_text(
        json.dumps(
            {
                "in_flight_files": ["web/src/utils/controlsConfig.ts"],
                "tasks": raw_tasks,
            }
        ),
        encoding="utf-8",
    )
    res_json = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(json_input), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_json.returncode == 0, res_json.stderr
    payload = json.loads(res_json.stdout)
    assert payload["in_flight_files"] == ["web/src/utils/controlsConfig.ts"]
    assert len(payload["active_wave_blocks"]) == 1
    assert payload["active_wave_blocks"][0]["task_ids"] == ["snake-1"]
    assert len(payload["next_wave_queue"]) == 1
    assert payload["next_wave_queue"][0]["task_id"] == "ctrl-1"
    assert payload["next_wave_queue"][0]["reason"] == "in_flight_file_cap"

    # CLI --in-flight-file flag.
    cli_input = tmp_path / "candidates_cli.json"
    cli_input.write_text(json.dumps({"tasks": raw_tasks}), encoding="utf-8")
    res_cli = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--input",
            str(cli_input),
            "--in-flight-file",
            "web/src/utils/controlsConfig.ts",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_cli.returncode == 0, res_cli.stderr
    cli_payload = json.loads(res_cli.stdout)
    assert cli_payload["in_flight_files"] == ["web/src/utils/controlsConfig.ts"]
    assert len(cli_payload["next_wave_queue"]) == 1
    assert cli_payload["next_wave_queue"][0]["task_id"] == "ctrl-1"
    assert cli_payload["next_wave_queue"][0]["reason"] == "in_flight_file_cap"


def test_in_flight_file_activates_registered_surface_and_z80_headroom_gate(tmp_path: Path) -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    raw_tasks = [
        {
            "id": "player-1",
            "title": "Tighten player jump check",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/src/entities/player.s"],
        },
        {
            "id": "headroom-1",
            "title": "Raise LOW_RAM_HEADROOM_MIN after wave",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/cfg/build_config.mk"],
        },
        {
            "id": "web-ok",
            "title": "Update controlsConfig defaults",
            "loop": "competitor-parity",
            "subsystem": "web",
            "target_files": ["web/src/utils/controlsConfig.ts"],
        },
    ]

    # Case 1: Registered Z80 file via CLI --in-flight-file blocks matched surface AND headroom gate.
    input_file = tmp_path / "registered_z80.json"
    input_file.write_text(json.dumps({"tasks": raw_tasks}), encoding="utf-8")
    res_reg = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--input",
            str(input_file),
            "--in-flight-file",
            "TradAms/src/entities/player.s",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_reg.returncode == 0, res_reg.stderr
    reg_payload = json.loads(res_reg.stdout)
    assert "z80-player-core" in reg_payload["in_flight_surfaces"]
    assert "z80" in reg_payload["in_flight_subsystems"]
    assert reg_payload["in_flight_files"] == ["TradAms/src/entities/player.s"]
    assert [b["task_ids"] for b in reg_payload["active_wave_blocks"]] == [["web-ok"]]
    assert len(reg_payload["next_wave_queue"]) == 1
    assert reg_payload["next_wave_queue"][0]["task_id"] == "player-1"
    assert reg_payload["next_wave_queue"][0]["reason"] == "in_flight_surface_cap"
    assert len(reg_payload["post_wave_queue"]) == 1
    assert reg_payload["post_wave_queue"][0]["task_id"] == "headroom-1"
    assert reg_payload["post_wave_queue"][0]["reason"] == "post_wave_headroom_gate"

    # Case 2: Unregistered Z80 file via --in-flight-file still activates the post-wave headroom gate.
    unregistered_z80_tasks = [
        {
            "id": "snake-1",
            "title": "Adjust snake boss hit window",
            "loop": "code-health",
            "subsystem": "z80",
            "target_files": ["TradAms/src/bosses/snake.s"],
        },
        {
            "id": "headroom-2",
            "title": "Raise LOW_RAM_HEADROOM_MIN after wave",
            "loop": "performance",
            "subsystem": "z80",
            "target_files": ["TradAms/cfg/build_config.mk"],
        },
    ]
    unreg_input = tmp_path / "unregistered_z80.json"
    unreg_input.write_text(json.dumps({"tasks": unregistered_z80_tasks}), encoding="utf-8")
    res_unreg = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--input",
            str(unreg_input),
            "--in-flight-file",
            "TradAms/src/bosses/snake.s",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_unreg.returncode == 0, res_unreg.stderr
    unreg_payload = json.loads(res_unreg.stdout)
    assert unreg_payload["in_flight_surfaces"] == []
    assert unreg_payload["in_flight_subsystems"] == ["z80"]
    assert unreg_payload["in_flight_files"] == ["TradAms/src/bosses/snake.s"]
    assert unreg_payload["active_wave_blocks"] == []
    assert len(unreg_payload["next_wave_queue"]) == 1
    assert unreg_payload["next_wave_queue"][0]["task_id"] == "snake-1"
    assert unreg_payload["next_wave_queue"][0]["reason"] == "in_flight_file_cap"
    assert len(unreg_payload["post_wave_queue"]) == 1
    assert unreg_payload["post_wave_queue"][0]["task_id"] == "headroom-2"
    assert unreg_payload["post_wave_queue"][0]["reason"] == "post_wave_headroom_gate"

    # Case 3: Registered web file via in_flight_files blocks sibling file on the same surface.
    web_tasks = wdp.validate_and_tag_tasks(
        [
            {
                "id": "guide-1",
                "title": "Update guide drawer client",
                "loop": "accessibility",
                "subsystem": "web",
                "target_files": ["web/src/utils/guideDrawerClient.ts"],
            }
        ],
        manifest,
    )
    web_plan = wdp.plan_wave(
        web_tasks,
        manifest,
        in_flight_files=["web/tests/lazy-assets.test.mjs"],
    )
    assert "web-lazy-overlay-and-guide" in web_plan.in_flight_surfaces
    assert web_plan.active_wave_blocks == ()
    assert len(web_plan.next_wave_queue) == 1
    assert web_plan.next_wave_queue[0].task.id == "guide-1"
    assert web_plan.next_wave_queue[0].reason == "in_flight_surface_cap"


def test_in_flight_files_rejects_empty_and_traversal_paths(tmp_path: Path) -> None:
    manifest = wdp.load_manifest(MANIFEST_PATH)
    tagged = wdp.validate_and_tag_tasks(
        [
            {
                "id": "ok-1",
                "title": "Update controlsConfig",
                "loop": "code-health",
                "subsystem": "web",
                "target_files": ["web/src/utils/controlsConfig.ts"],
            }
        ],
        manifest,
    )

    for bad_path in ("", "   ", "./", "../etc/passwd", "TradAms/../secret.s"):
        with pytest.raises(wdp.ValidationError):
            wdp.plan_wave(tagged, manifest, in_flight_files=[bad_path])

    bad_json = tmp_path / "bad_in_flight.json"
    bad_json.write_text(
        json.dumps(
            {
                "in_flight_files": "web/src/utils/controlsConfig.ts",
                "tasks": [
                    {
                        "id": "ok-1",
                        "title": "Update controlsConfig",
                        "loop": "code-health",
                        "subsystem": "web",
                        "target_files": ["web/src/utils/controlsConfig.ts"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    res_bad_type = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--input", str(bad_json)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_bad_type.returncode == 1
    assert "in_flight_files" in res_bad_type.stderr

    ok_json = tmp_path / "ok_tasks.json"
    ok_json.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "ok-1",
                        "title": "Update controlsConfig",
                        "loop": "code-health",
                        "subsystem": "web",
                        "target_files": ["web/src/utils/controlsConfig.ts"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    for bad_cli_path in ("", "../outside.txt"):
        res_bad_cli = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--input",
                str(ok_json),
                "--in-flight-file",
                bad_cli_path,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_bad_cli.returncode == 1
        assert "ERROR:" in res_bad_cli.stderr


