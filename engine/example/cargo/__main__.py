"""Move a cargo crate along a loading platform with the arrow keys or left stick."""

from dataclasses import replace
from pathlib import Path

import engine
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import Color, MeshData, Position, Transform
from engine.input import Controls, Key
from engine.scene import Camera, SceneObject


ASSETS = Path(__file__).resolve().with_name("assets")
CRATE_SIZE = Bounds(width=1.0, height=0.8, depth=0.8)
TRAVEL_SPEED = 2.0  # Meters per second at full input.


def main() -> None:
    controls = Controls()
    crate_pose = Transform(position=Position(z=4))
    crate = engine.Model("crate.glb", texture="crate.png", transform=crate_pose)

    stop_size = Bounds(width=0.2, height=0.4, depth=1)
    stops = [Wall(center=Position(x=x, y=-0.2, z=4), bounds=stop_size) for x in (-1.8, 1.8)]
    world = CollisionWorld(stops)
    stop_mesh = MeshData.box(width=stop_size.width, height=stop_size.height, depth=stop_size.depth)
    bumpers = [SceneObject(mesh=stop_mesh, position=stop.center,
                           tint=Color(red=0.95, green=0.63, blue=0.16)) for stop in stops]
    platform = SceneObject(mesh=MeshData.box(width=4.1, height=0.10, depth=1.3),
                           position=Position(y=-0.45, z=4), tint=Color(red=0.30, green=0.36, blue=0.41))

    def update(seconds: float) -> None:
        sideways = controls.left_stick.x + controls.held(Key.RIGHT) - controls.held(Key.LEFT)
        direction = max(-1.0, min(1.0, sideways))
        # Keep a single step shorter than a bumper, even after the window was minimized.
        distance = direction * TRAVEL_SPEED * min(seconds, 0.05)
        if distance:
            destination = replace(crate_pose.position, x=crate_pose.position.x + distance)
            if not world.would_collide(CRATE_SIZE, at=destination):
                crate_pose.position = destination

    engine.run("Cargo | Arrow keys or left stick to move", objects=[platform, *bumpers, crate],
               camera=Camera(position=Position(y=0.5)), controls=controls, on_update=update, asset_dir=ASSETS)


if __name__ == "__main__":
    main()
