"""Static parity checks between Z80 assembly .include directives and build_config.mk."""

from pathlib import Path
import re

TRADAMS_DIR = Path(__file__).resolve().parents[2]
SRC_DIR = TRADAMS_DIR / "src"
BUILD_CONFIG_PATH = TRADAMS_DIR / "cfg" / "build_config.mk"

_INCLUDE_RE = re.compile(
    r'^\s*\.include\s+(?:"([^"]+)"|\'([^\']+)\'|(\S+))',
    re.IGNORECASE,
)
_OBJ_TARGET_RE = re.compile(r"^\$\(OBJDIR\)/(.+)\.\$\(OBJ_EXT\)$")
_MAKE_RULE_RE = re.compile(r"^([^:=?+!]+):(?!=)(.*)$")


def strip_asm_comment(line: str) -> str:
    """Strip ASXXXX ';' comments while preserving semicolons inside quoted strings."""
    in_single = False
    in_double = False
    out: list[str] = []
    for ch in line:
        if ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "'" and not in_double:
            in_single = not in_single
            out.append(ch)
        elif ch == ";" and not in_single and not in_double:
            break
        else:
            out.append(ch)
    return "".join(out)


def parse_asm_src_includes(text: str) -> set[str]:
    """Return active project-local ('src/...') .include paths from Z80 assembly text."""
    includes: set[str] = set()
    for raw_line in text.splitlines():
        code = strip_asm_comment(raw_line).strip()
        if not code:
            continue
        match = _INCLUDE_RE.match(code)
        if not match:
            continue
        inc_path = (match.group(1) or match.group(2) or match.group(3) or "").strip()
        inc_path = inc_path.replace("\\", "/")
        if inc_path.startswith("src/"):
            includes.add(inc_path)
    return includes


def join_makefile_continuations(text: str) -> list[str]:
    """Join backslash-continued lines in a Makefile, skipping full-line comments."""
    logical_lines: list[str] = []
    buffer: list[str] = []
    in_comment_continuation = False

    for raw_line in text.splitlines():
        stripped_right = raw_line.rstrip("\r\n")
        if in_comment_continuation:
            in_comment_continuation = stripped_right.endswith("\\")
            continue

        if not buffer and stripped_right.lstrip().startswith("#"):
            in_comment_continuation = stripped_right.endswith("\\")
            continue

        if stripped_right.endswith("\\"):
            buffer.append(stripped_right[:-1])
        else:
            buffer.append(stripped_right)
            combined = " ".join(buffer)
            buffer.clear()
            # Strip trailing Makefile comments.
            cleaned = combined.split("#", 1)[0].strip()
            if cleaned:
                logical_lines.append(cleaned)

    if buffer:
        cleaned = " ".join(buffer).split("#", 1)[0].strip()
        if cleaned:
            logical_lines.append(cleaned)

    return logical_lines


def parse_build_config_header_deps(text: str) -> set[tuple[str, str]]:
    """Parse (header_path, module_stem) dependencies from build_config.mk rules.

    Extracts rules of the form:
        $(OBJDIR)/<module>.$(OBJ_EXT) ...: src/<header> ...
    """
    deps: set[tuple[str, str]] = set()
    for line in join_makefile_continuations(text):
        match = _MAKE_RULE_RE.match(line)
        if not match:
            continue
        targets_part, prereqs_part = match.group(1).strip(), match.group(2).strip()
        if not targets_part or not prereqs_part:
            continue

        src_prereqs = [
            token.replace("\\", "/")
            for token in prereqs_part.split()
            if token.replace("\\", "/").startswith("src/")
        ]
        if not src_prereqs:
            continue

        for target in targets_part.split():
            target_match = _OBJ_TARGET_RE.match(target)
            if not target_match:
                continue
            module_stem = target_match.group(1).replace("\\", "/")
            for prereq in src_prereqs:
                deps.add((prereq, module_stem))

    return deps


def collect_asm_header_deps(src_dir: Path) -> set[tuple[str, str]]:
    """Collect (header_path, module_stem) pairs from all .s files under src_dir."""
    deps: set[tuple[str, str]] = set()
    for path in sorted(src_dir.rglob("*.s")):
        rel_stem = path.relative_to(src_dir).with_suffix("").as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for inc_path in parse_asm_src_includes(text):
            deps.add((inc_path, rel_stem))
    return deps


def test_build_config_header_dependencies_match_asm_includes() -> None:
    """Every src/... .include in TradAms/src/**/*.s must match TradAms/cfg/build_config.mk."""
    asm_files = sorted(SRC_DIR.rglob("*.s"))
    assert asm_files, f"Expected Z80 .s files under {SRC_DIR}"
    assert BUILD_CONFIG_PATH.is_file(), f"Missing {BUILD_CONFIG_PATH}"

    actual_deps = collect_asm_header_deps(SRC_DIR)
    declared_deps = parse_build_config_header_deps(
        BUILD_CONFIG_PATH.read_text(encoding="utf-8", errors="replace")
    )

    missing = sorted(actual_deps - declared_deps)
    stale = sorted(declared_deps - actual_deps)

    problems: list[str] = []
    for header, module in missing:
        problems.append(
            f"MISSING in cfg/build_config.mk: $(OBJDIR)/{module}.$(OBJ_EXT): {header} "
            f"(included by src/{module}.s)"
        )
    for header, module in stale:
        problems.append(
            f"STALE in cfg/build_config.mk: $(OBJDIR)/{module}.$(OBJ_EXT): {header} "
            f"(not included by src/{module}.s)"
        )

    assert not problems, (
        f"Header dependency drift detected between TradAms/src/**/*.s and "
        f"TradAms/cfg/build_config.mk ({len(problems)} issue(s)):\n"
        + "\n".join(problems)
    )


def test_parse_asm_src_includes_ignores_comments_and_external_sdk_headers() -> None:
    """Only active src/... includes are returned; comments and SDK headers are ignored."""
    sample = "\n".join(
        [
            '; .include "src/commented_out.inc"',
            '.include "src/constants.inc" ; inline comment',
            '.INCLUDE "src/entities/enemy_constants.inc"',
            '.include "macros/cpct_undocumentedOpcodes.h.s"',
            ".db ';', 0",
        ]
    )
    assert parse_asm_src_includes(sample) == {
        "src/constants.inc",
        "src/entities/enemy_constants.inc",
    }


def test_parse_build_config_header_deps_handles_continuations_and_assignments() -> None:
    """Backslash-continued rules are parsed while variable assignments and comments are ignored."""
    sample = "\n".join(
        [
            "# Comment mentioning $(OBJDIR)/fake.$(OBJ_EXT): src/constants.inc",
            "PROJNAME := TradAms",
            "LOW_RAM_HEADROOM_MIN ?= $(if $(filter 0,$(DEBUG)),800,550)",
            "$(OBJDIR)/core/main.$(OBJ_EXT) \\",
            "$(OBJDIR)/world/room.$(OBJ_EXT): src/constants.inc",
            "$(OBJDIR)/world/floor_art.$(OBJ_EXT): src/entities/enemy_constants.inc # trailing note",
        ]
    )
    assert parse_build_config_header_deps(sample) == {
        ("src/constants.inc", "core/main"),
        ("src/constants.inc", "world/room"),
        ("src/entities/enemy_constants.inc", "world/floor_art"),
    }
