"""Update code snippets in the docs Markdown from marked regions in source files.

In a source file, mark a region:

    # region: NAME
    ...
    # endregion

(Use // instead of # for C, C++, Go, Rust and TypeScript.)

In a Markdown file under docs/, add a snippet block. The tool replaces
everything between the 2 comment lines with the region's code:

    <!-- snippet: docs/tutorial/example.py#NAME -->
    <!-- /snippet -->

Paths are relative to the project root.

Usage, from the project root:

    uv run python tools/render_tutorial_markdown.py                 update the Markdown files
"""

import re
import sys
import textwrap
from functools import cache
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

COMMENT = {".py": "#", ".c": "//", ".h": "//", ".cpp": "//", ".hpp": "//", ".go": "//", ".rs": "//", ".ts": "//"}
LANG = {".py": "python", ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".go": "go", ".rs": "rust", ".ts": "typescript"}


def fail(msg: str) -> NoReturn:
    sys.exit(f"render_tutorial_markdown: {msg}")



@cache
def regions(path: Path) -> dict[str, str]:
    """Return the code of each region in a source file, by name."""
    c = re.escape(COMMENT[path.suffix])
    found: dict[str, str] = {}
    name: str | None = None
    lines: list[str] = []
    for line in path.read_text().splitlines():
        if m := re.fullmatch(rf"\s*{c} region: (\S+)\s*", line):
            name, lines = m[1], []
        elif name and re.fullmatch(rf"\s*{c} endregion\s*", line):
            found[name] = textwrap.dedent("\n".join(lines)).strip("\n")
            name = None
        elif name:
            lines.append(line)
    return found
