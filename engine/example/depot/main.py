"""Walk the depot, collect parcels and use the marked doors to switch rooms."""

from argparse import ArgumentParser
from math import exp
from pathlib import Path

import engine
from engine import Vec2
from engine.assets import TextureData
from engine.control_prompts import ControlPrompt, PromptRow, prompt_text
from engine.geometry import Color
from engine.input import Controls, GamepadButton, Key, StickSource
from engine.rule_play import StarterRulePlay
from engine.starters import RoomProgress, RoomSession, StarterProject


ROOT = Path(__file__).resolve().parent
PLAYER_SIZE = Vec2(13, 12)
INK = Color(.094, .16, .18)
CREAM = Color(1., .93, .76)
GOLD = Color(1., .73, .34)


def mechanism_icon(kind: str) -> TextureData:
    """Readable floor markers for mechanisms in any Depot art pack."""
    rows = {"hazard": ("01111110", "12323231", "13333331", "12323231", "13333331", "12323231", "13333331", "01111110"),
            "switch": ("00044400", "00044400", "00114000", "01221000", "12222221", "13333331", "11111111", "00000000"),
            "plate": ("01111110", "12222221", "12333321", "12333321", "12333321", "12333321", "12222221", "01111110")}
    colors = ("00000000", "26404bff", "efa557ff", "684b4aff", "8fe8d4ff")
    return TextureData(width=8, height=8, rgba=bytes.fromhex("".join(colors[int(p)] for row in rows[kind] for p in row)))


