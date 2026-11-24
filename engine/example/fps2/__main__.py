"""Run Velvet Voltage with python -m engine.example.fps2."""

import argparse
from pathlib import Path

import engine
from engine.assets import AssetDirectory
from engine.audio import Audio
from engine.input import Controls, GamepadButton, Key, MouseButton
from engine.scene import Camera

from .actors import Actors
from .gameplay import Game
from .hud import Hud
from .level import build_level


def main(*, fullscreen: bool = False, music: bool = True) -> None:
    asset_dir = Path(__file__).with_name("assets")
    assets = AssetDirectory(asset_dir)
    soundtrack = Audio() if music else None
    music_playing = False
    game = Game()
    actors = Actors(assets, game)
    hud = Hud(assets)
    camera = Camera()
    controls = Controls(mouse_look=True)
    ready = True
    block_fire = False

    def update(seconds: float) -> None:
        nonlocal ready, block_fire, soundtrack, music_playing
        sideways = controls.left_stick.x + controls.held(Key.D) - controls.held(Key.A)
        forward = controls.left_stick.y + controls.held(Key.W, Key.UP) - controls.held(Key.S, Key.DOWN)
        trigger = (controls.mouse_captured and controls.held(MouseButton.LEFT)
                   or controls.held(Key.SPACE, GamepadButton.SOUTH))
        pressed = (controls.mouse_captured and controls.pressed(MouseButton.LEFT)
                   or controls.pressed(Key.SPACE, GamepadButton.SOUTH))
        if controls.pressed(Key.R, GamepadButton.NORTH):
            game.reset()
            ready = True
        elif not controls.focused or controls.pressed(Key.ESCAPE):
            ready = game.state == "playing"
        elif ready:
            if pressed:
                ready = False
                block_fire = True
        else:
            turn = controls.right_stick.x + controls.held(Key.RIGHT) - controls.held(Key.LEFT)
            game.update(seconds, sideways=sideways, forward=forward,
                        turn=controls.mouse_delta_x * 0.135 + turn * 120 * min(seconds, 0.1),
                        fire=(trigger or pressed) and not block_fire)
        if not trigger:
            block_fire = False
        camera.position = game.position
        camera.rotation_y_degrees = game.yaw_degrees
        actors.update(game, seconds, ready=ready, walking=bool(sideways or forward))
        hud.update(game, ready=ready)
        if soundtrack is not None:
            playing = not ready and game.state == "playing"
            if playing != music_playing:
                try:
                    if playing:
                        soundtrack.play("velvet-groove.wav", loop=True, channel="music")
                    else:
                        soundtrack.stop(channel="music")
                    music_playing = playing
                except RuntimeError as error:
                    print(f"Club music unavailable: {error}", flush=True)
                    soundtrack = None

    engine.run("FPS2 | Velvet Voltage", objects=[*build_level(assets), *actors.objects, *hud.objects],
               controls=controls, camera=camera, on_update=update, audio=soundtrack, asset_dir=asset_dir,
               window_size=(1920, 1080), fullscreen=fullscreen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fullscreen", action="store_true", help="Fill the desktop at its native resolution")
    parser.add_argument("--mute", action="store_true", help="Play without music or an audio device")
    args = parser.parse_args()
    main(fullscreen=args.fullscreen, music=not args.mute)
