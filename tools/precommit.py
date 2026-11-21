"""Pre-commit checks. Run by .githooks/pre-commit (inside `uv run`, so the tools come from .venv)."""

from plumbum import local
from slop import SLOP_FILES

excluded_files = ",".join(SLOP_FILES)
ty_excluded_files = [f"--exclude={f}" for f in SLOP_FILES]

cmds = [
    local["fix"],
    local["ruff"][
        "format", "--exit-non-zero-on-format", "--extend-exclude", excluded_files
    ],
    local["ruff"][
        "check", "--fix", "--exit-non-zero-on-fix", "--extend-exclude", excluded_files
    ],
    local["ty"]["check"][ty_excluded_files],
    local["render-tutorial"]["--check-stale"],
    local["pytest"]["-q"],
]

for cmd in cmds:
    cmd.run_fg()
