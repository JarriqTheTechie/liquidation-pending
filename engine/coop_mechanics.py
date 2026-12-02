"""Two locally controlled 2D actors with cooperative recovery and camera framing."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from math import hypot

from .assets import TextureData
from .character2d import CharacterController2D, PlatformerController2D, TopDownController2D
from .collision2d import Box2D
from .control_prompts import gamepad_button_label
from .geometry import Color
from .input import Controls, GamepadButton, GamepadState, InputDevice
from .mechanic_stages import Stage
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Camera2D, Sprite, Transform2D, Vec2


_PLAYER = TextureData(width=8, height=12, rgba=bytes(
    channel for y in range(12) for x in range(8)
    for channel in (113, 212, 255, 255 if (y < 3 and 2 <= x <= 5 or 3 <= y < 8 and 1 <= x <= 6
                                        or y >= 8 and x in (2, 3, 5, 6)) else 0)))


def partner_sprite(primary: object, *, layer: int = 0) -> Sprite:
    """Mirror the playable sprite, or use the co-op marker for a rigged primary."""
    if isinstance(primary, Sprite):
        return replace(primary, transform=Transform2D(), tint=Color(.53, .87, 1.),
                       layer=layer, visible=False, on_clip_event=None)
    return Sprite(_PLAYER, size=Vec2(17, 28), layer=layer, visible=False, sampling="nearest")


@dataclass(frozen=True, slots=True)
class CoopSpec:
    identity: str
    camera: str
    rescue_time: float
    revive_hold: float
    revive_range: float

    @classmethod
    def read(cls, stages: tuple[Stage, ...]) -> "CoopSpec | None":
        choices = [row for row in stages if row.kind == "local-coop"]
        if not choices:
            return None
        if len(choices) > 1:
            raise ValueError("Only one local co-op mechanic can be configured per room")
        row = choices[0]
        camera = row.text("camera", "shared")
        if camera not in ("shared", "split"):
            raise ValueError(f"{row.id}: camera must be shared or split")
        return cls(row.id, camera, row.number("rescueTime", 8., minimum=1.),
                   row.number("reviveHold", .6, minimum=.1), row.number("reviveRange", 46., minimum=8.))


class RoomCoop:
    def __init__(self, spec: CoopSpec, scene: Scene, primary: CharacterController2D, player_art: object,
                 layer: int, room_size: Vec2, emit: Callable[..., None], *, joined: bool = False,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.scene, self.primary = spec, scene, primary
        self.room_size, self.emit = room_size, emit
        self.joined = joined
        self.second: PlatformerController2D | TopDownController2D | None = None
        self.art: Sprite
        custom = (graphics or {}).get("@player-two")
        if custom:
            shape = primary.collider.shape
            footprint = Vec2(shape.width, shape.height) if isinstance(shape, Box2D) else Vec2(2 * shape.radius, 2 * shape.radius)
            size = player_art.size if isinstance(player_art, Sprite) and player_art.size else footprint
            self.art = Sprite(custom, size=size, layer=layer + 1, visible=False)
        else:
            self.art = partner_sprite(player_art, layer=layer + 1)
        entity = scene.add(self.art, name="player-two")
        collider = scene.add_collider(entity, primary.collider.shape, layer=primary.collider.layer,
                                      mask=primary.collider.mask)
        if isinstance(primary, PlatformerController2D):
            self.second = PlatformerController2D(primary.world, collider, settings=primary.settings,
                                                  mobility=primary.mobility)
        elif isinstance(primary, TopDownController2D):
            self.second = TopDownController2D(primary.world, collider, settings=primary.settings,
                                                mobility=primary.mobility)
        primary.world.set_enabled(collider, False)
        self.cameras = Camera2D(), Camera2D()
        self.last_camera: tuple[Vec2, float] | None = None
        self.base_zoom = scene.camera2d.zoom
        self.first_timer, self.second_timer, self.revive_first, self.revive_second = (0.,)*4
        self.was_first_down = False
        self.label = Label("", layout=ScreenLayout(anchor=Anchor.TOP_RIGHT,
            inset_x=10, inset_y=20, height=8, reference_height=240))
        scene.add(self.label)
        if joined:
            self._spawn_second()

    @property
    def position(self) -> Vec2 | None:
        return self.second.position if self.second and self.joined and not self.second_timer else None

    def _spawn_second(self) -> None:
        if self.second is None:
            return
        pos = self.primary.position
        for dx, dy in ((28, 0), (-28, 0), (0, -28), (0, 28)):
            point = pos + Vec2(dx, dy)
            if (10 <= point.x <= self.room_size.x-10 and 10 <= point.y <= self.room_size.y-10
                    and self.primary.world.can_place(self.second.collider, point)):
                pos = point
                break
        self.second.teleport(pos)
        self.primary.world.set_enabled(self.second.collider, True)
        self.art.opacity = 1.
        self.art.visible = True

    @staticmethod
    def _pad(controls: Controls) -> GamepadState | None:
        pads = tuple(controls.gamepads.values())
        return pads[1 if len(pads) > 1 else 0] if pads else None

    def _announce(self, name: str, target: str) -> None:
        self.emit("coop." + name, self.spec.identity, target=target)

    @staticmethod
    def _prompt(controls: Controls, action: str, pad: GamepadState | None) -> str:
        # A partner can be using a different device from the primary player.
        buttons = controls.action_buttons(action)
        labels = ([controls.action_label(action, InputDevice.KEYBOARD)]
                  if any(not isinstance(button, GamepadButton) for button in buttons) else [])
        gamepad = next((button for button in buttons if isinstance(button, GamepadButton)), None)
        if gamepad is not None:
            labels.append(gamepad_button_label(gamepad, pad))
        return " / ".join(labels) or "Unbound"

    def step(self, seconds: float, controls: Controls, *, first_down: bool, first_safe: Vec2,
             danger: Callable[[Vec2], bool]) -> tuple[bool, Vec2 | None]:
        """Return whether P1 waits for help and the spawn point for a P1 recovery."""
        second = self.second
        if second is None:
            return False, None
        controls.separate_players = True
        pad = self._pad(controls)
        joining = controls.action_pressed("coop.join", pad=pad)
        if joining:
            self.joined = not self.joined
            self.second_timer = self.revive_first = self.revive_second = 0.
            if self.joined:
                self._spawn_second()
            else:
                self.art.visible = False
                second.world.set_enabled(second.collider, False)
            self._announce("joined" if self.joined else "left", "player-two")
        if not self.joined:
            self.scene.split_cameras = None
            self.label.text = f"P2  {self._prompt(controls, 'coop.join', pad)} to join"
            self.was_first_down = False
            return False, None
        if not first_down:
            self.first_timer = self.revive_first = 0.
        elif not self.was_first_down:
            self.first_timer = self.spec.rescue_time
        self.was_first_down = first_down
        if not self.second_timer:
            left = controls.action_held("coop.left", pad=pad)
            right = controls.action_held("coop.right", pad=pad)
            up = controls.action_held("coop.up", pad=pad)
            down = controls.action_held("coop.down", pad=pad)
            dx: float = int(right)-int(left)
            dy: float = int(down)-int(up)
            if pad and not (dx or dy):
                dx, dy = pad.left_stick.x, -pad.left_stick.y
            if isinstance(second, TopDownController2D):
                second.step(seconds, Vec2(dx, dy))
            else:
                jump_pressed = controls.action_pressed("coop.jump", pad=pad)
                jump_held = controls.action_held("coop.jump", pad=pad)
                second.step(seconds, horizontal=dx, jump_pressed=jump_pressed, jump_held=jump_held)
            if dx:
                self.art.flip_x = dx < 0
            if self.art.clips:
                clip = "walk" if "walk" in self.art.clips and hypot(second.velocity.x, second.velocity.y) > 2 else "idle"
                if clip in self.art.clips and clip != self.art.clip_name:
                    self.art.play(clip)
            if danger(second.position) or second.position.y > self.room_size.y + 48:
                self.second_timer = self.spec.rescue_time
                if second.position.y > self.room_size.y:
                    second.teleport(first_safe)
                self.art.opacity = .45
                second.world.set_enabled(second.collider, False)
                self._announce("downed", "player-two")
        delta = second.position - self.primary.position
        nearby = hypot(delta.x, delta.y) <= self.spec.revive_range
        revived_at = None
        if first_down:
            self.first_timer = max(0., self.first_timer-seconds)
            rescue = controls.action_held("coop.revive", pad=pad)
            self.revive_first = self.revive_first+seconds if rescue and nearby and not self.second_timer else 0.
            if self.revive_first >= self.spec.revive_hold:
                revived_at = second.position
                self.first_timer = self.revive_first = 0.
                self._announce("revived", self.primary.collider.entity.name or "player")
        if self.second_timer:
            self.second_timer = max(0., self.second_timer-seconds)
            rescue = controls.action_held("interact")
            self.revive_second = self.revive_second+seconds if rescue and nearby and not first_down else 0.
            revived = self.revive_second >= self.spec.revive_hold
            if revived or not self.second_timer:
                self.second_timer = self.revive_second = 0.
                self._spawn_second()
                self.art.opacity = 1.
                if revived:
                    self._announce("revived", "player-two")
        self.label.text = (f"P2 help P1  {self._prompt(controls, 'coop.revive', pad)}" if self.first_timer else
                           f"P1 help P2  {self._prompt(controls, 'interact', controls.active_gamepad)}"
                           if self.second_timer else "P2 ready")
        return bool(first_down and self.first_timer and not self.second_timer), revived_at

    def frame_camera(self) -> None:
        camera = self.scene.camera2d
        if self.second is None or not self.joined:
            if self.last_camera == (camera.position, camera.zoom):
                camera.zoom = self.base_zoom
            self.last_camera = None
            self.scene.split_cameras = None
            return
        player, second = self.primary.position, self.second.position
        w, h = self.scene.viewport.window_size
        if self.last_camera is None or camera.zoom != self.last_camera[1]:
            self.base_zoom = camera.zoom
        zoom = self.base_zoom
        def place(view: Camera2D, at: Vec2, width: int, scale: float) -> None:
            span = Vec2(width/scale,h/scale)
            view.zoom = scale
            view.position = Vec2(max(0., min(self.room_size.x-span.x, at.x-span.x*.5)),
                                 max(0., min(self.room_size.y-span.y, at.y-span.y*.52)))
        if self.spec.camera == "split" and w > 1:
            place(self.cameras[0], player, w//2, zoom)
            place(self.cameras[1], second, w-w//2, zoom)
            self.scene.split_cameras = self.cameras
            camera.position, camera.zoom = self.cameras[0].position, zoom
        else:
            self.scene.split_cameras = None
            span = second - player
            zoom = min(zoom, w/(abs(span.x)+96.), h/(abs(span.y)+96.))
            place(camera, (player+second)*.5, w, zoom)
        self.last_camera = camera.position, camera.zoom
