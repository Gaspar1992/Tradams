#!/usr/bin/env python3
"""Pull request guardrail for LOW_RAM_HEADROOM_MIN increases in TradAms/cfg/build_config.mk.

Blocks pull requests that increase LOW_RAM_HEADROOM_MIN (for DEBUG=0 or DEBUG=1)
while also modifying any file under TradAms/src/. Dedicated post-wave PRs that
only update TradAms/cfg/build_config.mk (without TradAms/src/** changes), as well
as PRs that lower or leave LOW_RAM_HEADROOM_MIN unchanged, are allowed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

BUILD_CONFIG_PATH = "TradAms/cfg/build_config.mk"
TRADAMS_SRC_PREFIX = "TradAms/src/"

_ASSIGNMENT_RE = re.compile(r"^\s*LOW_RAM_HEADROOM_MIN\s*(?:\?=|:=|=)\s*(.+?)\s*$")
_IF_FILTER_RE = re.compile(
    r"^\$\(\s*if\s+\$\(\s*filter\s+(0|1)\s*,\s*\$\(\s*DEBUG\s*\)\s*\)\s*,\s*([^,]+?)\s*,\s*([^)]+?)\s*\)$"
)


def _run_git(args: Sequence[str], repo_root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )


def _strip_makefile_comment(line: str) -> str:
    return line.split("#", 1)[0].strip()


def extract_headroom_assignment(content: str) -> str | None:
    """Return the active LOW_RAM_HEADROOM_MIN RHS expression from build_config.mk."""
    result: str | None = None
    for raw_line in content.splitlines():
        cleaned = _strip_makefile_comment(raw_line)
        if not cleaned:
            continue
        match = _ASSIGNMENT_RE.match(cleaned)
        if match:
            result = match.group(1).strip()
    return result


def parse_headroom_floors(expr: str) -> dict[str, int]:
    """Parse LOW_RAM_HEADROOM_MIN RHS expression into DEBUG=0 and DEBUG=1 integer floors."""
    cleaned = expr.strip()
    if_match = _IF_FILTER_RE.match(cleaned)
    if if_match:
        matched_debug = if_match.group(1)
        then_val = int(if_match.group(2).strip(), 0)
        else_val = int(if_match.group(3).strip(), 0)
        if matched_debug == "0":
            return {"DEBUG=0": then_val, "DEBUG=1": else_val}
        return {"DEBUG=0": else_val, "DEBUG=1": then_val}

    try:
        scalar = int(cleaned, 0)
    except ValueError as exc:
        raise ValueError(
            f"Unable to parse LOW_RAM_HEADROOM_MIN expression: {expr!r}"
        ) from exc
    return {"DEBUG=0": scalar, "DEBUG=1": scalar}


def check_guardrail(base_sha: str, head_sha: str, repo_root: Path) -> tuple[bool, str]:
    """Inspect git diff between base_sha and head_sha and enforce the headroom floor rule."""
    if not base_sha or not head_sha:
        return False, "ERROR: Both --base and --head commit SHAs are required."

    for label, sha in (("base", base_sha), ("head", head_sha)):
        verify = _run_git(["cat-file", "-e", f"{sha}^{{commit}}"], repo_root)
        if verify.returncode != 0:
            return False, f"ERROR: Unable to resolve PR {label} commit {sha!r}."

    diff_res = _run_git(
        ["-c", "core.quotepath=false", "diff", "--name-only", "--no-renames", f"{base_sha}...{head_sha}"],
        repo_root,
    )
    if diff_res.returncode != 0:
        return False, f"ERROR: git diff failed: {diff_res.stderr.strip()}"

    changed_files = [line.strip() for line in diff_res.stdout.splitlines() if line.strip()]
    build_config_changed = BUILD_CONFIG_PATH in changed_files
    src_changes = [f for f in changed_files if f.startswith(TRADAMS_SRC_PREFIX)]

    if not build_config_changed:
        return True, f"OK: {BUILD_CONFIG_PATH} was not modified."

    if not src_changes:
        return (
            True,
            (
                f"OK: {BUILD_CONFIG_PATH} changed without any {TRADAMS_SRC_PREFIX}** edits "
                "(dedicated post-wave PR allowed)."
            ),
        )

    merge_base_res = _run_git(["merge-base", base_sha, head_sha], repo_root)
    effective_base = merge_base_res.stdout.strip() if merge_base_res.returncode == 0 else base_sha

    base_show = _run_git(["show", f"{effective_base}:{BUILD_CONFIG_PATH}"], repo_root)
    head_show = _run_git(["show", f"{head_sha}:{BUILD_CONFIG_PATH}"], repo_root)
    if base_show.returncode != 0 or head_show.returncode != 0:
        return (
            False,
            f"ERROR: Failed to read {BUILD_CONFIG_PATH} at base ({effective_base}) or head ({head_sha}).",
        )

    base_expr = extract_headroom_assignment(base_show.stdout)
    head_expr = extract_headroom_assignment(head_show.stdout)

    if base_expr == head_expr:
        return True, "OK: LOW_RAM_HEADROOM_MIN is unchanged."

    if base_expr is None or head_expr is None:
        return (
            False,
            (
                f"ERROR: LOW_RAM_HEADROOM_MIN definition missing in {BUILD_CONFIG_PATH} "
                f"(base={base_expr!r}, head={head_expr!r}). See CONTRIBUTING.md."
            ),
        )

    try:
        base_floors = parse_headroom_floors(base_expr)
        head_floors = parse_headroom_floors(head_expr)
    except ValueError as exc:
        return False, f"ERROR: {exc}. See CONTRIBUTING.md."

    increases = [
        f"{mode}: {base_floors[mode]} -> {head_floors[mode]}"
        for mode in ("DEBUG=0", "DEBUG=1")
        if head_floors[mode] > base_floors[mode]
    ]
    if increases:
        sample_src = ", ".join(src_changes[:5])
        if len(src_changes) > 5:
            sample_src += f" (+{len(src_changes) - 5} more)"
        return (
            False,
            (
                "ERROR: This pull request increases LOW_RAM_HEADROOM_MIN in "
                f"{BUILD_CONFIG_PATH} ({'; '.join(increases)}) while also modifying "
                f"{TRADAMS_SRC_PREFIX}** ({sample_src}).\n"
                "Per CONTRIBUTING.md (Low-RAM Headroom Floor Guardrail), do not raise "
                "LOW_RAM_HEADROOM_MIN inside feature, bugfix, or refactor PRs. Revert "
                "the LOW_RAM_HEADROOM_MIN increase here and ship it in a dedicated "
                "post-wave PR after active Z80 PRs merge."
            ),
        )

    return (
        True,
        (
            "OK: LOW_RAM_HEADROOM_MIN was not increased "
            f"(DEBUG=0: {base_floors['DEBUG=0']} -> {head_floors['DEBUG=0']}, "
            f"DEBUG=1: {base_floors['DEBUG=1']} -> {head_floors['DEBUG=1']})."
        ),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Enforce post-wave LOW_RAM_HEADROOM_MIN guardrail on pull requests."
    )
    parser.add_argument("--base", required=True, help="Pull request base commit SHA.")
    parser.add_argument("--head", required=True, help="Pull request head commit SHA.")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to the git repository root.",
    )
    args = parser.parse_args(argv)

    ok, message = check_guardrail(args.base, args.head, args.repo_root)
    stream = sys.stdout if ok else sys.stderr
    print(message, file=stream)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
