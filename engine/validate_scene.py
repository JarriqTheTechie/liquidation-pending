"""Validate scene files and their referenced assets from the command line."""

from argparse import ArgumentParser
from collections.abc import Sequence
from pathlib import Path
import sys

from .collision import Bounds
from .navmesh import NavigationProfile
from .scene_file import load_scene


def main(argv: Sequence[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("scenes", type=Path, nargs="+", metavar="SCENE")
    parser.add_argument("--require-entity", action="append", default=[], metavar="NAME")
    parser.add_argument("--require-marker", action="append", default=[], metavar="NAME")
    parser.add_argument("--require-part", action="append", nargs=2, default=[], metavar=("PLACEMENT", "PART"))
    parser.add_argument("--require-clip", action="append", nargs=2, default=[], metavar=("PLACEMENT", "CLIP"))
    parser.add_argument("--profile", action="append", nargs=6, default=[],
                        metavar=("NAME", "WIDTH", "HEIGHT", "DEPTH", "SLOPE_DEGREES", "STEP_HEIGHT"))
    parser.add_argument("--require-route", action="append", nargs=3, default=[], metavar=("PROFILE", "START", "END"))
    args = parser.parse_args(argv)
    profiles: dict[str, NavigationProfile] = {}
    try:
        for name, width, height, depth, slope, step in args.profile:
            if name in profiles:
                raise ValueError(f"duplicate profile {name!r}")
            profiles[name] = NavigationProfile(name=name, bounds=Bounds(width=float(width), height=float(height),
                                               depth=float(depth)), max_slope_degrees=float(slope),
                                               max_step_height=float(step))
        routes = []
        for name, start, end in args.require_route:
            if name not in profiles:
                raise ValueError(f"route {start!r} to {end!r} specifies unknown profile {name!r}")
            routes.append((profiles[name], start, end))
    except ValueError as error:
        parser.error(str(error))
    status = 0
    for path in args.scenes:
        try:
            level = load_scene(path, required_entities=args.require_entity, required_markers=args.require_marker,
                               required_parts=args.require_part, required_clips=args.require_clip, required_routes=routes)
        except (ValueError, RuntimeError) as error:
            print(error, file=sys.stderr)
            status = 1
        else:
            print(f"{path}: valid ({len(level.scene.entities)} placements, {len(level.markers)} markers)")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
