"""The dataplane command line.

    dataplane gen ships.py          the only Package in ships.py
    dataplane gen ships.py:ships    the Package in the variable `ships`
"""

import argparse
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from dataplane.codegen import gen
from dataplane.model import Package, collect_types


def load(path: Path) -> ModuleType:
    """Import a model file by path, under its file name."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        sys.exit(f"dataplane: can't import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module          # collect_types finds the module here
    sys.path.insert(0, str(path.parent))     # so the file can import files next to it
    spec.loader.exec_module(module)
    return module


def find_package(module: ModuleType, name: str | None) -> Package:
    packages = {
        k: v for k, v in vars(module).items()
        if isinstance(v, Package) and v._module == module.__name__  # pyright: ignore[reportPrivateUsage]
    }
    if name is not None:
        if name not in packages:
            sys.exit(f"dataplane: {module.__name__} has no Package named {name!r}")
        return packages[name]
    if len(packages) != 1:
        found = ", ".join(packages) or "none"
        sys.exit(f"dataplane: {module.__name__} must have exactly 1 Package (found: {found}); choose one with FILE:NAME")
    return next(iter(packages.values()))


def report_issues(package: Package) -> int:
    count = 0
    for name, node in collect_types(package).items():
        for issue in node._issues:  # pyright: ignore[reportPrivateUsage]
            at = node._at  # pyright: ignore[reportPrivateUsage]
            print(f"{at.file}:{at.line}: {name}: {issue.describe()}", file=sys.stderr)
            count += 1
    return count


def cmd_gen(target: str) -> None:
    file, name = target, None
    if not target.endswith(".py") and ":" in target:
        file, _, name = target.rpartition(":")
    path = Path(file).resolve()
    if not path.is_file():
        sys.exit(f"dataplane: no file {file}")
    package = find_package(load(path), name)
    if report_issues(package):
        sys.exit(1)
    sys.stdout.write(gen(package))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="dataplane")
    commands = parser.add_subparsers(dest="command", required=True)
    gen_parser = commands.add_parser("gen", help="check a package and generate code")
    gen_parser.add_argument("target", help="FILE.py, or FILE.py:NAME to choose a Package")
    args = parser.parse_args(argv)
    match args.command:
        case "gen":
            cmd_gen(args.target)
        case _:
            parser.error(f"unknown command {args.command}")


if __name__ == "__main__":
    main()
