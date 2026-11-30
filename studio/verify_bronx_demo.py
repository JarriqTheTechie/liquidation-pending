"""Play After the Sirens through its normal controls at 64 fixed ticks per second."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
from engine.input import Key, MouseButton
from studio.demo_bronx.main import AfterTheSirens, EXIT_X, MAX_STREET_WIDTH, PLAY_SIZE


HZ = 64
ROOMS = ("corner", "march", "printshop", "rail", "shelter")


def walk_to(game, x):
    for _ in range(14 * HZ):
        delta = x - game.controller.position.x
        if abs(delta) <= 8:
            return
        yield (Key.RIGHT,) if delta > 0 else (Key.LEFT,)
    raise AssertionError(f"Could not reach x={x} in {game.room.id} on {game.active_path}")


def wait_until(game, ready):
    while game.stage_seconds < ready or not game.controller.grounded:
        assert game.status == "playing", f"Caught in {game.room.id} at {game.elapsed:.1f}s"
        # Jump on the visible warning, and hold the button through the jump arc.
        incoming = any(h.destination is not None and h.path == game.active_path and
                       0 < h.countdown < .29 and abs(h.destination.x - game.controller.position.x) < 23
                       for h in game.hunters)
        yield (Key.SPACE,) if incoming or not game.controller.grounded else ()


def cross_to(game, path, destination_x):
    previous = game.active_path
    crossing = min(game.depth["crossings"], key=lambda row:
                   abs(row[previous]["x"] - game.controller.position.x) + abs(row[path]["x"] - destination_x))
    yield from walk_to(game, crossing[previous]["x"])
    yield ()
    yield (Key.E,)
    assert game.crossing is not None and game.crossing.id == crossing["id"], (game.room.id, crossing["id"])
    assert_visible_street(game, previous)
    shown_side = previous
    for _ in range(HZ):
        yield ()
        assert_visible_street(game, game.presented_path)
        if shown_side != game.presented_path:
            assert game.crossing_veil.visible and game.crossing_veil.opacity == 1.
            shown_side = game.presented_path
        if game.crossing is None:
            break
    assert game.active_path == path and game.crossing is None
    assert abs(game.controller.position.x - crossing[path]["x"]) < 1
    assert game.player.layer == game.path_layers[path]
    assert shown_side == path and not game.crossing_veil.visible


def assert_visible_street(game, path):
    for side, drawables in game.street_art.items():
        assert all(item.visible == (side == path) for item in drawables), (game.room.id, side, path)
    assert all(not actor.rig.visible for actor in game.hunters if actor.path != path)
    for index, marker in enumerate(game.markers):
        if game.stage_data["objectives"][index][1] != path:
            assert not marker.visible
    for pickup in game.shooter.room.pickups:
        if pickup.path != path:
            assert not game.shooter._sprites[pickup.id][0].visible


def camera_and_combat():
    game = AfterTheSirens(immediate=True)
    game.controller.teleport(engine.Vec2(900, 386))
    camera = game.scene.camera2d
    for size in (PLAY_SIZE, (1280, 720), (2560, 1080)):
        game.scene.viewport = engine.Viewport(window_size=size)
        game._animate_player()
        game.view.update(0., snap=True)
        assert size[0] / camera.zoom <= MAX_STREET_WIDTH + .01
        feet = camera.world_to_screen(engine.Vec2(900, 410), game.scene.viewport)
        assert abs(feet.y / size[1] - .75) < .001
    game.scene.viewport = engine.Viewport(window_size=PLAY_SIZE)
    game._animate_player()
    game.view.update(0., snap=True)
    assert abs(48 * camera.zoom - 236) < 1
    assert_visible_street(game, "near")

    floor_frame = camera.position.y
    for x in (25, 1895):
        game.controller.teleport(engine.Vec2(x, 339))
        game._animate_player()
        game.view.update(0., snap=True)
        assert camera.position.y == floor_frame
        assert camera.position.x >= 0 and camera.position.x + PLAY_SIZE[0] / camera.zoom <= 1920.01
        point = camera.world_to_screen(game.controller.position, game.scene.viewport)
        assert 0 < point.x < PLAY_SIZE[0] and 116 < point.y < PLAY_SIZE[1]
    game.controller.teleport(engine.Vec2(900, 386))
    game._animate_player()
    game.view.update(0., snap=True)

    hunter = game.hunters[0]
    hunter.cool = 0.
    hunter.rig.transform.position = engine.Vec2(1110, 386)
    game._update_pursuit(1 / HZ, crossing=False)
    assert not game._pursuer_in_frame(hunter)
    assert hunter.destination is None and not hunter.telegraph.visible and game.health == 100
    hunter.rig.transform.position = engine.Vec2(1000, 386)
    game._update_pursuit(1 / HZ, crossing=False)
    assert hunter.destination is not None and hunter.telegraph.visible

    # The warning would have landed on this tick. Panning the shooter out cancels it.
    hunter.countdown = 1 / HZ
    camera.position = engine.Vec2(600, camera.position.y)
    game._update_pursuit(1 / HZ, crossing=False)
    assert hunter.destination is None and not hunter.telegraph.visible and game.health == 100

    game.view.update(0., snap=True)
    game._update_pursuit(1 / HZ, crossing=False)
    assert hunter.countdown == 1.05 and hunter.telegraph.visible
    game._update_pursuit(1 / HZ, crossing=True)
    assert hunter.destination is None and not hunter.telegraph.visible and game.health == 100
    game._update_pursuit(1 / HZ, crossing=False)
    assert hunter.countdown == 1.05
    game._update_pursuit(.9, crossing=False)
    assert game.health == 100
    game._update_pursuit(.16, crossing=False)
    assert game.health == 82

    aim = camera.world_to_screen(hunter.rig.transform.position, game.scene.viewport)
    viewport = game.scene.viewport
    engine.run_headless(scene=game.manager, controls=game.controls, ticks=1,
                        inputs=lambda _: engine.InputFrame(held=frozenset((MouseButton.LEFT,)), pointer=aim,
                                                           viewport=viewport))
    assert game.shooter.last_shot and game.shooter.last_shot.hit == hunter.identity, game.shooter.last_shot
    print("Passed cropped cameras, camera-gated enemy fire, crossing cancellation, and pointer aim.", flush=True)


def campaign(game):
    assert game.status == "title"
    yield (Key.ENTER,)
    yield ()
    crossed = tasks = 0
    for room_id in ROOMS:
        assert (game.room.id, game.status, game.objective) == (room_id, "playing", 0)
        stage = game.stage_data
        assert game.shooter.weapon.id == stage["weapon"]
        for index, (x, path, name) in enumerate(stage["objectives"]):
            if path != game.active_path:
                yield from cross_to(game, path, x)
                crossed += 1
            yield from walk_to(game, x)
            yield ()
            yield (Key.E,)
            ready = stage["seconds"] * (0., .29, .64)[index]
            if game.stage_seconds < ready:
                assert game.objective == index, f"{name} accepted before its time"
                yield from wait_until(game, ready)
                yield ()
                yield (Key.E,)
            assert game.objective == index + 1, f"{room_id}: {name}"
            tasks += 1
        if game.active_path != "near":
            yield from cross_to(game, "near", EXIT_X)
            crossed += 1
        yield from walk_to(game, EXIT_X)
        yield ()
        assert game.stage_seconds < stage["seconds"]
        yield (Key.E,)
        assert game.room.id == room_id and game.status == "playing" and not game.exit.visible
        yield from wait_until(game, stage["seconds"])
        yield ()
        assert game.exit.visible
        yield (Key.E,)
        print(f"{room_id} complete at {game.elapsed:.2f}s", flush=True)
    assert (game.status, tasks, crossed) == ("won", 15, 12), (game.status, tasks, crossed)
    assert game.elapsed >= 300 and game.health > 0
    assert game.card_title.text == "ISAIAH MADE IT"
    won_time = game.elapsed

    # Restart from victory, then let one pursuer catch the stationary player and retry.
    yield ()
    yield (Key.ENTER,)
    assert game.status == "playing" and game.room.id == ROOMS[0] and game.elapsed == 0
    yield from walk_to(game, 925)
    for _ in range(90 * HZ):
        if game.status == "lost":
            break
        yield ()
    assert game.status == "lost" and game.health == 0
    yield (Key.ENTER,)
    assert (game.status, game.room.id, game.health, game.elapsed, game.objective) == ("playing", ROOMS[0], 100, 0, 0)
    print(f"Passed {tasks} objectives and {crossed} crossings in {won_time:.2f}s. Loss and retry passed.")


def main():
    with TemporaryDirectory() as saves, patch.dict(os.environ, {"STUDIO_RULE_SAVE_DIR": saves}):
        camera_and_combat()
        game = AfterTheSirens()
        run = campaign(game)
        finished = False

        def sample(_tick):
            nonlocal finished
            try:
                return engine.InputFrame(held=frozenset(next(run)))
            except StopIteration:
                finished = True
                engine.request_quit()
                return engine.InputFrame()

        engine.run_headless(scene=game.manager, controls=game.controls, ticks=450 * HZ,
                            fixed_step=engine.FixedStep(hz=HZ), inputs=sample)
        assert finished, f"Timed out in {game.room.id} at {game.elapsed:.2f}s (objective {game.objective})"


if __name__ == "__main__":
    main()
