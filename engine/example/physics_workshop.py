"""Walk from wood to a metal ferry, push two crates and follow the rider or the camera rail."""

from argparse import ArgumentParser
from enum import Enum, auto

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import ActionMap, AxisBinding, Key
from engine.scene import SceneObject


class Action(Enum):
    WALK = auto()
    PUSH = auto()


class PhysicsWorkshop:
    def __init__(self, *, rail_camera: bool = False) -> None:
        self.actions = ActionMap({Action.PUSH: Key.SPACE}, axes={Action.WALK: AxisBinding()})
        dock = Wall(center=Position(x=-4, y=-.25), bounds=Bounds(width=8, height=.5, depth=10), surface="wood")
        back = Wall(center=Position(z=-5, y=1.5, x=-4), bounds=Bounds(width=8, height=3, depth=.3))
        side = Wall(center=Position(x=-8, y=1.5), bounds=Bounds(width=.3, height=3, depth=10))
        roof = Wall(center=Position(x=-6, y=2.7), bounds=Bounds(width=3, height=.3, depth=5))
        self.platform = BoxCollider(bounds=Bounds(width=3, height=.5, depth=3),
                                    transform=Transform(), surface="metal")
        path = engine.SplinePath({"dock": Position(x=1.5, y=-.25), "bend": Position(x=3, y=-.25, z=2.6),
                                  "far": Position(x=7, y=-.25), "return": Position(x=3, y=-.25, z=-2.6)},
                                 closed=True)
        self.ferry = engine.SplineFollower(path, self.platform.transform, speed=.8)
        self.world = CollisionWorld([dock, back, side, roof])
        self.world.register(self.platform, dynamic=True)
        self.physics = engine.PhysicsWorld(self.world)
        crate = Bounds(width=.7, height=.7, depth=.7)
        self.first = self.physics.add_box(crate, position=Position(x=-6, y=.35, z=3), friction=.35)
        self.second = self.physics.add_box(crate, position=Position(x=-4.8, y=.35, z=3), mass=1.5, friction=.35)
        size = Bounds(width=.5, height=1.6, depth=.5)
        self.rider = engine.CharacterController(self.world, position=Position(x=-.6, y=.8), bounds=size)
        self.pawn = Transform(position=self.rider.position)
        self.chase = engine.ThirdPersonCamera(self.world, self.rider, preferred_distance=4)
        mount = Transform()
        self.rail = engine.SplineFollower(path, mount, speed=.8)
        rail = engine.Camera(position=Position(x=-2, y=3.5, z=-5), rotation_y_degrees=18, pitch_degrees=-28)
        rail.reparent(mount)
        self.camera = rail if rail_camera else self.chase

        cube = MeshData.cube()

        def box(bounds: Bounds, pose: Transform, tint: Color) -> SceneObject:
            return SceneObject(mesh=cube, position=Position(), transform=pose, tint=tint,
                               scale=Scale(x=bounds.width, y=bounds.height, z=bounds.depth))

        obstacles = [box(wall.bounds, Transform(position=wall.center), Color(.4, .43, .45)) for wall in (back, side, roof)]
        self.scene = engine.Scene([
            box(dock.bounds, Transform(position=dock.center), Color(.5, .31, .17)),
            box(self.platform.bounds, self.platform.transform, Color(.48, .69, .77)),
            box(size, self.pawn, Color(.98, .76, .26)),
            box(crate, self.first.transform, Color(.63, .38, .23)),
            box(crate, self.second.transform, Color(.73, .48, .26)), *obstacles,
            engine.Text("WASD MOVE   SPACE PUSH CRATE", inset_x=12, inset_y=12),
        ], physics=self.physics, on_update=self.update)

    def update(self, seconds: float) -> None:
        self.ferry.update(seconds)
        self.rail.update(seconds)
        axis = self.actions.axis(Action.WALK)
        self.pawn.position = self.rider.step(seconds, planar_velocity=Position(x=axis.x, z=axis.y).scaled(3))
        self.chase.update(seconds)
        if self.actions.pressed(Action.PUSH):
            self.first.apply_impulse(Position(x=3.5))


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--rail-camera", action="store_true", help="ride the camera on the ferry's spline")
    args = parser.parse_args()
    workshop = PhysicsWorkshop(rail_camera=args.rail_camera)
    engine.run("Physics workshop", scene=workshop.scene, camera=workshop.camera, controls=workshop.actions.controls,
               fixed_step=engine.FixedStep(hz=30, interpolate=True))


if __name__ == "__main__":
    main()
