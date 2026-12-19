"""Friendly, teaching-first error reporting for Fairbear.

Every problem the compiler finds is a FairbearError with:
  * a stable code (shown in --expert mode),
  * a plain-English message,
  * the exact place in the source (line / column / length),
  * an optional hint that tells the learner what to try next.
"""

from __future__ import annotations

import difflib
from typing import Iterable, List, Optional


class FairbearError(Exception):
    """A problem found before the program runs (syntax or type error)."""

    def __init__(self, code: str, message: str, line: int = 0, col: int = 0,
                 length: int = 1, hint: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.line = line
        self.col = col
        self.length = max(1, length)
        self.hint = hint


class FairbearErrors(Exception):
    """A batch of compile-time problems (the checker reports several at once)."""

    def __init__(self, errors: List[FairbearError]):
        super().__init__(f"{len(errors)} problem(s)")
        self.errors = errors


class FairbearRuntimeError(Exception):
    """A problem found while the program is running (e.g. item 9 of a 3-item list)."""

    def __init__(self, line: int, message: str):
        super().__init__(message)
        self.line = line
        self.message = message


def runtime_message(line: int, message: str) -> str:
    """The exact text both backends print for a runtime error (kept identical)."""
    return f"Oops! Line {line}: {message}"


def did_you_mean(name: str, candidates: Iterable[str]) -> Optional[str]:
    cands = sorted(set(c for c in candidates if c))
    lowered = {c.lower(): c for c in cands}
    if name.lower() in lowered and lowered[name.lower()] != name:
        return lowered[name.lower()]
    best = difflib.get_close_matches(name, cands, n=1, cutoff=0.7)
    return best[0] if best else None


def format_error(err: FairbearError, filename: str, source: str, expert: bool = False) -> str:
    lines = source.split("\n")
    out = []
    where = f"{filename}, line {err.line}" if err.line else filename
    code = f" [{err.code}]" if expert else ""
    out.append(f"Problem in {where}:{code}")
    if 1 <= err.line <= len(lines):
        text = lines[err.line - 1].rstrip("\r").expandtabs(4)
        gutter = f"{err.line:>4} | "
        out.append("")
        out.append(gutter + text)
        col = max(1, err.col)
        caret_len = max(1, min(err.length, max(1, len(text) - col + 1)))
        out.append(" " * (len(gutter) + col - 1) + "^" * caret_len)
    out.append(err.message)
    if err.hint:
        out.append(f"Hint: {err.hint}")
    return "\n".join(out)


def format_errors(errors: List[FairbearError], filename: str, source: str,
                  expert: bool = False, limit: int = 10) -> str:
    errors = sorted(errors, key=lambda e: (e.line, e.col))
    shown = errors[:limit]
    blocks = [format_error(e, filename, source, expert) for e in shown]
    text = "\n\n".join(blocks)
    if len(errors) > limit:
        text += f"\n\n...and {len(errors) - limit} more problem(s). Fix the ones above first."
    return text
