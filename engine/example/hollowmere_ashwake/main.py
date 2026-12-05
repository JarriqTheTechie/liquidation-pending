"""Launch this editable Hollowmere side-view game."""

from pathlib import Path

from engine.sideview_game import run_sideview


def main() -> None:
    run_sideview(Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