class Depot:
    def __init__(self, root: Path = ROOT, *, level_id: str | None = None, audio: engine.Audio | None = None,
                 save_directory: Path | None = None, resume: bool = True) -> None:
        self.project = StarterProject.load(root)
        if self.project.starter != "depot":
            raise ValueError("Parcel Depot requires the depot starter")
        self.session = RoomSession(self.project)
        self.rules = StarterRulePlay(self.session, root=root, starter="depot", audio=audio,
                                     save_directory=save_directory, resume=resume and level_id is None)
        self.controls = Controls()
        self.initial = level_id or self.project.start_level
        self.total = sum(len(room.matching("pickup")) for room in self.session.courses.values())
        room, point = self.rules.saved_start or (self.initial, None)
        self.manager = engine.SceneManager(self._open(room, point))

    def _open(self, key: str, arrival: Vec2 | None = None, arrival_id: str = "") -> engine.SceneFile:
        level, self.room = self.project.open(key)
        self.scene = scene = level.scene
        self.saved = self.session.progress.setdefault(key, RoomProgress())
        actor = scene.entity("player")
        sprite = scene.get(actor)
        if not isinstance(sprite, (engine.Sprite, engine.CutoutRig)):
            raise ValueError("The player placement needs a sprite or an articulated rig")
        self.player = sprite
        self._locomotion = "idle"
        physical = scene.add_collider(actor, engine.Box2D(PLAYER_SIZE.x, PLAYER_SIZE.y), layer=1, mask=2)
        assert scene.collision2d is not None
        settings = self.project.movement
        assert isinstance(settings, engine.TopDownSettings2D)
        self.controller = engine.TopDownController2D(scene.collision2d, physical, settings=settings)
        self.controller.teleport(arrival if arrival is not None else self.room.spawn)
        self.colliders = {}
        if self.project.blank:
            width, height = self.room.width, self.room.height
            for center, size in (
                (Vec2(-8, height / 2), Vec2(16, height + 32)),
                (Vec2(width + 8, height / 2), Vec2(16, height + 32)),
                (Vec2(width / 2, -8), Vec2(width + 32, 16)),
                (Vec2(width / 2, height + 8), Vec2(width + 32, 16)),
            ):
                wall = scene.add(engine.Transform2D(position=center))
                scene.add_collider(wall, engine.Box2D(size.x, size.y), layer=2, mask=1)
        for obj in self.room.matching("solid"):
            crate = engine.Sprite("art/crate.png", size=obj.size, layer=1,
                                  transform=engine.Transform2D(position=obj.position + obj.size * .5))
            collider = scene.add_collider(scene.add(crate, name=obj.id), engine.Box2D(obj.size.x, obj.size.y), layer=2, mask=1)
            self.colliders[collider] = obj.id
        self.pickup_objects = self.room.matching("pickup")
        self.mechanisms = {obj.id: engine.Sprite(mechanism_icon(obj.kind), size=obj.size, layer=1,
                            transform=engine.Transform2D(position=obj.position + obj.size * .5))
                           for obj in self.room.matching("switch", "plate", "hazard")}
        for name, mechanism in self.mechanisms.items():
            scene.add(mechanism, name=name)
        self.pickups = [engine.Sprite(self.project.art["pickup"], size=Vec2(16, 16), layer=2,
                                      transform=engine.Transform2D(position=obj.position))
                        for obj in self.room.matching("pickup")]
        for i, pickup in enumerate(self.pickups):
            pickup.visible = i not in self.saved.collected
            scene.add(pickup, name=self.pickup_objects[i].id)
        for obj in self.room.matching("door"):
            scene.add(engine.Sprite(self.project.art["door"], size=obj.size, layer=1,
                                    transform=engine.Transform2D(position=obj.position + obj.size * .5)), name=obj.id)
        self._camera(0., snap=True)
        scene.on_update = self.update
        self._panel(8, 7, 142, 23, engine.Anchor.TOP_LEFT)
        self._label(self.room.name, 14, 12, 9, engine.Anchor.TOP_LEFT)
        if self.total or not self.project.blank:
            self._panel(8, 7, 138, 23, engine.Anchor.TOP_RIGHT)
        self.score = self._label("", 14, 12, 9, engine.Anchor.TOP_RIGHT, GOLD)
        self._panel(8, 6, 228, 15, engine.Anchor.BOTTOM_LEFT)
        self._prompt_row = PromptRow(scene, engine.ScreenLayout(anchor=engine.Anchor.BOTTOM_LEFT,
            inset_x=13, inset_y=9, height=7, reference_height=240, tint=CREAM, fit=(.93, 7 / 240)))
        self.prompt = self._prompt_row.label
        self.rules.bind_world(self.room, scene)
        self.rules.open(self.room, scene, self.player, arrival=arrival_id, colliders=self.colliders)
        self._refresh_hud()
        return level

    def _panel(self, x: int, y: int, width: int, height: int, anchor: engine.Anchor) -> None:
        self.scene.add(engine.FilledRect(layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y,
            width=width, height=height, reference_height=240, tint=INK, opacity=.96)))

    def _label(self, text: str, x: int, y: int, height: int, anchor: engine.Anchor,
               color: Color = CREAM) -> engine.Label:
        label = engine.Label(text, layout=engine.ScreenLayout(anchor=anchor, inset_x=x, inset_y=y,
            height=height, reference_height=240, tint=color))
        self.scene.add(label)
        return label

    def _camera(self, seconds: float, *, snap: bool = False) -> None:
        camera = self.scene.camera2d
        w, h = self.scene.viewport.window_size
        camera.zoom = max(h / self.project.camera_view_height, w / self.room.width, h / self.room.height)
        pos = self.controller.position
        view = Vec2(w / camera.zoom, h / camera.zoom)
        target = Vec2(max(0., min(self.room.width-view.x, pos.x-view.x/2)),
                      max(0., min(self.room.height-view.y, pos.y-view.y/2)))
        follow = 1. if snap else 1 - exp(-self.project.camera_follow * seconds)
        position = camera.position + (target - camera.position) * follow
        camera.position = Vec2(max(0., min(self.room.width - view.x, position.x)),
                               max(0., min(self.room.height - view.y, position.y)))

    def _refresh_hud(self) -> None:
        total = sum(len(state.collected) for state in self.session.progress.values())
        self.score.text = f"{self.project.pickup_label} {total}/{self.total}" if self.total or not self.project.blank else ""
        nearby = self.rules.interaction_target(self.room, self.controller.position, PLAYER_SIZE)
        if self.rules.notice:
            self._prompt_row.text(self.rules.notice)
        elif nearby is not None:
            label = f"Enter {self.session.courses[nearby.target_level].name}" if nearby.kind == "door" else "Operate switch"
            self._prompt_row.show(self.controls, (ControlPrompt(label, Key.E, GamepadButton.WEST),))
        elif total == self.total and total:
            action = ControlPrompt("Replay", Key.R, GamepadButton.START)
            self._prompt_row.text(f"All {self.project.pickup_label.lower()} found!   " + prompt_text(self.controls, (action,)))
        else:
            actions = [ControlPrompt("Move", "WASD", StickSource.LEFT)]
            if self.room.matching("door"):
                actions.append(ControlPrompt("Use door", Key.E, GamepadButton.WEST))
            self._prompt_row.show(self.controls, actions)

    def update(self, seconds: float) -> None:
        try:
            self._tick(seconds)
        finally:
            if self.rules.debug:
                self.rules.debug.tick_finished()

    def _tick(self, seconds: float) -> None:
        keys = self.controls
        self.rules.begin(keys, self.scene, self.room)
        if keys.pressed(Key.ESCAPE):
            engine.request_quit()
            return
        if keys.pressed(Key.R, GamepadButton.START):
            self.rules.restart()
            self.manager.switch_to(self._open(self.initial))
            return
        dx = int(keys.held(Key.RIGHT, Key.D, GamepadButton.DPAD_RIGHT)) - int(
            keys.held(Key.LEFT, Key.A, GamepadButton.DPAD_LEFT))
        dy = int(keys.held(Key.DOWN, Key.S, GamepadButton.DPAD_DOWN)) - int(
            keys.held(Key.UP, Key.W, GamepadButton.DPAD_UP))
        direction = Vec2(dx, dy) if dx or dy else Vec2(keys.left_stick.x, -keys.left_stick.y)
        previous = self.controller.position
        motion = self.controller.step(seconds, direction)
        if direction.x:
            self.player.flip_x = direction.x < 0
        if self.player.animation_controller is None:
            clip = "walk" if abs(motion.velocity.x) + abs(motion.velocity.y) > 1 else "idle"
            if clip != self._locomotion or not self.player.playing:
                self.player.play(clip)
            self._locomotion = clip
        point = self.controller.position
        self._camera(seconds)
        self.rules.observe(self.room, self.scene, self.controller, previous, PLAYER_SIZE * .5,
                           facing="left" if self.player.flip_x else "right", colliders=self.colliders)
        for i, sprite in enumerate(self.pickups):
            obj = self.pickup_objects[i]
            sprite.visible = i not in self.saved.collected and self.rules.visible(obj.id)
            delta = point - sprite.transform.position
            if i not in self.saved.collected and self.rules.enabled(obj) and abs(delta.x) <= 13 and abs(delta.y) <= 13:
                self.saved.collected.add(i)
                sprite.visible = False
                self.rules.emit("pickup.collected", obj.id, actor="player")
                total = sum(len(state.collected) for state in self.session.progress.values())
                self.rules.emit("score.changed", obj.id, previous=total-1, value=total)
                if total == self.total:
                    self.rules.emit("run.won")
        for obj in self.room.matching("switch", "plate", "hazard"):
            self.mechanisms[obj.id].visible = self.rules.visible(obj.id)
            if obj.kind == "hazard" and self.rules.enabled(obj) and self.rules.contains(obj, point, PLAYER_SIZE * .5):
                self.rules.emit("hazard.triggered", obj.id, actor="player")
                self.rules.emit("player.defeated", "player", reason="hazard")
                flags = self.room.matching("checkpoint")
                spawn = flags[self.saved.checkpoint].position if self.saved.checkpoint >= 0 else self.room.spawn
                self.controller.teleport(spawn)
                self.rules.animate(self.controller.velocity, respawned=True)
                self.rules.emit("object.teleported", "player", x=spawn.x, y=spawn.y)
                self.rules.emit("player.respawned", "player")
                self._camera(0., snap=True)
                self._refresh_hud()
                return
        for i, obj in enumerate(self.room.matching("checkpoint")):
            if i != self.saved.checkpoint and self.rules.enabled(obj) and self.rules.contains(obj, point, PLAYER_SIZE * .5):
                self.saved.checkpoint = i
                self.rules.emit("checkpoint.activated", obj.id)
                self.rules.checkpoint(obj.position)
        for obj in self.room.matching("goal"):
            if self.rules.enabled(obj) and self.rules.contains(obj, point, PLAYER_SIZE * .5):
                if obj.id not in self.saved.goals:
                    self.saved.goals.add(obj.id)
                    self.rules.emit("goal.reached", obj.id)
        self.rules.animate(motion.velocity)
        door = self.rules.interaction(self.room, point, PLAYER_SIZE, keys.pressed(Key.E, GamepadButton.WEST))
        if door is not None:
            room, destination = self.session.destination(door)
            self.manager.switch_to(self._open(room, destination, door.target_arrival))
            self.rules.checkpoint(destination)
            return
        self._refresh_hud()


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--level", metavar="ID")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--mute", action="store_true", help="launch silently")
    parser.add_argument("--new-game", action="store_true", help="start a fresh run")
    args = parser.parse_args()
    try:
        audio = None if args.mute else engine.Audio()
        game = Depot(level_id=args.level, audio=audio, resume=not args.new_game)
        if args.new_game:
            game.rules.restart()
            game.manager.switch_to(game._open(game.initial))
    except ValueError as error:
        parser.error(str(error))
    frames = 0

    def smoke(_seconds: float) -> None:
        nonlocal frames
        frames += 1
        if frames == 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls, asset_dir=ROOT,
               fixed_step=engine.FixedStep(hz=64), window_size=(960, 600), audio=audio,
               simulation=game.rules.simulation, on_frame=game.rules.run_frame(smoke if args.smoke else None, controls=game.controls))


if __name__ == "__main__":
    main()
