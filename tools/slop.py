"""Find the files that match a pattern in a .slop file (SLOP_FILES).

A .slop file can be in any directory and works like a .gitignore file:
its patterns are relative to its own directory, and a file in a deeper
directory can override (or "!"-negate) a pattern from a higher one.
Git does the matching, so the patterns have exactly the .gitignore meaning.
"""

from pathlib import Path

from plumbum import local

ROOT = Path(__file__).resolve().parent.parent


def _find_slop_files() -> list[str]:
    out = local["git"]("-C", ROOT, "ls-files", "--cached", "--others", "--ignored", "--exclude-per-directory=.slop")
    return sorted(set(out.splitlines()))


SLOP_FILES = _find_slop_files()

