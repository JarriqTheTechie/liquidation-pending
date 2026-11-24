"""Interactive collision traces, moving platform, camera mount and input rebinding."""

from argparse import ArgumentParser
from enum import Enum, auto

import engine
from engine.animation import AnimationPlayer, TransformClip, TransformKey
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.debug import CollisionDebug
from engine.example.character_workshop import CharacterWorkshop
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import ActionMap, AxisBinding, GamepadButton, Key, StickSource
from engine.raycast import Ray
from engine.scene import SceneObject


class Action(Enum):
    MOVE = auto()
    DEBUG = auto()
    REPLAY = auto()
    CAMERA = auto()
    PAUSE = auto()
    REVERSE = auto()
    REBIND = auto()


class Workshop:
    def __init__(self) -> None:
        self.actions = ActionMap({Action.DEBUG: Key.E, Action.REPLAY: (Key.R, GamepadButton.SOUTH),
                                  Action.CAMERA: Key.C, Action.PAUSE: Key.SPACE, Action.REVERSE: Key.V,
                                  Action.REBIND: Key.TAB}, axes={Action.MOVE: AxisBinding()})
        self.alternate_keys = False
        self.player_size = Bounds(width=0.6, height=0.6, depth=0.6)
        self.start = Position(x=-2, y=0.35, z=2)
        self.player = Transform(position=self.start)
        self.platform = Transform()
        self.mount = Transform(position=Position(y=1))
        self.mount.reparent(self.platform)
        self.camera = engine.Camera(position=Position(y=8, z=-6), pitch_degrees=-36,
                                    projection=engine.Orthographic(view_height=8))
        platform_start = Position(x=-3, y=0.5, z=5)
        platform_end = Position(x=-1, y=0.5, z=6)
        clip = TransformClip([TransformKey(seconds=0, position=platform_start),
                              TransformKey(seconds=2, position=platform_end, rotation_y_degrees=65),
                              TransformKey(seconds=4, position=platform_start)])
        self.animation = AnimationPlayer(clip, self.platform, loop=True)
        self.animation.play()

        side = Wall(center=Position(x=2, y=0.5, z=4), bounds=Bounds(width=0.1, height=1, depth=6))
        back = Wall(center=Position(z=7, y=0.5), bounds=Bounds(width=4, height=1, depth=0.1))
        platform_size = Bounds(width=1.7, height=0.35, depth=0.65)
        self.world = CollisionWorld([side, back], colliders=[BoxCollider(bounds=platform_size, transform=self.platform)])
        self.debug = CollisionDebug(self.world)

        cube = MeshData.cube()
        def box(size: Bounds, pose: Transform, color: Color) -> SceneObject:
            return SceneObject(mesh=cube, position=Position(), transform=pose, tint=color,
                               scale=Scale(x=size.width, y=size.height, z=size.depth))

        walls = [box(w.bounds, Transform(position=w.center), Color(0.38, 0.45, 0.53)) for w in (side, back)]
        self.scene = engine.Scene([*walls, box(self.player_size, self.player, Color(1, 0.85, 0.35)),
                                   box(platform_size, self.platform, Color(0.45, 0.65, 1)),
                                   engine.Text("WASD MOVE   E DEBUG   R REPLAY   TAB REBIND", inset_x=12, inset_y=12),
                                   engine.Text("SPACE PAUSE   V REVERSE   C CAMERA", inset_x=12, inset_y=30)],
                                  on_update=self.update)
        self.replay()

    def replay(self) -> None:
        self.motion = self.world.move_and_slide(self.player_size, at=self.start, displacement=Position(x=6, z=4))
        self.player.position = self.motion.position
        self._trace()

    def _trace(self) -> None:
        self.debug.clear()
        self.debug.motion(self.motion)
        ray = Ray(origin=Position(x=-4, y=0.5, z=5), direction=Position(x=1))
        self.debug.ray(ray, length=7, hit=self.world.raycast(ray, max_distance=7))

    def update(self, seconds: float) -> None:
        pressed = self.actions.pressed
        if pressed(Action.DEBUG):
            self.debug.enabled = not self.debug.enabled
        if pressed(Action.REPLAY):
            self.replay()
        if pressed(Action.PAUSE):
            if self.animation.playing:
                self.animation.pause()
            else:
                self.animation.play()
        if pressed(Action.REVERSE):
            self.animation.reverse()
        if pressed(Action.CAMERA):
            parent = self.mount if self.camera.parent is None else None
            self.camera.reparent(parent, keep_world=True)
        if pressed(Action.REBIND):
            self.alternate_keys = not self.alternate_keys
            arrows = AxisBinding(left=Key.LEFT, right=Key.RIGHT, up=Key.UP, down=Key.DOWN, stick=StickSource.RIGHT)
            self.actions.rebind_axis(Action.MOVE, arrows if self.alternate_keys else AxisBinding())
        self.animation.update(seconds)
        self.mount.rotation_y_degrees += seconds * 6
        move = self.actions.axis(Action.MOVE)
        if move.x or move.y:
            delta = Position(x=move.x, z=move.y).scaled(3 * seconds)
            self.motion = self.world.move_and_slide(self.player_size, at=self.player.position, displacement=delta)
            self.player.position = self.motion.position
        self._trace()


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    course = parser.add_mutually_exclusive_group()
    course.add_argument("--levels", action="store_true", help="cross a checkpoint and switch levels")
    course.add_argument("--character", action="store_true", help="drop a character onto a moving platform")
    args = parser.parse_args()
    if args.levels:
        from engine.example.level_workshop import main as run_levels
        run_levels()
        return
    workshop = CharacterWorkshop() if args.character else Workshop()
    engine.run("Motion workshop", scene=workshop.scene, camera=workshop.camera, debug=workshop.debug,
               controls=workshop.actions.controls, fixed_step=engine.FixedStep())


if __name__ == "__main__":
    main()
