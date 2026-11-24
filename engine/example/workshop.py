"""Arrows look around, E selects, Space sweeps the block, and R switches scenes."""

from dataclasses import replace
from pathlib import Path

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import Key, Keyboard
from engine.raycast import Ray
from engine.scene import SceneObject

ASSETS = Path(__file__).with_name("assets")
TEAL = Color(red=0.2, green=0.85, blue=0.8)
GOLD = Color(red=1, green=0.65, blue=0.18)


def main() -> None:
    camera = engine.Camera()
    keys = Keyboard()
    audio = engine.Audio()
    cube = MeshData.cube()
    rotating = Transform(position=Position(z=4), scale=Scale(x=1.25, y=0.8))
    comparison = Transform(position=Position(x=-1.6, z=4), scale=rotating.scale)
    lit = SceneObject(mesh=cube, position=Position(), transform=rotating, tint=TEAL,
                      material=engine.Material(lit=True))
    unlit = replace(lit, transform=comparison, material=engine.Material())
    child = SceneObject(mesh=cube, position=Position(y=0.75), transform=rotating,
                        scale=Scale(x=0.2, y=0.2, z=0.2), tint=GOLD)
    cursor = SceneObject(mesh=cube, position=Position(z=0.5), transform=camera,
                         scale=Scale(x=0.003, y=0.003, z=0.003))

    block_bounds = Bounds(width=0.3, height=0.3, depth=0.3)
    start = Position(x=-1.4, y=-1, z=4)
    block_pose = Transform(position=start)
    block = SceneObject(mesh=cube, position=Position(), transform=block_pose,
                        scale=Scale(x=0.3, y=0.3, z=0.3), tint=GOLD)
    stop = Wall(center=Position(x=1.4, y=-1, z=4), bounds=Bounds(width=0.04, height=0.6, depth=0.6))
    barrier = SceneObject(mesh=MeshData.box(width=stop.bounds.width, height=stop.bounds.height,
                                            depth=stop.bounds.depth), position=stop.center)
    unit_box = Bounds(width=1, height=1, depth=1)
    subjects = (BoxCollider(bounds=unit_box, transform=rotating), BoxCollider(bounds=unit_box, transform=comparison))
    world = CollisionWorld([stop], colliders=subjects)
    legend = engine.Text("Arrows: look   E: select   Space: sweep   R: switch scene", inset_x=12, inset_y=12)
    status = engine.Text("Lit and unlit", anchor=engine.Anchor.BOTTOM_RIGHT, pixel_scale=2, inset_x=12, inset_y=12)
    scene = engine.Scene([lit, unlit, child, block, barrier, cursor, legend, status])
    intermission = engine.Scene([engine.Text("Empty scene - R to return", anchor=engine.Anchor.CENTER, pixel_scale=2)])
    manager = engine.SceneManager(scene)

    def message(value: str) -> None:
        nonlocal status
        scene.remove(status)
        status = replace(status, text=value)
        scene.add(status)

    def update(dt: float) -> None:
        yaw = keys.held(Key.RIGHT) - keys.held(Key.LEFT)
        pitch = keys.held(Key.UP) - keys.held(Key.DOWN)
        camera.rotation_y_degrees += yaw * 60 * dt
        camera.pitch_degrees = max(-80, min(80, camera.pitch_degrees + pitch * 60 * dt))
        rotating.rotation_y_degrees = (rotating.rotation_y_degrees + 30 * dt) % 360
        rotating.roll_degrees = 15
        comparison.rotation_y_degrees = rotating.rotation_y_degrees
        comparison.roll_degrees = rotating.roll_degrees
        if keys.pressed(Key.R):
            manager.switch_to(intermission if manager.current is scene else scene)
            return
        if manager.current is intermission:
            return
        if keys.pressed(Key.E):
            ray = Ray(origin=camera.position, direction=camera.forward())
            selected = world.raycast(ray)
            if selected is None:
                message("Nothing selected")
            else:
                name = "Lit mesh" if selected.collider is subjects[0] else (
                    "Unlit mesh" if selected.collider is subjects[1] else "Barrier")
                message(f"{name} at {selected.distance:.2f} m")
                audio.play("selection.wav")
        if keys.pressed(Key.SPACE):
            contact = world.sweep(block_bounds, at=start, displacement=Position(x=20))
            if contact is not None:
                block_pose.position = contact.position
                message(f"20 m sweep stopped after {contact.distance:.2f} m")
                audio.play("selection.wav")

    engine.run("Engine workshop", scene=manager, controls=keys, camera=camera, audio=audio,
               asset_dir=ASSETS, on_update=update, fixed_step=engine.FixedStep())


if __name__ == "__main__":
    main()
