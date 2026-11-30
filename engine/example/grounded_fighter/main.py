"""Launch the grounded fighter project in this folder."""

from pathlib import Path

from engine.platformfighter_game import main


if __name__ == "__main__":
    main(Path(__file__).resolve().parent)
