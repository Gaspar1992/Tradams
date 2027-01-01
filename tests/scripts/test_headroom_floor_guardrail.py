"""Unit tests for scripts/check_headroom_floor_guardrail.py and .github/workflows/ci.yml wiring."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "check_headroom_floor_guardrail.py"
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"


def _load_module():
    spec = importlib.util.spec_from_file_location("check_headroom_floor_guardrail", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


guardrail = _load_module()


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_temp_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")

    build_cfg = repo / "TradAms" / "cfg" / "build_config.mk"
    build_cfg.parent.mkdir(parents=True)
    build_cfg.write_text(
        "LOW_RAM_CEILING       ?= 0x9700\n"
        "DEBUG                 ?= 0\n"
        "LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),800,550)\n"
        "# Guardrail: raise LOW_RAM_HEADROOM_MIN only in a dedicated post-wave PR (see CONTRIBUTING.md).\n",
        encoding="utf-8",
    )

    src_file = repo / "TradAms" / "src" / "entities" / "hazards.s"
    src_file.parent.mkdir(parents=True)
    src_file.write_text("; hazards baseline\n", encoding="utf-8")

    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")
    base_sha = _git(repo, "rev-parse", "HEAD")
    return repo, base_sha


def test_parse_headroom_floors_handles_if_filter_and_scalar() -> None:
    assert guardrail.parse_headroom_floors("$(if $(filter 0,$(DEBUG)),800,550)") == {
        "DEBUG=0": 800,
        "DEBUG=1": 550,
    }
    assert guardrail.parse_headroom_floors("$(if $(filter 1,$(DEBUG)),550,800)") == {
        "DEBUG=0": 800,
        "DEBUG=1": 550,
    }
    assert guardrail.parse_headroom_floors("900") == {"DEBUG=0": 900, "DEBUG=1": 900}
    with pytest.raises(ValueError, match="Unable to parse"):
        guardrail.parse_headroom_floors("$(unknown_macro)")


@pytest.mark.parametrize(
    ("new_line", "expected_mode"),
    [
        ("LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),850,550)\n", "DEBUG=0: 800 -> 850"),
        ("LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),800,600)\n", "DEBUG=1: 550 -> 600"),
        ("LOW_RAM_HEADROOM_MIN  ?= 900\n", "DEBUG=0: 800 -> 900"),
    ],
)
def test_fails_when_headroom_floor_increases_alongside_tradams_src_edit(
    tmp_path: Path, new_line: str, expected_mode: str
) -> None:
    repo, base_sha = _init_temp_repo(tmp_path)
    build_cfg = repo / "TradAms" / "cfg" / "build_config.mk"
    build_cfg.write_text(
        "LOW_RAM_CEILING       ?= 0x9700\n"
        "DEBUG                 ?= 0\n"
        + new_line
        + "# Guardrail: raise LOW_RAM_HEADROOM_MIN only in a dedicated post-wave PR.\n",
        encoding="utf-8",
    )
    (repo / "TradAms" / "src" / "entities" / "hazards.s").write_text(
        "; hazards updated\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "mixed floor bump and src edit")
    head_sha = _git(repo, "rev-parse", "HEAD")

    ok, msg = guardrail.check_guardrail(base_sha, head_sha, repo)
    assert ok is False
    assert expected_mode in msg
    assert "CONTRIBUTING.md" in msg
    assert "TradAms/src/entities/hazards.s" in msg


def test_allows_dedicated_post_wave_build_config_only_pr(tmp_path: Path) -> None:
    repo, base_sha = _init_temp_repo(tmp_path)
    build_cfg = repo / "TradAms" / "cfg" / "build_config.mk"
    build_cfg.write_text(
        "LOW_RAM_CEILING       ?= 0x9700\n"
        "DEBUG                 ?= 0\n"
        "LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),850,600)\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "dedicated post-wave floor bump")
    head_sha = _git(repo, "rev-parse", "HEAD")

    ok, msg = guardrail.check_guardrail(base_sha, head_sha, repo)
    assert ok is True
    assert "dedicated post-wave PR allowed" in msg


def test_allows_lowering_or_unchanged_floor_alongside_tradams_src_edit(tmp_path: Path) -> None:
    repo, base_sha = _init_temp_repo(tmp_path)
    build_cfg = repo / "TradAms" / "cfg" / "build_config.mk"
    build_cfg.write_text(
        "LOW_RAM_CEILING       ?= 0x9700\n"
        "DEBUG                 ?= 0\n"
        "LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),750,500)\n",
        encoding="utf-8",
    )
    (repo / "TradAms" / "src" / "entities" / "hazards.s").write_text(
        "; hazards updated\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "lower floor with src edit")
    lowered_sha = _git(repo, "rev-parse", "HEAD")

    ok_lowered, _ = guardrail.check_guardrail(base_sha, lowered_sha, repo)
    assert ok_lowered is True

    # Reset and test unchanged floor with unrelated build_config.mk edit
    _git(repo, "checkout", "-b", "unchanged-floor", base_sha)
    build_cfg.write_text(
        "LOW_RAM_CEILING       ?= 0x9700\n"
        "DEBUG                 ?= 0\n"
        "LOW_RAM_HEADROOM_MIN  ?= $(if $(filter 0,$(DEBUG)),800,550)\n"
        "# Unrelated comment update\n",
        encoding="utf-8",
    )
    (repo / "TradAms" / "src" / "entities" / "hazards.s").write_text(
        "; hazards updated again\n", encoding="utf-8"
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "unchanged floor with src edit")
    unchanged_sha = _git(repo, "rev-parse", "HEAD")

    ok_unchanged, msg_unchanged = guardrail.check_guardrail(base_sha, unchanged_sha, repo)
    assert ok_unchanged is True
    assert "unchanged" in msg_unchanged


def test_ci_workflow_wires_guardrail_into_ci_gate_and_preserves_ceiling_checks() -> None:
    content = CI_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "headroom-floor-guardrail:" in content
    assert "if: github.event_name == 'pull_request'" in content
    assert "scripts/check_headroom_floor_guardrail.py" in content
    assert "needs: [changes, headroom-floor-guardrail, build-and-test, web-test-and-build, workflow-guardrails]" in content
    assert "GUARDRAIL_RESULT: ${{ needs.headroom-floor-guardrail.result }}" in content
    assert "make -C TradAms DEBUG=1 STRICT_HEADROOM_FLOOR=1 check-ceiling" in content
    assert "make -C TradAms DEBUG=0 STRICT_HEADROOM_FLOOR=1 check-ceiling" in content
