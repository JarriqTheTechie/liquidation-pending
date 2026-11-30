"""Launch the authored top-down adventure in this folder."""

from pathlib import Path

from engine.adventure_view import launch


if __name__ == "__main__":
    launch(Path(__file__).resolve().parent)
