"""Find the files that match a pattern in a .slop file (SLOP_FILES)."""

from pathlib import Path

from plumbum import local

ROOT = Path(__file__).resolve().parent.parent


def _find_slop_files() -> list[str]:
    out = local["git"](
        "-C",
        ROOT,
        "ls-files",
        "--cached",
        "--others",
        "--ignored",
        "--exclude-per-directory=.slop",
    )
    return sorted(set(out.splitlines()))


SLOP_FILES = _find_slop_files()
