"""Present combat poses and cues from the same timeline used for contacts."""

from __future__ import annotations

from math import hypot
from typing import TYPE_CHECKING

import engine

from .assets import TextureData
from .combat_timeline import EFFECTS, Effect, TimelineSegment
from .geometry import Color
from .world2d import Vec2

if TYPE_CHECKING:
    from .combat2d import Fighter


def _effect(variant: Effect) -> TextureData:
    width, height = 48, 32
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            u, v = (x + .5) / width, (y + .5) / height
            if variant == "slash":
                strength = (.1 - abs(v - (.8 - .6 * u + .3 * u * u))) * 15. * (1. - abs(2. * u - 1.))
            elif variant == "dust":
                strength = max(1. - hypot((u - cx) * 5., (v - cy) * 3.5)
                               for cx, cy in ((.24, .64), (.47, .44), (.72, .6)))
            else:
                dx, dy = abs(u - .5), abs(v - .5)
                strength = max(.15 - dx - dy * .28, .16 - dy - dx * .33) * 11.
            pixels.extend((255, 255, 255, round(max(0., min(1., strength)) * 255)))
    return TextureData(width=width, height=height, rgba=bytes(pixels))


_ARTWORK = {variant: _effect(variant) for variant in EFFECTS}
_DURATION = .15


class CombatPresentation:
    """Position authored drawings and emit frame-entry cues for each fighter."""

    def __init__(self, scene: engine.Scene, audio: engine.Audio | None = None) -> None:
        self.scene, self.audio = scene, audio
        self._timeline_cursor: dict[str, tuple[int, int]] = {}
        self._attack_serial: dict[str, int] = {}
        self._pivots: dict[str, Vec2] = {}
        self._effects: dict[str, tuple[engine.Sprite, float]] = {}

    def _cue(self, fighter: Fighter, segment: TimelineSegment) -> None:
        if segment.sound and self.audio is not None:
            self.audio.play(segment.sound, channel=f"combat/{fighter.id}")
        if segment.effect is None:
            return
        existing = self._effects.pop(fighter.id, None)
        if existing is not None:
            self.scene.remove(existing[0])
        tint = Color(.84, .76, .66) if segment.effect == "dust" else Color(1., .81, .47)
        size = Vec2(64., 42.) if segment.effect == "dust" else Vec2(55., 38.)
        effect = engine.Sprite(_ARTWORK[segment.effect], size=size, layer=17, tint=tint, flip_x=fighter.facing < 0)
        box = segment.hitboxes[0] if segment.hitboxes else None
        x = (box.x + box.width * .5 if box is not None else 24.) * fighter.facing
        y = 17. if segment.effect == "dust" else box.y + box.height * .5 if box is not None else 0.
        effect.transform.position = fighter.position + Vec2(x, y)
        self.scene.add(effect)
        self._effects[fighter.id] = effect, _DURATION

    def update(self, fighter: Fighter, actor: engine.Sprite | engine.CutoutRig, seconds: float) -> None:
        existing = self._effects.get(fighter.id)
        if existing is not None and seconds:
            effect, remaining = existing
            remaining -= seconds
            if remaining <= 0.:
                self.scene.remove(effect)
                del self._effects[fighter.id]
            else:
                effect.opacity = remaining / _DURATION
                self._effects[fighter.id] = effect, remaining

        actor.flip_x = fighter.facing < 0
        if isinstance(actor, engine.Sprite):
            pivot = self._pivots.setdefault(fighter.id, actor.pivot)
            actor.pivot = Vec2(1. - pivot.x, pivot.y) if actor.flip_x else pivot

        move = fighter.move
        segment = fighter.pose_segment
        serial = fighter.attack_serial
        if segment is not None and move is not None and isinstance(actor, engine.Sprite):
            cursor = serial, segment.start_tick
            actor.show_frame(move.clip, segment.pose)
            if self._timeline_cursor.get(fighter.id) != cursor:
                self._cue(fighter, segment)
                self._timeline_cursor[fighter.id] = cursor
            self._attack_serial[fighter.id] = serial
            return

        drawn = self._timeline_cursor.pop(fighter.id, None) is not None
        new_attack = move is not None and self._attack_serial.get(fighter.id) != serial
        if move is not None:
            self._attack_serial[fighter.id] = serial
        clip = fighter.clip
        if clip not in actor.clips:
            clip = "jump" if not fighter.controller.grounded else "idle"
        if clip in actor.clips and (actor.clip_name != clip or drawn or new_attack):
            actor.play(clip, restart=drawn or new_attack)
