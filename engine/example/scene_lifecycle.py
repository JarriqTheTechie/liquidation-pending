"""Rotate a crate. Space pauses or resumes, Right advances a tick, and E switches scenes."""

from pathlib import Path

import engine
from engine.geometry import Position, Transform
from engine.input import Key, Keyboard


def main() -> None:
    assets = engine.AssetDirectory(Path(__file__).with_name("cargo") / "assets")
    assets.preload("crate.glb", "crate.png")
    pose = Transform(position=Position(z=4))
    crate = engine.Model("crate.glb", texture="crate.png", transform=pose)
    simulation = engine.Simulation()
    keys = Keyboard()

    def spin(seconds: float) -> None:
        pose.rotation_y_degrees += 90 * seconds

    display = engine.Scene([crate], on_update=spin)
    instructions = engine.Scene([engine.Text("PRESS E TO RETURN")])
    scenes = engine.SceneManager(display)

    def handle_input(seconds: float) -> None:
        if keys.pressed(Key.E):
            scenes.switch_to(instructions if scenes.current is display else display)
        if keys.pressed(Key.SPACE):
            if simulation.paused:
                simulation.resume()
            else:
                simulation.pause()
        if simulation.paused and keys.pressed(Key.RIGHT):
            simulation.step()

    engine.run("Scene lifecycle", scene=scenes, asset_dir=assets, simulation=simulation,
               controls=keys, on_frame=handle_input)


if __name__ == "__main__":
    main()
