"""Explore Underbriar from Studio or the exported game."""

from pathlib import Path

from engine.sideview_game import Sideview as SideviewGame, run_sideview

ROOT = Path(__file__).resolve().parent


class Sideview(SideviewGame):
    default_root = ROOT


def main() -> None:
    run_sideview(ROOT)


if __name__ == "__main__":
    main()
