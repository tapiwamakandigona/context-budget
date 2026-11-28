#!/usr/bin/env python3
"""context-budget: Zero-dependency CLI & GitHub Action to lint AI agent instruction files for token bloat."""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import os
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

__version__ = "1.0.0"

DEFAULT_PATTERNS: tuple[str, ...] = (
    "CLAUDE.md",
    "AGENTS.md",
    "GEMINI.md",
    "CODEX.md",
    ".cursorrules",
    ".windsurfrules",
    ".clinerules",
    ".github/copilot-instructions.md",
    ".cursor/rules/*.mdc",
    ".claude/commands/*.md",
    "**/SKILL.md",
    "**/CLAUDE.md",
    "**/AGENTS.md",
)

DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset({
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "target",
    ".next",
    ".dart_tool",
})

_WORD_OR_PUNCT_RE = re.compile(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")


def estimate_tokens(text: str) -> int:
    """Fast, zero-dependency BPE-calibrated token estimator.

    Blends character count (~4 chars/token) with word/punctuation sub-tokens
    so code blocks, Markdown tables, and prose all track cl100k_base / o200k_base
    within ~5-10% without requiring tiktoken or network access.
    """
    if not text:
        return 0
    char_est = len(text) / 4.0
    pieces = _WORD_OR_PUNCT_RE.findall(text)
    piece_est = sum(max(1.0, len(p) / 4.5) for p in pieces)
    return max(1, math.ceil((char_est + piece_est) / 2.0))


@dataclass(frozen=True)
class FileReport:
    path: str
    bytes: int
    lines: int
    tokens: int
    max_file_tokens: int
    status: str  # "ok" | "warn" | "fail"


@dataclass(frozen=True)
class BudgetReport:
    files: List[FileReport]
    total_tokens: int
    max_total_tokens: int
    max_file_tokens: int
    warn_pct: float
    passed: bool


def discover_files(
    root: Path,
    patterns: Sequence[str] = DEFAULT_PATTERNS,
    ignore_dirs: Iterable[str] = DEFAULT_IGNORE_DIRS,
) -> List[Path]:
    """Walk root once (skipping ignored dirs) and match relative paths against patterns."""
    ignore_set = set(ignore_dirs)
    matched: set[Path] = set()
    root_resolved = root.resolve()

    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = sorted(d for d in dirnames if d not in ignore_set)
        rel_dir = Path(dirpath).relative_to(root_resolved)
        for fname in sorted(filenames):
            rel_path = (rel_dir / fname) if str(rel_dir) != "." else Path(fname)
            rel_posix = rel_path.as_posix()
            for pat in patterns:
                if _matches_pattern(rel_posix, pat):
                    matched.add(root_resolved / rel_path)
                    break

    return sorted(matched, key=lambda p: p.relative_to(root_resolved).as_posix())


def _matches_pattern(rel_posix: str, pattern: str) -> bool:
    if pattern.startswith("**/"):
        tail = pattern[3:]
        return fnmatch.fnmatch(rel_posix, tail) or fnmatch.fnmatch(rel_posix, pattern) or (
            "/" in rel_posix and fnmatch.fnmatch(rel_posix.rsplit("/", 1)[-1], tail)
        )
    return fnmatch.fnmatch(rel_posix, pattern)


def evaluate_budget(
    root: Path,
    max_total_tokens: int = 4000,
    max_file_tokens: int = 2000,
    warn_pct: float = 80.0,
    patterns: Sequence[str] = DEFAULT_PATTERNS,
    ignore_dirs: Iterable[str] = DEFAULT_IGNORE_DIRS,
) -> BudgetReport:
    root_resolved = root.resolve()
    files = discover_files(root_resolved, patterns=patterns, ignore_dirs=ignore_dirs)
    reports: List[FileReport] = []
    total_tokens = 0
    any_file_fail = False

    warn_file_threshold = max_file_tokens * (warn_pct / 100.0)

    for fpath in files:
        raw = fpath.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        tokens = estimate_tokens(text)
        total_tokens += tokens
        if tokens > max_file_tokens:
            status = "fail"
            any_file_fail = True
        elif tokens >= warn_file_threshold:
            status = "warn"
        else:
            status = "ok"
        reports.append(
            FileReport(
                path=fpath.relative_to(root_resolved).as_posix(),
                bytes=len(raw),
                lines=text.count("\n") + (1 if text and not text.endswith("\n") else 0),
                tokens=tokens,
                max_file_tokens=max_file_tokens,
                status=status,
            )
        )

    passed = (not any_file_fail) and (total_tokens <= max_total_tokens)
    return BudgetReport(
        files=reports,
        total_tokens=total_tokens,
        max_total_tokens=max_total_tokens,
        max_file_tokens=max_file_tokens,
        warn_pct=warn_pct,
        passed=passed,
    )


def format_markdown(report: BudgetReport) -> str:
    icon = "PASS" if report.passed else "FAIL"
    pct = (report.total_tokens / report.max_total_tokens * 100.0) if report.max_total_tokens > 0 else 0.0
    lines = [
        f"## Context Budget Check: {icon}",
        "",
        f"**Total:** `{report.total_tokens:,}` / `{report.max_total_tokens:,}` tokens ({pct:.1f}%) across `{len(report.files)}` file(s).",
        "",
    ]
    if not report.files:
        lines.append("_No AI instruction files matched._")
        return "\n".join(lines) + "\n"

    lines.extend([
        "| File | Lines | Est. Tokens | Per-File Limit | Status |",
        "| :--- | ---: | ---: | ---: | :---: |",
    ])
    for f in report.files:
        badge = {"ok": "OK", "warn": "WARN", "fail": "FAIL"}[f.status]
        lines.append(f"| `{f.path}` | {f.lines:,} | {f.tokens:,} | {f.max_file_tokens:,} | {badge} |")
    return "\n".join(lines) + "\n"


def format_table(report: BudgetReport) -> str:
    if not report.files:
        return "context-budget: no AI instruction files found (0 tokens). PASS\n"
    width = max(len(f.path) for f in report.files)
    width = max(width, 4)
    header = f"{'FILE':<{width}}  {'LINES':>6}  {'TOKENS':>7}  {'LIMIT':>7}  STATUS"
    sep = "-" * len(header)
    rows = [header, sep]
    for f in report.files:
        rows.append(f"{f.path:<{width}}  {f.lines:>6}  {f.tokens:>7}  {f.max_file_tokens:>7}  {f.status.upper()}")
    rows.append(sep)
    pct = (report.total_tokens / report.max_total_tokens * 100.0) if report.max_total_tokens > 0 else 0.0
    verdict = "PASS" if report.passed else "FAIL"
    rows.append(f"TOTAL: {report.total_tokens:,} / {report.max_total_tokens:,} tokens ({pct:.1f}%) -> {verdict}")
    return "\n".join(rows) + "\n"


def load_config(root: Path) -> dict:
    cfg_path = root / ".contextbudget.json"
    if cfg_path.is_file():
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    return {}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="context-budget",
        description="Lint AI agent instruction files (CLAUDE.md, AGENTS.md, .cursorrules, SKILL.md) for token bloat.",
    )
    parser.add_argument("path", nargs="?", default=".", help="Repository root directory to scan (default: .)")
    parser.add_argument("--max-total", type=int, default=None, help="Maximum total tokens across all matched files (default: 4000)")
    parser.add_argument("--max-file", type=int, default=None, help="Maximum tokens per individual file (default: 2000)")
    parser.add_argument("--warn-pct", type=float, default=None, help="Warning threshold percentage of per-file budget (default: 80)")
    parser.add_argument("--pattern", action="append", default=None, help="Custom glob pattern(s) to scan (repeatable)")
    parser.add_argument("--format", choices=("table", "markdown", "json"), default="table", help="Output format")
    parser.add_argument("--github-summary", action="store_true", help="Write Markdown report to $GITHUB_STEP_SUMMARY if set")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args(argv)
    root = Path(args.path)
    cfg = load_config(root)

    max_total = args.max_total if args.max_total is not None else int(cfg.get("max_total_tokens", 4000))
    max_file = args.max_file if args.max_file is not None else int(cfg.get("max_file_tokens", 2000))
    warn_pct = args.warn_pct if args.warn_pct is not None else float(cfg.get("warn_pct", 80.0))
    patterns = tuple(args.pattern) if args.pattern else tuple(cfg.get("patterns", DEFAULT_PATTERNS))
    ignore_dirs = set(DEFAULT_IGNORE_DIRS) | set(cfg.get("ignore_dirs", []))

    report = evaluate_budget(
        root=root,
        max_total_tokens=max_total,
        max_file_tokens=max_file,
        warn_pct=warn_pct,
        patterns=patterns,
        ignore_dirs=ignore_dirs,
    )

    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    elif args.format == "markdown":
        print(format_markdown(report), end="")
    else:
        print(format_table(report), end="")

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if args.github_summary and summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(format_markdown(report))

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
