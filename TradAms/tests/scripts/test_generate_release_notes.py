"""Unit tests for TradAms/scripts/generate_release_notes.py tag validation and CLI handling."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "generate_release_notes.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("generate_release_notes", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


grn = _load_module()


@pytest.mark.parametrize("tag", ["v0.0.1", "v1.2.3", "v10.20.30"])
def test_validate_tag_accepts_semver(tag: str) -> None:
    assert grn.validate_tag(tag) is True


@pytest.mark.parametrize(
    "tag",
    [
        "",
        "   ",
        "1.2.3",
        "v1.2",
        "v1.2.3.4",
        "v1.2.3-rc1",
        "v1.2.3\n",
        "--help",
        "--draft",
        "-v1.2.3",
        "-e",
        "../v1.2.3",
        "v1.2.3/../../etc/passwd",
        "releases/v1.2.3",
        "v1.2.3;echo pwned",
    ],
)
def test_validate_tag_rejects_invalid_values(tag: str) -> None:
    assert grn.validate_tag(tag) is False


def test_main_valid_tag_print_title(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    release_md = tmp_path / "v1-2-3.md"
    release_md.write_text('---\nversion: "v1.2.3"\ntitle: "Test Release"\n---\nBody text.\n', encoding="utf-8")

    rc = grn.main(["--print-title", "--release-md", str(release_md), "--", "v1.2.3"])

    assert rc == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "TradAms v1.2.3 — Test Release"
    assert captured.err == ""


def test_main_valid_tag_with_empty_and_valid_prev_tag(tmp_path: Path) -> None:
    release_md = tmp_path / "v1-2-3.md"
    release_md.write_text('---\nversion: "v1.2.3"\n---\nNotes body.\n', encoding="utf-8")
    out_initial = tmp_path / "initial.md"
    out_with_prev = tmp_path / "with_prev.md"

    rc_initial = grn.main(
        [
            "--release-md",
            str(release_md),
            "--benchmarks",
            str(tmp_path / "missing.json"),
            "--prev-tag=",
            "--output",
            str(out_initial),
            "--",
            "v1.2.3",
        ]
    )
    assert rc_initial == 0
    assert "Full Changelog" not in out_initial.read_text(encoding="utf-8")

    rc_prev = grn.main(
        [
            "--release-md",
            str(release_md),
            "--benchmarks",
            str(tmp_path / "missing.json"),
            "--prev-tag=v1.2.2",
            "--output",
            str(out_with_prev),
            "--",
            "v1.2.3",
        ]
    )
    assert rc_prev == 0
    assert "compare/v1.2.2...v1.2.3" in out_with_prev.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "bad_tag",
    ["", "-v1.2.3", "--help", "--draft", "../v1.2.3", "v1.2.3/extra", "v1.2.3-rc1", "v1.2.3\n"],
)
def test_main_rejects_invalid_tag(bad_tag: str, capsys: pytest.CaptureFixture[str]) -> None:
    rc = grn.main(["--print-title", "--", bad_tag])

    assert rc != 0
    captured = capsys.readouterr()
    assert "Invalid release tag" in captured.err


@pytest.mark.parametrize("bad_prev_tag", ["--help", "-v1.2.2", "../v1.2.2", "v1.2.2/foo", "v1.2.2\n", " "])
def test_main_rejects_invalid_prev_tag(bad_prev_tag: str, capsys: pytest.CaptureFixture[str]) -> None:
    rc = grn.main(["--print-title", f"--prev-tag={bad_prev_tag}", "--", "v1.2.3"])

    assert rc != 0
    captured = capsys.readouterr()
    assert "Invalid previous tag" in captured.err


@pytest.mark.parametrize("bad_tag", ["--help", "-v1.2.3", "../v1.2.3", ""])
def test_cli_subprocess_with_option_delimiter_rejects_invalid_tag(bad_tag: str) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--print-title", "--", bad_tag],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Invalid release tag" in result.stderr
