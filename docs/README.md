todo, write some notes about how this works.

rn 'uv run pytest' runs all the .py files in docs as tests. so they stay accurate.
and 'uv run python tools/render_tutorial_markdown.py' regens the docs
and 'uv run python tools/render_tutorial_markdown.py --check' just checks if the docs would change if they were regened so its like check stale.
'uv run python tools/precommit.py' runs all the precommit checks.