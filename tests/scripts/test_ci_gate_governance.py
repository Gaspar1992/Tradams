"""Unit tests for CI Gate governance drift check and Protect master ruleset sync."""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DRIFT_SCRIPT = REPO_ROOT / "scripts" / "check-ci-gate-drift.sh"
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync-protect-master-ruleset.sh"


def _copy_governance_files(dst_root: Path) -> None:
    for rel in (
        ".github/workflows/ci.yml",
        ".github/pull_request_template.md",
        "CONTRIBUTING.md",
    ):
        src = REPO_ROOT / rel
        dst = dst_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _make_fake_gh(tmp_path: Path, initial_ruleset: dict) -> tuple[Path, Path, Path]:
    state_file = tmp_path / "ruleset_state.json"
    log_file = tmp_path / "gh_calls.log"
    state_file.write_text(json.dumps(initial_ruleset), encoding="utf-8")

    fake_gh = tmp_path / "fake-gh"
    fake_gh.write_text(
        f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path

state_file = Path({str(state_file)!r})
log_file = Path({str(log_file)!r})

args = sys.argv[1:]
with log_file.open("a", encoding="utf-8") as fh:
    fh.write(" ".join(args) + "\\n")

if not args or args[0] != "api":
    sys.stderr.write("unexpected command\\n")
    sys.exit(2)

if "-X" in args and "PUT" in args:
    payload = json.loads(sys.stdin.read())
    current = json.loads(state_file.read_text(encoding="utf-8"))
    updated = {{
        **current,
        "name": payload["name"],
        "target": payload["target"],
        "enforcement": payload["enforcement"],
        "bypass_actors": payload["bypass_actors"],
        "conditions": payload["conditions"],
        "rules": payload["rules"],
    }}
    # Simulate GitHub API populating integration_id: null on status checks
    for rule in updated["rules"]:
        if rule.get("type") == "required_status_checks":
            checks = rule.get("parameters", {{}}).get("required_status_checks", [])
            rule["parameters"]["required_status_checks"] = [
                {{"context": c["context"], "integration_id": c.get("integration_id", None)}}
                for c in checks
            ]
    state_file.write_text(json.dumps(updated), encoding="utf-8")
    print(json.dumps(updated))
else:
    print(state_file.read_text(encoding="utf-8"))
""",
        encoding="utf-8",
    )
    fake_gh.chmod(fake_gh.stat().st_mode | stat.S_IXUSR)
    return fake_gh, state_file, log_file


def test_ci_gate_drift_check_passes_on_repository() -> None:
    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "OK:" in result.stdout


def test_ci_gate_drift_check_fails_when_pr_template_drops_ci_gate(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    pr_template = tmp_path / ".github" / "pull_request_template.md"
    pr_template.write_text(
        pr_template.read_text(encoding="utf-8").replace("CI Gate", "build-and-test"),
        encoding="utf-8",
    )

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "pull_request_template.md" in result.stderr


def test_ci_gate_drift_check_fails_when_contributing_drops_ci_gate_or_strict_policy(
    tmp_path: Path,
) -> None:
    _copy_governance_files(tmp_path)
    contributing = tmp_path / "CONTRIBUTING.md"
    original = contributing.read_text(encoding="utf-8")

    contributing.write_text(original.replace("CI Gate", "legacy-check"), encoding="utf-8")
    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "CONTRIBUTING.md" in result.stderr

    contributing.write_text(
        original.replace("strict_required_status_checks_policy", "strict_policy"),
        encoding="utf-8",
    )
    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "strict_required_status_checks_policy" in result.stderr


def test_ci_gate_drift_check_fails_when_workflow_drops_ci_gate_name(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    workflow = tmp_path / ".github" / "workflows" / "ci.yml"
    workflow.write_text(
        workflow.read_text(encoding="utf-8").replace("name: CI Gate", "name: Other Gate"),
        encoding="utf-8",
    )

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "ci.yml" in result.stderr


def test_sync_protect_master_ruleset_check_apply_and_idempotency(tmp_path: Path) -> None:
    initial_ruleset = {
        "id": 30408985,
        "name": "Protect master",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {
                "type": "pull_request",
                "parameters": {
                    "allowed_merge_methods": ["merge", "squash", "rebase"],
                    "required_approving_review_count": 0,
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": "build-and-test"}],
                },
            },
        ],
    }

    fake_gh, state_file, log_file = _make_fake_gh(tmp_path, initial_ruleset)
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    # 1. --check reports drift and does not mutate ruleset
    check_before = subprocess.run(
        [str(SYNC_SCRIPT), "--check"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert check_before.returncode != 0
    assert "DRIFT DETECTED" in check_before.stderr
    assert "PUT" not in log_file.read_text(encoding="utf-8")

    # 2. --apply updates required_status_checks and preserves all other fields/rules
    apply_first = subprocess.run(
        [str(SYNC_SCRIPT), "--apply"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert apply_first.returncode == 0, apply_first.stderr
    assert "UPDATED:" in apply_first.stdout

    updated = json.loads(state_file.read_text(encoding="utf-8"))
    assert updated["name"] == "Protect master"
    assert updated["target"] == "branch"
    assert updated["enforcement"] == "active"
    assert updated["bypass_actors"] == initial_ruleset["bypass_actors"]
    assert updated["conditions"] == initial_ruleset["conditions"]
    assert updated["rules"][0] == {"type": "deletion"}
    assert updated["rules"][1] == initial_ruleset["rules"][1]
    rsc_rule = updated["rules"][2]
    assert rsc_rule["type"] == "required_status_checks"
    assert rsc_rule["parameters"]["strict_required_status_checks_policy"] is True
    assert rsc_rule["parameters"]["do_not_enforce_on_create"] is False
    assert [c["context"] for c in rsc_rule["parameters"]["required_status_checks"]] == ["CI Gate"]

    # 3. --check now succeeds (exit 0) even with integration_id: null present
    check_after = subprocess.run(
        [str(SYNC_SCRIPT), "--check"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert check_after.returncode == 0, check_after.stderr
    assert "OK:" in check_after.stdout

    # 4. Second --apply is a no-op (idempotent, no extra PUT)
    put_count_before = log_file.read_text(encoding="utf-8").count("PUT")
    apply_second = subprocess.run(
        [str(SYNC_SCRIPT), "--apply"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert apply_second.returncode == 0, apply_second.stderr
    assert "already aligned" in apply_second.stdout
    assert log_file.read_text(encoding="utf-8").count("PUT") == put_count_before


def _make_failing_gh(tmp_path: Path, exit_code: int, stderr_message: str) -> Path:
    fake_gh = tmp_path / f"fake-gh-fail-{exit_code}"
    fake_gh.write_text(
        f"""#!/usr/bin/env python3
import sys

sys.stderr.write({stderr_message!r} + "\\n")
sys.exit({exit_code})
""",
        encoding="utf-8",
    )
    fake_gh.chmod(fake_gh.stat().st_mode | stat.S_IXUSR)
    return fake_gh


def _aligned_ruleset() -> dict:
    return {
        "id": 30408985,
        "name": "Protect master",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": "CI Gate", "integration_id": None}],
                },
            },
        ],
    }


def _drifted_ruleset() -> dict:
    return {
        "id": 30408985,
        "name": "Protect master",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [{"context": "build-and-test", "integration_id": None}],
                },
            },
        ],
    }


def test_ci_gate_drift_check_live_ruleset_aligned_passes(tmp_path: Path) -> None:
    fake_gh, _, log_file = _make_fake_gh(tmp_path, _aligned_ruleset())
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT), "--live-ruleset"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "OK: Ruleset 30408985" in result.stdout
    assert "OK: .github/workflows/ci.yml" in result.stdout
    assert "::warning" not in result.stdout
    assert "::error" not in result.stdout
    assert "api repos/Gaspar1992/Tradams/rulesets/30408985" in log_file.read_text(encoding="utf-8")


def test_ci_gate_drift_check_live_ruleset_drift_fails(tmp_path: Path) -> None:
    fake_gh, _, _ = _make_fake_gh(tmp_path, _drifted_ruleset())
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT), "--live-ruleset"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode != 0
    assert "DRIFT DETECTED:" in result.stderr
    assert "::error title=CI Gate live ruleset drift detected::" in result.stdout


def test_ci_gate_drift_check_live_ruleset_permission_denied_emits_warning(tmp_path: Path) -> None:
    for status_code, message in (
        (401, "gh: Bad credentials (HTTP 401)"),
        (403, "gh: Resource not accessible by integration (HTTP 403)"),
    ):
        case_dir = tmp_path / f"http-{status_code}"
        case_dir.mkdir()
        fake_gh = _make_failing_gh(case_dir, 1, message)
        env = {**os.environ, "GH_BIN": str(fake_gh)}

        # Direct sync script exits 3 on HTTP 401/403
        sync_res = subprocess.run(
            [str(SYNC_SCRIPT), "--check"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert sync_res.returncode == 3
        assert "PERMISSION DENIED:" in sync_res.stderr

        # Drift check emits visible GitHub Actions warning annotation and does not fail fork PRs
        drift_res = subprocess.run(
            [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT), "--live-ruleset"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert drift_res.returncode == 0, drift_res.stderr
        assert "::warning title=CI Gate live ruleset drift check skipped::" in drift_res.stdout
        assert "HTTP 401/403" in drift_res.stdout


def test_ci_gate_drift_check_permission_warning_does_not_mask_static_failure(tmp_path: Path) -> None:
    _copy_governance_files(tmp_path)
    pr_template = tmp_path / ".github" / "pull_request_template.md"
    pr_template.write_text(
        pr_template.read_text(encoding="utf-8").replace("CI Gate", "legacy-check"),
        encoding="utf-8",
    )
    fake_gh = _make_failing_gh(tmp_path, 1, "gh: Resource not accessible by integration (HTTP 403)")
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(tmp_path), "--live-ruleset"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode != 0
    assert "::warning title=CI Gate live ruleset drift check skipped::" in result.stdout
    assert "pull_request_template.md" in result.stderr


def test_ci_gate_drift_check_live_ruleset_unexpected_api_error_fails(tmp_path: Path) -> None:
    fake_gh = _make_failing_gh(tmp_path, 1, "gh: Internal Server Error (HTTP 500)")
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT), "--live-ruleset"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode != 0
    assert "::error title=CI Gate live ruleset drift check failed::" in result.stdout
    assert "::warning" not in result.stdout


def test_ci_gate_drift_check_skip_live_ruleset_stays_offline(tmp_path: Path) -> None:
    fake_gh = _make_failing_gh(tmp_path, 1, "gh: should not be called")
    env = {**os.environ, "GH_BIN": str(fake_gh)}

    result = subprocess.run(
        [str(DRIFT_SCRIPT), "--root", str(REPO_ROOT), "--skip-live-ruleset"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "OK:" in result.stdout


def test_workflows_wire_live_ruleset_drift_check_and_scheduled_audit() -> None:
    ci_workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "GH_TOKEN:" in ci_workflow
    assert "./scripts/check-ci-gate-drift.sh --live-ruleset" in ci_workflow

    audit_workflow_path = REPO_ROOT / ".github" / "workflows" / "governance-audit.yml"
    assert audit_workflow_path.is_file(), "Scheduled governance audit workflow must exist"
    audit_workflow = audit_workflow_path.read_text(encoding="utf-8")
    assert "schedule:" in audit_workflow
    assert "cron:" in audit_workflow
    assert "workflow_dispatch:" in audit_workflow
    assert "GH_TOKEN:" in audit_workflow
    assert "./scripts/check-ci-gate-drift.sh --live-ruleset" in audit_workflow

