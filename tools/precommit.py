"""
Pre-commit checks

Fixes and checks run on what will be committed: the last commit plus the staged
changes. Unstaged changes are saved as a patch in .git/ while the hook runs, and
are put back at the end. Untracked files stay where they are.

Fixes are staged, so they go into the commit.

this file is half slop
"""

import sys
from pathlib import Path
from uuid import uuid4

from plumbum import TF, local

from tools.slop import SLOP_FILES

git = local["git"]

ruff_excluded_files = ",".join(SLOP_FILES)
ty_excluded_files = [f"--exclude={f}" for f in SLOP_FILES]

fixes = [
    local["fix"],  # our custom fixes
    local["ruff"]["check", "--fix", "--extend-exclude", ruff_excluded_files],
    local["ruff"]["format", "--extend-exclude", ruff_excluded_files],
]

checks = [
    local["ty"]["check"][ty_excluded_files],
    local["render-tutorial"]["--check-stale"],
    local["pytest"]["-q"],
]


def main() -> None:
    if git["diff", "--cached", "--quiet"] & TF:
        return  # nothing staged: git will say there is nothing to commit

    staged_tree = git("write-tree").strip()
    unstaged = git("diff", "--binary")
    git_dir = Path(git("rev-parse", "--git-dir").strip())
    patch_file = git_dir / f"precommit-{uuid4().hex}.patch"
    if unstaged:
        patch_file.write_text(unstaged)
        git("checkout", "--", ".")

    try:
        for fix in fixes:
            fix.run_fg()
        fixed = git("diff", "--name-only")
        if fixed:
            git("add", "--update")
            print("Fixed and staged:", *fixed.split(), sep="\n  ", flush=True)
        for cmd in checks:
            cmd.run_fg()
    finally:
        if unstaged and not git["apply", patch_file] & TF:
            # A fix changed lines that you have unstaged edits to: undo the fixes.
            git("read-tree", staged_tree)
            git("checkout", "--", ".")
            git("apply", patch_file)
            patch_file.unlink()
            sys.exit("Fixes clash with unstaged edits and were undone. Stage them.")
        patch_file.unlink(missing_ok=True)
