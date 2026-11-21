"""
dataplane cli
Right now, the only command is gen.

Select the package you want to generate code for like:
    dataplane gen my_package.py
    dataplane gen my_packages.py:package_a

use file.py:package_name if the file has more than one package
"""

# TODO: deslopify this
import argparse
import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from dataplane.codegen import gen
from dataplane.model import Package, collect_types, packages_in


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        sys.exit(f"dataplane: can't load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module


def _find_package(module: ModuleType, name: str | None) -> Package:
    packages = packages_in(module.__name__)
    if name is not None:
        packages = [p for p in packages if p.name == name]
        if not packages:
            sys.exit(f"dataplane: {module.__name__} has no Package named {name!r}")
    if len(packages) != 1:
        found = ", ".join(p.name for p in packages) or "none"
        sys.exit(
            f"dataplane: {module.__name__} must have exactly 1 Package (found: {found}); choose one with FILE:NAME"
        )
    return packages[0]


def _report_issues(package: Package) -> int:
    count = 0
    for name, node in collect_types(package).items():
        for issue in node._issues:
            at = node._at
            print(f"{at.file}:{at.line}: {name}: {issue.describe()}", file=sys.stderr)
            count += 1
    return count


def _cmd_gen(target: str) -> None:
    file, name = target, None
    if not target.endswith(".py") and ":" in target:
        file, _, name = target.rpartition(":")
    path = Path(file).resolve()
    if not path.is_file():
        sys.exit(f"dataplane: no file {file}")
    package = _find_package(_load(path), name)
    if _report_issues(package):
        sys.exit(1)
    sys.stdout.write(gen(package))


def run(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser(prog="dataplane")
    commands = parser.add_subparsers(dest="command", required=True)
    gen_parser = commands.add_parser("gen", help="check a package and generate code")
    gen_parser.add_argument(
        "target", help="FILE.py, or FILE.py:NAME to choose a Package"
    )
    args = parser.parse_args(argv)
    _cmd_gen(args.target)


def main() -> None:
    run(sys.argv[1:])


if __name__ == "__main__":
    main()
