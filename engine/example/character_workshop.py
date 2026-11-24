"""Character course for the motion workshop. All level geometry and bindings live here."""

from enum import Enum, auto

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import ActionMap, AxisBinding, GamepadButton, Key
from engine.scene import SceneObject


class Action(Enum):
    MOVE = auto()
    JUMP = auto()
    RESET = auto()
    DEBUG = auto()


class CharacterWorkshop:
    def __init__(self) -> None:
        self.actions = ActionMap({Action.JUMP: (Key.SPACE, GamepadButton.SOUTH), Action.RESET: Key.R,
                                  Action.DEBUG: Key.E}, axes={Action.MOVE: AxisBinding()})
        self.camera = engine.Camera(position=Position(x=6, y=6, z=-11), rotation_y_degrees=-27, pitch_degrees=-18,
                                    projection=engine.Orthographic(view_height=7))
        self.size = Bounds(width=0.6, height=1.4, depth=0.6)
        self.spawn = Position(x=0.55, y=3.2)
        self.body = Transform(position=self.spawn)
        self.platform = BoxCollider(bounds=Bounds(width=4, height=0.4, depth=2.8), transform=Transform())
        ramp = BoxCollider(bounds=Bounds(width=5.5, height=0.18, depth=2),
                           transform=Transform(position=Position(x=-4.35, y=0.98), roll_degrees=25))
        self.floor = Wall(center=Position(y=-0.25), bounds=Bounds(width=22, height=0.5, depth=12))
        self.beam = Wall(center=Position(x=0.55, y=4.25, z=0.1), bounds=Bounds(width=2.2, height=0.3, depth=0.55))
        self.world = CollisionWorld([self.floor, self.beam], colliders=[self.platform, ramp])
        self.debug = engine.CollisionDebug(self.world, enabled=False)

        start = Position(y=1.8)
        end = Position(y=1.8, z=0.5)
        keys = [engine.TransformKey(seconds=0, position=start),
                engine.TransformKey(seconds=3, position=end, rotation_y_degrees=20),
                engine.TransformKey(seconds=6, position=start)]
        self.animation = engine.AnimationPlayer(engine.TransformClip(keys), self.platform.transform, loop=True)
        self.animation.play()
        self.reset()

        cube = MeshData.cube()
        def box(size: Bounds, pose: Transform, color: Color) -> SceneObject:
            return SceneObject(mesh=cube, position=Position(), transform=pose, tint=color,
                               scale=Scale(x=size.width, y=size.height, z=size.depth))

        self.scene = engine.Scene([
            box(self.floor.bounds, Transform(position=self.floor.center), Color(0.25, 0.32, 0.34)),
            box(self.beam.bounds, Transform(position=self.beam.center), Color(0.8, 0.32, 0.22)),
            box(ramp.bounds, ramp.transform, Color(0.36, 0.64, 0.46)),
            box(self.platform.bounds, self.platform.transform, Color(0.3, 0.55, 0.85)),
            box(self.size, self.body, Color(1, 0.8, 0.3)),
            engine.Text("WASD / STICK MOVE   SPACE / SOUTH JUMP   R RESET   E DEBUG", inset_x=12, inset_y=12),
        ], on_update=self.update)

    def reset(self) -> None:
        self.animation.seek(0)
        self.controller = engine.CharacterController(self.world, position=self.spawn, bounds=self.size,
                                                     gravity=16, jump_speed=6)
        self.body.position = self.controller.position

    def update(self, seconds: float) -> None:
        if self.actions.pressed(Action.RESET):
            self.reset()
        if self.actions.pressed(Action.DEBUG):
            self.debug.enabled = not self.debug.enabled
        self.animation.update(seconds)
        move = self.actions.axis(Action.MOVE)
        velocity = Position(x=move.x, z=move.y).scaled(4)
        self.body.position = self.controller.step(seconds, planar_velocity=velocity, jump=self.actions.pressed(Action.JUMP))
