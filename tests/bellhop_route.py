"""Replay both Bellhop deliveries with the same inputs in the checkout or the exported game."""

from importlib import import_module
from typing import TYPE_CHECKING

import engine
from engine.input import Key

if TYPE_CHECKING:
    from engine.example.bellhop.main import Bellhop


JUMPS = (18, 99, 161, 269, 323, 417, 480, 530)


def complete_route(bellhop: "Bellhop") -> tuple[int, float]:
    rooftops = bellhop.game
    landings = [(170, 656), (225, 608), (278, 560), (237, 512), (203, 464), (245, 416),
                (282, 368), (237, 320), (192, 272), (238, 224), (279, 176), (241, 128), (160, 80)]
    flight = 0
    last_jump = -100
    cameras: list[float] = []

    def inputs(tick: int) -> engine.InputFrame:
        nonlocal flight, last_jump
        game = bellhop.game
        if game is rooftops:
            jump = any(0 <= tick - first < 30 for first in JUMPS)
            return engine.InputFrame(held=frozenset((Key.RIGHT, Key.SPACE) if jump else (Key.RIGHT,)))
        cameras.append(bellhop.scene.camera2d.position.y)
        p = game.player.transform.position
        if game.grounded and p.y + 16 <= landings[flight][1] + .01 and flight < len(landings)-1:
            flight += 1
        target = landings[flight][0]
        keys = set[Key]()
        if abs(target - p.x) > 2:
            keys.add(Key.RIGHT if target > p.x else Key.LEFT)
        if game.grounded and tick-last_jump > 6:
            last_jump = tick
        if tick-last_jump < 30:
            keys.add(Key.SPACE)
        return engine.InputFrame(held=frozenset(keys), viewport=engine.Viewport(window_size=(1024, 576)))

    engine.run_headless(scene=bellhop.manager, controls=bellhop.controls, ticks=1650, inputs=inputs)
    return rooftops.deaths, max(cameras) - min(cameras)


if __name__ == "__main__":
    game = import_module("main").Bellhop(resume=False)
    deaths, scroll = complete_route(game)
    assert game.game.won and game.scene.art_profile == "pixel-art"
    assert deaths == game.game.deaths == 0 and scroll > 400
    assert game.deliveries == {"rooftops": (8, 8), "tower": (6, 6)}
    print("Bellhop completed the 1,650-tick route with all 14 chimes and zero deaths.")
