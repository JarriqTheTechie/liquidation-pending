"""Validate side-view story and combat data for playtest and export."""

from pathlib import Path
from typing import Any

from .starters import RoomSession, StarterProject, STORY_STARTERS
from .story import Story


def story_dependencies(root: Path, config: dict[str, Any]) -> list[Path]:
    """Validate story data without importing the project entry point."""
    if config.get("starter") not in STORY_STARTERS:
        return []
    project = StarterProject.load(root)
    story = Story.load(root, RoomSession(project).courses)
    if project.starter == "platformfighter" and not story.combat.encounters:
        raise ValueError("A platform fighter needs at least one encounter with two fighters.")
    return [root / relative for relative in story.files]
