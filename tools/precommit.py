"""
Pre-commit checks

Runs fixes first.
If the fixes change any files, exit so the user can review and commit.
"""

import sys

from plumbum import local
from slop import SLOP_FILES

ruff_excluded_files = ",".join(SLOP_FILES)
ty_excluded_files = [f"--exclude={f}" for f in SLOP_FILES]

fixes = [
    local["fix"], # our custom fixes
    local["ruff"]["check", "--fix", "--extend-exclude", ruff_excluded_files],
    local["ruff"]["format", "--extend-exclude", ruff_excluded_files],
]

checks = [
    local["ty"]["check"][ty_excluded_files],
    local["render-tutorial"]["--check-stale"],
    local["pytest"]["-q"],
]

before = local["git"]["diff"]()

for fix in fixes:
    fix.run_fg()

if local["git"]["diff"]() != before:
    sys.exit("Fixers changed files: check them, git add them, and commit again.")

for cmd in checks:
    cmd.run_fg()
