#!/usr/bin/env python3
"""Generate rich GitHub Release titles and Markdown bodies from web release docs and benchmarks."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

TAG_RE = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+$")


def validate_tag(tag: str) -> bool:
    """Return True if tag matches semantic version format vX.Y.Z."""
    return TAG_RE.fullmatch(tag) is not None


def parse_release_md(path: Path) -> tuple[dict[str, object], str]:
    """Parse YAML frontmatter metadata and Markdown body from a release document."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}, text.strip()
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text.strip()

    raw_fm = text[4:end].splitlines()
    body = text[end + 5 :].strip()

    meta: dict[str, object] = {}
    cur_list_key: str | None = None
    for line in raw_fm:
        if not line.strip():
            continue
        if line.startswith("  - ") and cur_list_key is not None:
            val = line[4:].strip()
            if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                val = val[1:-1]
            meta.setdefault(cur_list_key, [])
            assert isinstance(meta[cur_list_key], list)
            meta[cur_list_key].append(val)
            continue

        cur_list_key = None
        if ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if not val:
            cur_list_key = key
            meta[key] = []
            continue
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        meta[key] = val

    return meta, body


def _fmt_int(val: object) -> str:
    """Format an integer-like value with thousands separators, falling back to str."""
    try:
        return f"{int(str(val)):,}"
    except ValueError:
        return str(val)


def render_benchmarks_section(bench_path: Path) -> str:
    """Render Markdown benchmark tables from benchmarks.json."""
    data = json.loads(bench_path.read_text(encoding="utf-8"))
    lines = ["## Z80 Benchmarks (Amstrad CPC 4 MHz)", ""]

    enemy_scaling = data.get("enemyScaling", [])
    wanted_counts = {1, 2, 4, 6, 8}
    rows = [r for r in enemy_scaling if r.get("enemies") in wanted_counts]
    if rows:
        lines.extend([
            "### Escalado de Enemigos",
            "",
            "| Enemigos | Steady Mean (T) | Steady Peak (T) | Est. FPS | % de 50 Hz |",
            "| ---: | ---: | ---: | ---: | ---: |",
        ])
        for r in rows:
            lines.append(
                f"| {r['enemies']} | {r['steadyMeanT']:,} | {r['steadyPeakT']:,} "
                f"| {r['estFps']} | {r['pct50Hz']}% |"
            )
        lines.append("")

    hard = data.get("hardScenarios", [])
    if hard:
        lines.extend([
            "### Escenarios Worst-Case",
            "",
            "| Escenario | Steady Mean (T) | Steady Peak (T) | Est. FPS | % de 50 Hz |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ])
        for r in hard:
            lines.append(
                f"| {r['name']} | {r['steadyMeanT']:,} | {r['steadyPeakT']:,} "
                f"| {r['estFps']} | {r['pct50Hz']}% |"
            )
        lines.append("")

    micro = data.get("microOptimizations", [])
    if micro:
        lines.extend([
            "### Micro-optimizaciones",
            "",
            "| Rutina | Optimizado (T) | Baseline (T) | Speedup |",
            "| :--- | ---: | ---: | :--- |",
        ])
        for r in micro:
            opt = f"{r['optimizedT']:,}" if isinstance(r.get("optimizedT"), int) else "—"
            base = f"{r['baselineT']:,}" if isinstance(r.get("baselineT"), int) else "—"
            lines.append(f"| {r['name']} | {opt} | {base} | {r.get('speedup', '—')} |")
        lines.append("")

    return "\n".join(lines).rstrip()


def build_release_title(tag: str, meta: dict[str, object]) -> str:
    """Build the GitHub Release title from the version tag and optional frontmatter title."""
    version = str(meta.get("version") or tag)
    title = str(meta.get("title") or "").strip()
    return f"TradAms {version} — {title}" if title else f"TradAms {version}"


def build_release_body(
    tag: str,
    meta: dict[str, object],
    body: str,
    bench_path: Path | None,
    prev_tag: str | None,
) -> str:
    """Assemble the complete GitHub Release Markdown body with metrics and benchmarks."""
    version = str(meta.get("version") or tag)
    commit = str(meta.get("commit") or "").strip()
    header = f"### Milestone {version} (`{commit}`)" if commit else f"### Milestone {version}"

    parts: list[str] = [header]

    metrics: list[str] = []
    if "binBytes" in meta:
        hi = f" (`Highest address = {meta['highestAddr']}`)" if "highestAddr" in meta else ""
        metrics.append(f"**Binary:** `{_fmt_int(meta['binBytes'])} B`{hi}")
    if "cdtBytes" in meta:
        metrics.append(f"**CDT:** `{_fmt_int(meta['cdtBytes'])} B`")
    if "dskBytes" in meta:
        metrics.append(f"**DSK:** `{_fmt_int(meta['dskBytes'])} B`")
    if "freeRamKb" in meta:
        metrics.append(f"**Free RAM:** `{meta['freeRamKb']} KB`")
    if "testsCount" in meta:
        metrics.append(f"**Z80 Tests:** `{meta['testsCount']} passed`")
    if metrics:
        parts.append("- " + " | ".join(metrics))

    highlights = meta.get("highlights")
    if isinstance(highlights, list) and highlights:
        parts.append("")
        parts.append("### Resumen")
        for item in highlights:
            parts.append(f"- {item}")

    if body:
        parts.append("")
        parts.append(body)

    if bench_path is not None and bench_path.is_file():
        parts.append("")
        parts.append(render_benchmarks_section(bench_path))

    if prev_tag and prev_tag != tag:
        parts.append("")
        parts.append(f"**Full Changelog**: https://github.com/Gaspar1992/Tradams/compare/{prev_tag}...{tag}")

    return "\n".join(parts).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for generating release titles or Markdown release bodies."""
    parser = argparse.ArgumentParser(description="Generate GitHub release title/notes for TradAms.")
    parser.add_argument("tag", help="Release tag, e.g. v1.2.1")
    parser.add_argument("--release-md", type=Path, default=None, help="Path to web release markdown")
    parser.add_argument("--benchmarks", type=Path, default=Path("web/src/data/benchmarks.json"))
    parser.add_argument("--prev-tag", default="", help="Previous tag for Full Changelog link")
    parser.add_argument("--print-title", action="store_true", help="Print release title and exit")
    parser.add_argument("--output", type=Path, default=None, help="Output file path (default: stdout)")
    args = parser.parse_args(argv)

    if not validate_tag(args.tag):
        print(
            f"Invalid release tag: {args.tag!r} (expected format vX.Y.Z)",
            file=sys.stderr,
        )
        return 1

    if args.prev_tag and not validate_tag(args.prev_tag):
        print(
            f"Invalid previous tag: {args.prev_tag!r} (expected format vX.Y.Z)",
            file=sys.stderr,
        )
        return 1

    slug = args.tag.replace(".", "-")
    md_path = args.release_md or Path(f"web/src/content/releases/{slug}.md")
    if not md_path.is_file():
        if args.print_title:
            print(f"TradAms {args.tag}")
            return 0
        print(f"Release doc not found: {md_path}", file=sys.stderr)
        return 1

    meta, body = parse_release_md(md_path)
    if args.print_title:
        print(build_release_title(args.tag, meta))
        return 0

    bench_path = args.benchmarks if args.benchmarks and args.benchmarks.is_file() else None
    rendered = build_release_body(args.tag, meta, body, bench_path, args.prev_tag or None)
    if args.output is not None:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
