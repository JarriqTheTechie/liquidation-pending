"""Run the range with python -m engine.example.fps_example."""

from dataclasses import replace
from pathlib import Path

import engine
from engine.assets import AssetDirectory
from engine.geometry import MeshData, Position, Transform
from engine.input import Controls, GamepadButton, Key, MouseButton
from engine.scene import Camera, SceneObject

from .gameplay import RangeGame
from .hud import Hud
from .room import build_room


ASSETS = Path(__file__).with_name("assets")
SHOT_SECONDS = 0.16


def main() -> None:
    assets = AssetDirectory(ASSETS)
    game = RangeGame()
    controls = Controls(mouse_look=True)
    camera = Camera(position=game.position, rotation_y_degrees=game.yaw_degrees)
    view = Transform(position=game.position, rotation_y_degrees=game.yaw_degrees)
    target_pose = Transform(position=game.target_position)
    finish_pose = Position(y=-10)
    atlas = assets.texture("range_atlas.png")
    target = SceneObject(mesh=assets.mesh("target.glb"), position=Position(),
                         texture=atlas, transform=target_pose)

    # A miniature camera-mounted model fits inside the player's wall clearance.
    model = assets.mesh("blaster.glb")
    scale = 0.22
    blaster_mesh = MeshData([replace(v, x=v.x * scale, y=v.y * scale, z=v.z * scale)
                             for v in model.vertices], model.indices)
    grip = Transform()
    blaster = SceneObject(mesh=blaster_mesh, position=Position(), texture=atlas,
                          rotation_y_degrees=170, transform=grip)
    hud = Hud(assets)
    shot_left = 0.0
    feedback = "idle"
    was_captured = False

    def update(seconds: float) -> None:
        nonlocal shot_left, feedback, was_captured
        shot_left = max(0.0, shot_left - seconds)
        if controls.pressed(Key.R, GamepadButton.NORTH):
            game.reset()
            shot_left = 0.0
        else:
            turn = controls.right_stick.x + controls.held(Key.RIGHT) - controls.held(Key.LEFT)
            game.look(controls.mouse_delta_x * 0.14 + turn * 110 * min(seconds, 0.1))
            sideways = controls.left_stick.x + controls.held(Key.D) - controls.held(Key.A)
            forward = controls.left_stick.y + controls.held(Key.W, Key.UP) - controls.held(Key.S, Key.DOWN)
            game.walk(seconds, sideways=sideways, forward=forward)
            # The first click after releasing the pointer captures it for aiming.
            mouse_shot = controls.mouse_captured and was_captured and controls.pressed(MouseButton.LEFT)
            if not game.complete and (mouse_shot or controls.pressed(Key.SPACE, GamepadButton.SOUTH)):
                feedback = "hit" if game.fire() else "miss"
                shot_left = SHOT_SECONDS
                if game.complete:
                    print(f"Bay 01 cleared in {game.shots} shots. Accuracy {game.accuracy}%.", flush=True)
        was_captured = controls.mouse_captured
        camera.position = view.position = game.position
        camera.rotation_y_degrees = view.rotation_y_degrees = game.yaw_degrees
        target_pose.position = finish_pose if game.complete else game.target_position
        recoil = (shot_left / SHOT_SECONDS) ** 2
        grip.position = view.to_world(Position(x=0.061, y=-0.058 + 0.009 * recoil, z=0.151 - 0.016 * recoil))
        grip.rotation_y_degrees = game.yaw_degrees
        hud.update(game, feedback=feedback if shot_left else "idle")

    engine.run("Bay 01 | WASD move | Click to aim and fire | R restart | Esc release mouse",
               objects=[*build_room(assets), target, blaster, *hud.objects],
               controls=controls, camera=camera, on_update=update)


if __name__ == "__main__":
    main()
