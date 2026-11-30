"""Run Signal Yard or a project created from its starter."""

from pathlib import Path

from engine.platformfighter_game import main


if __name__ == "__main__":
    main(Path(__file__).resolve().parent)
