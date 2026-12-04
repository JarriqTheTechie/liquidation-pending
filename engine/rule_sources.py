"""Translate actual fixed-tick controls, geometry, presentation and state changes into rule events."""

from collections.abc import Iterable, Mapping
from math import floor, hypot
from typing import Any

from .character2d import CharacterController2D, PlatformMotion2D
from .collision2d import Collider2D
from .input import Button, Controls, MouseButton
from .rules import RuleRuntime
from .tiles import TileLayer
from .world2d import Sprite, Vec2
from .cutout import CutoutRig


Rect = tuple[float, float, float, float]
_MISSING = object()


def _in(point: Vec2, box: Rect) -> bool:
    x, y, w, h = box
    return x <= point.x <= x + w and y <= point.y <= y + h


def _crosses(a: Vec2, b: Vec2, box: Rect) -> bool:
    """Slab intersection against the expanded zone; endpoints were already tested."""
    x, y, w, h = box
    near, far = 0.0, 1.0
    for origin, delta, low, high in ((a.x, b.x - a.x, x, x + w), (a.y, b.y - a.y, y, y + h)):
        if not delta:
            if not low <= origin <= high:
                return False
            continue
        t1, t2 = sorted(((low - origin) / delta, (high - origin) / delta))
        near, far = max(near, t1), min(far, t2)
        if near > far:
            return False
    return True


