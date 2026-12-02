"""Resolve the normal visible frame of an actor or effect without running a project script."""

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

from .assets import AssetDirectory
from .checkpoint_art import INACTIVE_FLAG, bellhop_flag
from .coop_mechanics import partner_sprite
from .geometry import Color
from .room_mechanics import combat_sprite
from .scene import SceneFile
from .starters import STARTERS, StarterProject
from .world2d import Sprite, Vec2


_NPC_KINDS = {"enemy", "enemy-patrol", "enemy-chase", "enemy-flee", "enemy-guard",
              "sight", "hearing", "guard-search", "call-help", "follow-npc", "escort-npc"}


def _resolve_texture(sprite: Sprite, assets: AssetDirectory, root: Path) -> Sprite:
    if isinstance(sprite.texture, (str, Path)):
        source = assets._path(sprite.texture)
        relative = source.relative_to(root)
        sprite.texture = relative.as_posix() if source.suffix.lower() == ".svg" else assets.texture(sprite.texture)
    return sprite


def _room(project: StarterProject, level: str | None) -> SceneFile:
    room_id = level or project.start_level
    path = project.root / project.levels[room_id]
    asset_root = json.loads(path.read_bytes())["asset_root"]
    (path.parent / asset_root).resolve().relative_to(project.root)
    return project._scene(room_id)


def _checkpoint(root: Path | None, level: str | None, starter: object) -> Sprite | None:
    if root is not None:
        manifest = json.loads((root / "game.json").read_bytes())
        starter = manifest.get("starter", "bellhop")
        if str(manifest.get("saveId", "")).startswith("lumenwake-"):
            project = StarterProject.load(root)
            marker = Sprite(project.art["chime"], size=Vec2(12, 16), tint=Color(.83, .80, .65))
            return _resolve_texture(marker, _room(project, level).assets, root)
    if starter == "bellhop":
        return Sprite(bellhop_flag(), tint=INACTIVE_FLAG, pivot=Vec2(0, 0), size=Vec2(22, 38))
    return None


def actor_preview(kind: str, slot: str, values: Mapping[str, Any], root: Path | None,
                  level: str | None) -> Sprite | None:
    """Sample the default visual; graphic overrides are displayed independently by Studio."""
    friendly = kind in ("escort-npc", "follow-npc") or values.get("behavior") in ("escort", "follow")
    if kind in _NPC_KINDS:
        if slot in ("warning", "destination"):
            return combat_sprite(slot)
        if slot != "graphic":
            return None
        if root is None or not values.get("entity"):
            return combat_sprite("companion" if friendly else "enemy")
    elif (kind, slot) in (("melee", "melee"), ("projectile", "projectile"), ("attack-telegraph", "warning")):
        return combat_sprite(slot)
    elif (kind, slot) == ("power-up", "graphic"):
        return combat_sprite(kind)
    elif (kind, slot) == ("checkpoint", "graphic"):
        return _checkpoint(root.resolve() if root else None, level, values.get("starter", "bellhop"))
    elif (kind, slot) != ("local-coop", "player-two"):
        return None

    partner = kind == "local-coop"
    if root is None:
        marker = partner_sprite(None)
        marker.visible = True
        return marker
    project = StarterProject.load(root)
    room = _room(project, level)
    entity = STARTERS[project.starter].player if partner else values.get("entity")
    if not isinstance(entity, str):
        return None
    actor = room.scene.get(room.scene.entity(entity))
    if partner:
        actor = partner_sprite(actor)
        actor.visible, actor.opacity = True, 1.
        if "idle" in actor.clips:
            actor.play("idle")
    if not isinstance(actor, Sprite):
        return combat_sprite("companion" if friendly else "enemy")
    return _resolve_texture(actor, room.assets, project.root)
