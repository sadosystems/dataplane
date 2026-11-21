"""Error messages in the style of rustc.

error: step is 0; it must be more than 0
 --> pkg.py:6:10
  |
6 | health = Number(min=0, max=1000, step=0)
  |          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ in `health`
"""

import linecache
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TextIO

from dataplane.model import CodeLocation


@dataclass(frozen=True)
class _Style:
    error: str = ""
    help: str = ""
    accent: str = ""
    bold: str = ""
    reset: str = ""


_PLAIN = _Style()
_COLOR = _Style(
    error="\x1b[1;31m",
    help="\x1b[1;36m",
    accent="\x1b[1;34m",
    bold="\x1b[1m",
    reset="\x1b[0m",
)


def _style(stream: TextIO) -> _Style:
    if os.environ.get("NO_COLOR", ""):
        return _PLAIN
    if os.environ.get("FORCE_COLOR", "") or stream.isatty():
        return _COLOR
    return _PLAIN


def _display_path(file: str) -> str:
    try:
        return str(Path(file).resolve().relative_to(Path.cwd()))
    except ValueError:
        return file


def _char_col(text: str, byte_col: int) -> int:
    """A UTF-8 byte offset in `text` as a character offset."""
    return len(text.encode()[:byte_col].decode(errors="ignore"))


def _snippet(at: CodeLocation, label: str, s: _Style) -> list[str]:
    lines = [
        linecache.getline(at.file, n).rstrip("\r\n")
        for n in range(at.line, at.end_line + 1)
    ]
    if not any(lines):
        return []
    width = len(str(at.end_line))
    pad = " " * width
    bar = f"{s.accent}{pad} |{s.reset}"

    def gutter(n: int) -> str:
        return f"{s.accent}{n:>{width}} |{s.reset}"

    label = f" {label}" if label else ""
    start = _char_col(lines[0], at.col)
    end = _char_col(lines[-1], at.end_col)
    out = [bar]
    if len(lines) == 1:
        carets = "^" * max(1, end - start)
        out.append(f"{gutter(at.line)} {lines[0]}")
        out.append(f"{bar} {' ' * start}{s.error}{carets}{label}{s.reset}")
        return out

    # Many lines: draw a bracket on the left from the start to the end.
    out.append(f"{gutter(at.line)}   {lines[0]}")
    out.append(f"{bar}  {s.error}{'_' * (start + 1)}^{s.reset}")
    for n, text in enumerate(lines[1:], start=at.line + 1):
        out.append(f"{gutter(n)} {s.error}|{s.reset} {text}")
    out.append(f"{bar} {s.error}|{'_' * end}^{label}{s.reset}")
    return out


def error(
    message: str,
    at: CodeLocation | None = None,
    *,
    label: str = "",
    notes: Sequence[str] = (),
    helps: Sequence[str] = (),
    stream: TextIO = sys.stderr,
) -> None:
    """Write one error to `stream`. Without `at`, write only the header and notes."""
    s = _style(stream)
    out = [f"{s.error}error{s.reset}{s.bold}: {message}{s.reset}"]
    width = len(str(at.end_line)) if at else 0
    pad = " " * width
    if at:
        col = _char_col(linecache.getline(at.file, at.line), at.col) + 1
        where = f"{_display_path(at.file)}:{at.line}:{col}"
        out.append(f"{pad}{s.accent}-->{s.reset} {where}")
        out += _snippet(at, label, s)
    tails = [("note", n, s.bold) for n in notes] + [("help", h, s.help) for h in helps]
    if tails and at:
        out.append(f"{s.accent}{pad} |{s.reset}")
    for kind, text, color in tails:
        out.append(f"{pad}{s.accent} ={s.reset} {color}{kind}{s.reset}: {text}")
    print("\n".join(out), file=stream)
    if at:
        print(file=stream)


def fatal(message: str, *, helps: Sequence[str] = ()) -> NoReturn:
    """Write one error and exit with status 1."""
    error(message, helps=helps)
    sys.exit(1)
