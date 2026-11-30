"""Lumenwake's platformer configuration and shared room placement types."""

from pathlib import Path
from typing import Self

from engine import PlatformerSettings2D
from engine.starters import Course as Course, Placement as Placement, StarterProject


ROOT = Path(__file__).resolve().parent


class Campaign(StarterProject):
    @classmethod
    def load(cls, root: Path = ROOT) -> Self:
        project = super().load(root)
        if project.starter != "bellhop":
            raise ValueError("Lumenwake requires the platformer starter")
        return project

    @property
    def movement(self) -> PlatformerSettings2D:
        value = super().movement
        assert isinstance(value, PlatformerSettings2D)
        return value
