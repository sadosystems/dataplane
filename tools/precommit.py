"""Pre-commit checks. Run by .githooks/pre-commit."""

import subprocess
import sys

checks = [
    ["-m", "ruff", "check", "--fix", "--exit-non-zero-on-fix"],
    ["-m", "ty", "check"],
    ["tools/render_tutorial_markdown.py", "--check-stale"],
    ["-m", "pytest", "-q"],
]

if any(subprocess.run([sys.executable, *c], check=False).returncode for c in checks):
    sys.exit(1)
