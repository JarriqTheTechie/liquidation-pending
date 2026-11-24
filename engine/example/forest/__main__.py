"""Launch the forest survey from the repository root."""

import argparse
from pathlib import Path

from .expedition import Expedition, default_save_dir
from .game import ForestGame


def main() -> None:
    parser = argparse.ArgumentParser(description="Alderwatch acoustic survey")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--mute", action="store_true")
    parser.add_argument(
        "--seed", type=int, help="Open the wilderness belonging to this seed"
    )
    parser.add_argument(
        "--save-dir", type=Path, default=default_save_dir(), help="World save directory"
    )
    parser.add_argument(
        "--weather",
        choices=("dynamic", "clear", "mist", "rain"),
        default="dynamic",
        help="Use moving weather fronts or preview a fixed condition",
    )
    options = parser.parse_args()
    journal = Expedition.open(options.save_dir, options.seed)
    try:
        print(f"Opening Alderwatch wilderness {journal.seed}...", flush=True)
        game = ForestGame(
            mute=options.mute, expedition=journal, weather=options.weather
        )
        try:
            game.run(fullscreen=options.fullscreen)
        finally:
            game.save()
    finally:
        journal.close()


if __name__ == "__main__":
    main()
