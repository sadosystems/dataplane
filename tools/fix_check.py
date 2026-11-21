"""All the fixes and all the checks.

`uv run fix` changes files. `uv run check` only reports.
"""

from plumbum import local

from tools.slop import SLOP_FILES

ruff_excluded_files = ",".join(SLOP_FILES)
ty_excluded_files = [f"--exclude={f}" for f in SLOP_FILES]


def fix() -> None:
    local["custom-fix"].run_fg()  # a new process, so it imports the current code
    local["ruff"]["check", "--fix", "--extend-exclude", ruff_excluded_files].run_fg()
    local["ruff"]["format", "--extend-exclude", ruff_excluded_files].run_fg()


def check() -> None:
    local["ty"]["check"][ty_excluded_files].run_fg()
    local["render-tutorial"]["--check-stale"].run_fg()
    local["pytest"]["-q"].run_fg()
