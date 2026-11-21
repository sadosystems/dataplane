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
from dataplane.lower import resolve_enum, resolve_number
from dataplane.model import Enum, Number, Package, collect_types, packages_in
from dataplane.utils import diagnostic


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        diagnostic.fatal(f"can't load `{path}`")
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
            diagnostic.fatal(
                f"no Package named `{name}` in `{module.__name__}`",
                helps=[_choose_help(module.__name__)],
            )
    if not packages:
        diagnostic.fatal(
            f"no Package in `{module.__name__}`",
            helps=['make one with `Package(name="...")`'],
        )
    if len(packages) > 1:
        diagnostic.fatal(
            f"{len(packages)} Packages in `{module.__name__}`; choose one",
            helps=[_choose_help(module.__name__)],
        )
    return packages[0]


def _choose_help(module_name: str) -> str:
    names = ", ".join(f"`{p.name}`" for p in packages_in(module_name)) or "none"
    return f"use FILE.py:NAME; the Packages are {names}"


def _report_issues(package: Package) -> int:
    count = 0
    for name, node in collect_types(package).items():
        match node:
            case Number():
                ir = resolve_number(node)
            case Enum():
                ir = resolve_enum(node)
            case _:
                continue  # only Numbers and Enums are resolved so far
        for issue in ir.issues:
            diagnostic.error(issue.describe(), ir.origin._at, label=f"in `{name}`")
            count += 1
    return count


def _exit_if_issues(package: Package) -> None:
    """Report every issue in the package. If there are any, exit."""
    count = _report_issues(package)
    if not count:
        return
    s = "" if count == 1 else "s"
    diagnostic.fatal(
        f"could not generate `{package.name}` due to {count} previous error{s}"
    )


def _cmd_gen(target: str) -> None:
    file, name = target, None
    if not target.endswith(".py") and ":" in target:
        file, _, name = target.rpartition(":")
    path = Path(file).resolve()
    if not path.is_file():
        diagnostic.fatal(f"no file `{file}`")
    package = _find_package(_load(path), name)
    _exit_if_issues(package)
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
