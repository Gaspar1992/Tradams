"""Static hygiene checks for Z80 assembly .globl directives."""

from pathlib import Path
import re

SRC_DIR = Path(__file__).resolve().parents[2] / "src"

_GLOBL_RE = re.compile(r"^\s*\.globl\s+(.+)$", re.IGNORECASE)
_IDENT_RE = re.compile(r"[A-Za-z_.$][A-Za-z0-9_.$]*")
_ASCII_DIRECTIVE_RE = re.compile(r"(?:^|[\s:])\.(ascii|asciz)\b", re.IGNORECASE)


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


def find_globl_issues(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Return (duplicates, unreferenced) .globl declarations for an assembly source."""
    globl_entries: list[tuple[int, str]] = []
    non_globl_tokens: set[str] = set()

    for lineno, raw_line in enumerate(text.splitlines(), 1):
        code = strip_asm_comment(raw_line).strip()
        if not code:
            continue
        match = _GLOBL_RE.match(code)
        if match:
            for sym in match.group(1).split(","):
                sym = sym.strip()
                if sym:
                    globl_entries.append((lineno, sym))
        else:
            non_globl_tokens.update(_IDENT_RE.findall(code))

    seen: set[str] = set()
    duplicates: list[tuple[int, str]] = []
    unreferenced: list[tuple[int, str]] = []

    for lineno, sym in globl_entries:
        if sym in seen:
            duplicates.append((lineno, sym))
        if sym not in non_globl_tokens:
            unreferenced.append((lineno, sym))
        seen.add(sym)

    return duplicates, unreferenced


def test_no_duplicate_or_unreferenced_globl_directives() -> None:
    """Every .globl directive in TradAms/src/**/*.s must be unique and referenced."""
    asm_files = sorted(SRC_DIR.rglob("*.s"))
    assert asm_files, f"Expected Z80 .s files under {SRC_DIR}"

    failures: list[str] = []
    for path in asm_files:
        rel = path.relative_to(SRC_DIR.parent)
        duplicates, unreferenced = find_globl_issues(
            path.read_text(encoding="utf-8", errors="replace")
        )
        for lineno, sym in duplicates:
            failures.append(f"{rel}:{lineno}: duplicate .globl '{sym}'")
        for lineno, sym in unreferenced:
            failures.append(f"{rel}:{lineno}: unreferenced .globl '{sym}'")

    assert not failures, (
        f"Found {len(failures)} stale or duplicate .globl directive(s):\n"
        + "\n".join(failures)
    )


def test_strip_asm_comment_respects_quoted_strings() -> None:
    """Semicolons inside single/double quotes are kept; trailing comments are stripped."""
    assert strip_asm_comment('  .asciz "A;B" ; trailing comment') == '  .asciz "A;B" '
    assert strip_asm_comment("  .db ';', 0 ; semi char") == "  .db ';', 0 "
    assert strip_asm_comment("  call foo ; bar baz") == "  call foo "


def test_find_globl_issues_detects_comment_only_and_duplicates() -> None:
    """Comments must not mask unused .globl imports, while local exports are allowed."""
    sample = "\n".join(
        [
            ".globl exported_fn",
            ".globl used_ext",
            ".globl used_ext",
            ".globl commented_only",
            "exported_fn:",
            "  call used_ext ; commented_only",
            "  ret",
        ]
    )
    duplicates, unreferenced = find_globl_issues(sample)
    assert duplicates == [(3, "used_ext")]
    assert unreferenced == [(4, "commented_only")]


def find_ascii_directives(text: str) -> list[tuple[int, str]]:
    """Return (lineno, directive) pairs for any .ascii/.asciz directive outside comments."""
    hits: list[tuple[int, str]] = []
    for lineno, raw_line in enumerate(text.splitlines(), 1):
        code = strip_asm_comment(raw_line).strip()
        if not code:
            continue
        match = _ASCII_DIRECTIVE_RE.search(code)
        if match:
            hits.append((lineno, f".{match.group(1).lower()}"))
    return hits


def test_no_ascii_or_asciz_directives_in_src() -> None:
    """Source assembly files must use 99-terminated CharSet .db arrays, not .ascii/.asciz."""
    asm_files = sorted(SRC_DIR.rglob("*.s"))
    assert asm_files, f"Expected Z80 .s files under {SRC_DIR}"

    failures: list[str] = []
    for path in asm_files:
        rel = path.relative_to(SRC_DIR.parent)
        hits = find_ascii_directives(path.read_text(encoding="utf-8", errors="replace"))
        for lineno, directive in hits:
            failures.append(f"{rel}:{lineno}: forbidden {directive} directive")

    assert not failures, (
        f"Found {len(failures)} forbidden .ascii/.asciz directive(s) in source assembly:\n"
        + "\n".join(failures)
    )


def test_find_ascii_directives_detects_ascii_and_ignores_comments() -> None:
    """Detect .ascii/.asciz directives with or without labels, while ignoring comments."""
    sample = "\n".join(
        [
            'MSG_A: .asciz "HELLO"',
            '  .ASCII "WORLD"',
            '; .asciz "COMMENTED OUT"',
            'MSG_OK:: .db #1, #2, #99 ; not .ascii',
        ]
    )
    assert find_ascii_directives(sample) == [(1, ".asciz"), (2, ".ascii")]

