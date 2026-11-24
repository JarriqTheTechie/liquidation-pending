"""Tools for creating, inspecting and exporting engine projects."""

from argparse import ArgumentParser
from collections.abc import Sequence
from pathlib import Path
import sys

from .project import create_project, discover, project_manifest
from .windows_export import export_windows


def main(argv: Sequence[str] | None = None) -> int:
    parser = ArgumentParser(prog="python -m engine", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="create a project and preserve existing files")
    new.add_argument("directory", type=Path)
    assets = commands.add_parser("assets", help="report dependencies and unique bytes for a scene or project")
    assets.add_argument("path", type=Path, help="scene JSON file or project directory")
    export = commands.add_parser("export", help="export a standalone Windows x64 game")
    export.add_argument("project", type=Path)
    export.add_argument("destination", type=Path, help="new output folder")
    export.add_argument("--runtime-zip", type=Path, help="offline copy of python-3.14.10-embed-amd64.zip")
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            create_project(args.directory)
            print(f"Project ready at {args.directory}. Run its main.py to launch.")
        elif args.command == "assets":
            path = args.path.resolve()
            if path.is_dir():
                result = project_manifest(path)
                root = path
            else:
                result = discover([path])
                root = path.parent
            print(result.describe(root))
            return 0 if result.complete else 1
        else:
            print(export_windows(args.project, args.destination, runtime_zip=args.runtime_zip))
    except (ValueError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
