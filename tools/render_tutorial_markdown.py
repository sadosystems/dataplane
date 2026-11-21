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
    uv run python tools/render_tutorial_markdown.py --check-stale   exit 1 if a file is out of date
"""
# TODO: deslopify this.

import re
import sys
import textwrap
from functools import cache
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

COMMENT = {
    ".py": "#",
    ".c": "//",
    ".h": "//",
    ".cpp": "//",
    ".hpp": "//",
    ".go": "//",
    ".rs": "//",
    ".ts": "//",
}
LANG = {
    ".py": "python",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".go": "go",
    ".rs": "rust",
    ".ts": "typescript",
}

SNIPPET = re.compile(r"<!-- snippet: (\S+?)#(\S+) -->\n.*?<!-- /snippet -->", re.DOTALL)


def fail(msg: str) -> NoReturn:
    sys.exit(f"render_tutorial_markdown: {msg}")


@cache
def regions(path: Path) -> dict[str, str]:
    """Return the code of each region in a source file, by name."""
    if path.suffix not in COMMENT:
        fail(f"{path.relative_to(ROOT)}: unknown file type {path.suffix}")
    c = re.escape(COMMENT[path.suffix])
    found: dict[str, str] = {}
    name: str | None = None
    lines: list[str] = []
    start = 0
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if m := re.fullmatch(rf"\s*{c} region: (\S+)\s*", line):
            if name is not None:
                fail(
                    f"{path.relative_to(ROOT)}:{n}: region {m[1]} starts inside region {name}"
                )
            name, lines, start = str(m[1]), list[str](), n
        elif re.fullmatch(rf"\s*{c} endregion\s*", line):
            if name is None:
                fail(f"{path.relative_to(ROOT)}:{n}: endregion without region")
            if name in found:
                fail(f"{path.relative_to(ROOT)}:{start}: duplicate region {name}")
            found[name] = textwrap.dedent("\n".join(lines)).strip("\n")
            name = None
        elif name is not None:
            lines.append(line)
    if name is not None:
        fail(f"{path.relative_to(ROOT)}:{start}: region {name} is not closed")
    return found


def render(md: Path, text: str) -> str:
    """Return the Markdown text with every snippet block filled in."""

    def replace(m: re.Match[str]) -> str:
        src = ROOT / m[1]
        if not src.is_file():
            fail(f"{md.relative_to(ROOT)}: no file {m[1]}")
        code = regions(src).get(m[2])
        if code is None:
            fail(f"{md.relative_to(ROOT)}: no region {m[2]} in {m[1]}")
        return f"<!-- snippet: {m[1]}#{m[2]} -->\n```{LANG[src.suffix]}\n{code}\n```\n<!-- /snippet -->"

    return SNIPPET.sub(replace, text)


def main() -> None:
    args = sys.argv[1:]
    if any(a != "--check-stale" for a in args):
        fail(f"unknown arguments {args}; the only option is --check-stale")
    check = "--check-stale" in args
    stale: list[Path] = []
    for md in sorted(DOCS.rglob("*.md")):
        old = md.read_text()
        new = render(md, old)
        if new != old:
            stale.append(md.relative_to(ROOT))
            if not check:
                md.write_text(new)
    for p in stale:
        print(("out of date: " if check else "updated: ") + str(p))
    if check and stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