class RuleSources:
    """Create a fresh adapter on room activation so loading a room establishes new baselines."""

    def __init__(self, runtime: RuleRuntime) -> None:
        self.runtime = runtime
        self._last: dict[tuple[str, str], Any] = {}

    def _sample(self, group: str, key: str, value: Any) -> Any:
        previous = self._last.get((group, key), _MISSING)
        self._last[group, key] = value
        return previous

    def _emit(self, event: str, source: str = "", **data: Any) -> None:
        self.runtime.emit(event, source=source, data=data)

    def input(
        self,
        controls: Controls,
        bindings: Mapping[str, Iterable[Button]],
        *,
        context: str = "gameplay",
        pointer_target: str = "",
        spatial_inputs: bool = True,
    ) -> None:
        focus = self._sample("input", "focus", controls.focused)
        if focus is not _MISSING and focus != controls.focused:
            self._emit("window.focus_gained" if controls.focused else "window.focus_lost")
        device = controls.active_device.value
        old = self._sample("input", "device", device)
        if old is not _MISSING and old != device:
            self._emit("device.changed", previous=old, value=device)
        connected = controls.gamepad_connected
        old = self._sample("input", "controller", connected)
        if (old is _MISSING and connected) or (old is not _MISSING and old != connected):
            self._emit("controller.connected" if connected else "controller.disconnected")
        old_ctx = self._sample("input", "context", context)
        if old_ctx is not _MISSING and old_ctx != context:
            self._emit("input.context_changed", previous=old_ctx, value=context)
        for action, buttons in bindings.items():
            keys = tuple(buttons)
            mapped=action in controls.mechanic_bindings.axes
            down = controls.action_held(action) if mapped else controls.held(*keys)
            prior = self._sample("button", action, down)
            if prior is True and (not controls.focused or (old_ctx is not _MISSING and old_ctx != context)):
                self._emit("input.canceled", action=action)
                continue
            if (controls.action_pressed(action) if mapped else controls.pressed(*keys)):
                self._emit("input.pressed", action=action)
            if (controls.action_released(action) if mapped else controls.released(*keys)):
                self._emit("input.released", action=action)
        if not spatial_inputs:
            return
        for key, value in (
            ("leftX", controls.left_stick.x),
            ("leftY", controls.left_stick.y),
            ("rightX", controls.right_stick.x),
            ("rightY", controls.right_stick.y),
        ):
            old = self._sample("axis", key, value)
            self._threshold("axis.crossed", "", 0 if old is _MISSING else old, value, axis=key)
        for button in MouseButton:
            key = button.name.lower()
            if controls.pressed(button):
                point = controls.pointer_press or controls.pointer
                self._last["pointer", key] = pointer_target
                self._emit(
                    "pointer.pressed",
                    pointer_target,
                    button=key,
                    x=point.x if point else 0.0,
                    y=point.y if point else 0.0,
                    **({"target": pointer_target} if pointer_target else {}),
                )
            if controls.released(button):
                point = controls.pointer
                data = dict(button=key, x=point.x if point else 0.0, y=point.y if point else 0.0)
                if pointer_target:
                    data["target"] = pointer_target
                self._emit("pointer.released", pointer_target, **data)
                if pointer_target and self._last.get(("pointer", key)) == pointer_target:
                    self._emit("pointer.clicked", pointer_target, **data)
                self._last.pop(("pointer", key), None)

    def _threshold(self, name: str, source: str, old: float, value: float, **data: Any) -> None:
        for threshold in self.runtime.thresholds(name):
            if old < threshold <= value or value <= threshold < old:
                self._emit(
                    name,
                    source,
                    previous=old,
                    value=value,
                    threshold=threshold,
                    direction="up" if value > old else "down",
                    **data,
                )

    def health(self, target: str, before: float, after: float) -> None:
        """Publish the authored health thresholds crossed by a committed change."""
        self._threshold("health.crossed", target, before, after, target=target, amount=abs(after-before))

    def motion(
        self,
        source: str,
        controller: CharacterController2D,
        *,
        facing: str = "",
        collider_ids: Mapping[Collider2D, str] | None = None,
        platforms: Iterable[str] = (),
        jumped: bool = False,
        bounced: bool = False,
    ) -> None:
        m = controller.motion
        ids = collider_ids or {}

        def key(collider: Collider2D) -> str:
            return ids.get(collider) or (
                collider.entity.name or f"collider-{controller.world.colliders.index(collider)}"
            ).removeprefix("game/")

        contacts = {key(h.collider): h for h in m.contacts}
        old_contacts = self._sample("contact", source, set(contacts))
        if old_contacts is _MISSING:
            old_contacts = set()
        for target in sorted(contacts.keys() - old_contacts):
            normal = contacts[target].normal
            self._emit("contact.began", source, target=target, normalX=normal.x, normalY=normal.y)
            self._emit("impact.occurred", source, target=target, normalX=normal.x, normalY=normal.y)
            if self.runtime.starter == "bellhop":
                if abs(normal.x) > abs(normal.y):
                    self._emit("wall.hit", source, target=target)
                elif normal.y > 0:
                    self._emit("ceiling.hit", source, target=target)
        for target in sorted(old_contacts - contacts.keys()):
            self._emit("contact.ended", source, target=target)
        speed = hypot(m.velocity.x, m.velocity.y)
        prev_speed = self._sample("speed", source, speed)
        prior = 0 if prev_speed is _MISSING else prev_speed
        if bool(prior) != bool(speed):
            self._emit("movement.started" if speed else "movement.stopped", source, speed=speed)
        self._threshold("speed.crossed", source, prior, speed)
        if facing:
            old = self._sample("facing", source, facing)
            if old is not _MISSING and old != facing:
                self._emit("facing.changed", source, previous=old, value=facing)
        if self.runtime.starter != "bellhop":
            return
        prev_y = self._sample("vertical", source, m.velocity.y)
        if jumped:
            self._emit("jump.launched", source)
        if bounced:
            self._emit("movement.bounced", source)
        if prev_y is not _MISSING and prev_y < 0 <= m.velocity.y:
            self._emit("jump.apex", source)
        if prev_y is not _MISSING and prev_y <= 0 < m.velocity.y:
            self._emit("falling.started", source)
        support = key(m.support) if m.support else ""
        old = self._sample("support", source, support)
        if old is not _MISSING and old != support:
            self._emit("support.changed", source, **({"target": support} if support else {}))
            if old and not support:
                self._emit("ground.left", source, reason="jump" if jumped else "departed", target=old)
            if support and not old:
                self._emit("movement.landed", source, target=support)
            moving = set(platforms)
            if old in moving:
                self._emit("platform.left", source, target=old)
            if support in moving:
                self._emit("platform.boarded", source, target=support)

    def bind_platform(self, source: str, motion: PlatformMotion2D) -> None:
        previous = motion.on_endpoint

        def endpoint(side: str) -> None:
            if previous:
                previous(side)
            self._emit("platform.endpoint", source, reason=side)

        motion.on_endpoint = endpoint

    def spatial(self, source: str, position: Vec2, bounds: tuple[float, float], tile_size: Vec2) -> None:
        inside = 0 <= position.x < bounds[0] and 0 <= position.y < bounds[1]
        previous = self._sample("inside", source, inside)
        if previous is not _MISSING and previous != inside:
            self._emit("map.entered" if inside else "map.exited", source, x=position.x, y=position.y)
        tile = (floor(position.x / tile_size.x), floor(position.y / tile_size.y))
        old = self._sample("tile", source, tile)
        if old is not _MISSING and old != tile:
            self._emit("tile.entered", source, x=tile[0], y=tile[1])

    def zone(
        self, source: str, target: str, previous: Vec2, current: Vec2, bounds: Rect, half_size: Vec2 = Vec2(),
        *, was_eligible: bool = True, eligible: bool = True, continuous: bool = True
    ) -> None:
        """Source is the authored zone and target is the moving actor."""
        x, y, w, h = bounds
        expanded = (x - half_size.x, y - half_size.y, w + 2 * half_size.x, h + 2 * half_size.y)
        before, after = was_eligible and _in(previous, expanded), eligible and _in(current, expanded)
        if before != after:
            self._emit("zone.entered" if after else "zone.exited", source, actor=target)
        elif continuous and not after and _crosses(previous, current, expanded):
            self._emit("zone.crossed", source, actor=target)

    def proximity(self, source: str, target: str, distance: float, radius: float, *, eligible: bool = True,
                  previously_eligible: bool = True) -> None:
        inside = eligible and distance <= radius
        before = self._sample("proximity:" + source, target, inside)
        if not previously_eligible:
            before = False
        if before is not _MISSING and before != inside:
            self._emit(
                "proximity.entered" if inside else "proximity.exited",
                source,
                target=target,
                distance=distance,
            )

    def focus_target(self, source: str, target: str) -> None:
        before = self._sample("interact", source, target)
        prior = "" if before is _MISSING else before
        if prior != target:
            event = "target.changed" if prior and target else "target.gained" if target else "target.lost"
            self._emit(event, source, target=target or prior, previous=prior)

    def camera(self, target: str, bounds: Rect, objects: Mapping[str, Rect]) -> None:
        previous = self._sample("camera", "target", target)
        if previous is not _MISSING and previous != target and target:
            self._emit("camera.target_changed", target, target=target)
        x, y, w, h = bounds
        visible = {
            k
            for k, (ox, oy, ow, oh) in objects.items()
            if ox < x + w and x < ox + ow and oy < y + h and y < oy + oh
        }
        prior = self._sample("camera", "visible", visible)
        if prior is not _MISSING:
            for object_id in sorted(visible - prior):
                self._emit("camera.entered", object_id)
            for object_id in sorted(prior - visible):
                self._emit("camera.exited", object_id)

    def bind_sprite(self, source: str, sprite: Sprite | CutoutRig) -> None:
        previous = sprite.on_clip_event

        def report(name: str, clip: str, frame: int, marker: str) -> None:
            if previous:
                previous(name, clip, frame, marker)
            self._emit(name, source, clip=clip, frame=frame, marker=marker)

        sprite.on_clip_event = report

    def bind_tile(self, source: str, layer: TileLayer) -> None:
        previous = layer.on_tile_changed

        def report(x: int, y: int, old: int, new: int) -> None:
            if previous:
                previous(x, y, old, new)
            self._emit("tile.replaced", source, x=x, y=y, previous=old, value=new)

        layer.on_tile_changed = report

    def objects(self, objects: Mapping[str, bool]) -> None:
        previous = self._sample("world", "objects", dict(objects))
        if previous is _MISSING:
            return
        for name in sorted(objects.keys() - previous.keys()):
            self._emit("object.spawned", name)
        for name in sorted(previous.keys() - objects.keys()):
            self._emit("object.despawned", name)
        for name, visible in objects.items():
            if name in previous and previous[name] != visible:
                self._emit("object.shown" if visible else "object.hidden", name)

    def tags(self, source: str, tags: Iterable[str]) -> None:
        new = set(tags)
        old = self._sample("tags", source, new)
        if old is _MISSING:
            return
        for tag in sorted(new - old):
            self._emit("tag.added", source, tag=tag)
        for tag in sorted(old - new):
            self._emit("tag.removed", source, tag=tag)

    def menu(self, name: str, opened: bool) -> None:
        old = self._sample("menu", name, opened)
        if (old is _MISSING and opened) or (old is not _MISSING and old != opened):
            self._emit("menu.opened" if opened else "menu.closed", target=name)

    def ui_focus(self, name: str) -> None:
        old = self._sample("ui", "focus", name)
        if old is not _MISSING and name != old:
            self._emit("ui.focus_changed", target=name, previous=old, value=name)

    def button(self, name: str) -> None:
        self._emit("button.activated", target=name)

    def selection(self, control: str, value: str | int, confirm: bool = False) -> None:
        old = self._sample("selection", control, value)
        if old is not _MISSING and old != value:
            self._emit("selection.changed", target=control, previous=old, value=value)
        if confirm:
            self._emit("selection.confirmed", target=control, value=value)

    def setting(self, key: str, value: str | int | bool | float) -> None:
        old = self._sample("setting", key, value)
        if old is not _MISSING and old != value:
            self._emit("setting.changed", target=key, previous=old, value=value)
