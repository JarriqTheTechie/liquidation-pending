"""Replay fixed-tick crate and platform motion headlessly and through both Windows GPU backends."""

from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count
import os
from unittest.mock import patch

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld, Wall
from engine.geometry import Matrix, MeshData, Position, Transform
from engine.scene import SceneObject, _WorldPlacement


@dataclass
class Replay:
    ticks: list[tuple[Position, Position, Position, Position, Position, Position]] = field(default_factory=list)
    draws: list[tuple[int, Position]] = field(default_factory=list)


def replay(render_fps: int | None, interpolate: bool = False) -> Replay:
    result = Replay()
    floor = Wall(center=Position(y=-.5), bounds=Bounds(width=30, height=1, depth=30))
    platform = BoxCollider(bounds=Bounds(width=1.5, height=.4, depth=1.5), transform=Transform(), surface="metal")
    world = CollisionWorld([floor], colliders=[platform])
    path = engine.SplinePath({"dock": Position(y=1, z=5), "bend": Position(x=1, y=1, z=5),
                              "turn": Position(x=2, y=1, z=6), "end": Position(x=4, y=1, z=6)})
    rail = engine.SplineFollower(path, platform.transform, speed=1.2)
    rider = engine.CharacterController(world, position=Position(y=2.1, z=5))
    physics = engine.PhysicsWorld(world)
    crate = Bounds(width=1, height=1, depth=1)
    a = physics.add_box(crate, position=Position(x=-2, y=.5, z=3))
    b = physics.add_box(crate, position=Position(x=0, y=.5, z=3), mass=2)
    a.apply_impulse(Position(x=7))

    def tick(dt: float) -> None:
        rail.update(dt)
        if len(result.ticks) >= 9:
            platform.transform.position += Position(x=2)
            if len(result.ticks) == 9:
                platform.transform.teleport(platform.transform.position)
        rider.step(dt)
        assert rider.ground_surface == "metal" and rider.relative_planar_speed < 1e-9
        result.ticks.append((a.transform.position, b.transform.position, a.velocity, b.velocity,
                             rider.position, platform.transform.position))
        if len(result.ticks) == 45:
            engine.request_quit()

    mesh = MeshData.cube()
    drawable = SceneObject(mesh=mesh, transform=platform.transform, position=Position())
    scene = engine.Scene([drawable, SceneObject(mesh=mesh, transform=a.transform, position=Position()),
                          SceneObject(mesh=mesh, transform=b.transform, position=Position())], physics=physics, on_update=tick)
    config = engine.FixedStep(hz=30, interpolate=interpolate)
    if render_fps is None:
        engine.run_headless(scene=scene, fixed_step=config, ticks=45)
        return result

    original = _WorldPlacement.update_pose

    def record(item: _WorldPlacement, matrix: Callable[[Transform], Matrix] = Transform.matrix) -> None:
        original(item, matrix)
        if item.obj is drawable:
            result.draws.append((len(result.ticks), Position(x=item.world[12], y=item.world[13], z=item.world[14])))

    with patch.object(_WorldPlacement, "update_pose", record), patch("engine._runtime.perf_counter",
                                                                   side_effect=count(0., 1/render_fps)):
        engine.run("Fixed-step physics replay", scene=scene, fixed_step=config, window_size=(320, 180))
    return result


def verify(expected: Replay, actual: Replay, *, intermediate: bool) -> None:
    assert actual.ticks == expected.ticks and len(actual.ticks) == 45
    a, b, va, vb, _, _ = actual.ticks[-1]
    assert b.x > .3 and b.x - a.x >= 1. - 1e-8
    assert a.y == b.y == .5 and va.length() == vb.length() == 0
    first = expected.ticks[0][-1]
    first_draws = [point for tick, point in actual.draws if tick == 1]
    assert first_draws
    if intermediate:
        # Four render frames for the first pair of simulation poses.
        for fraction in (.25, .5, .75):
            assert any(abs(point.x - first.x*fraction) < 1e-8 for point in first_draws)
    else:
        assert all(point == first for point in first_draws)
    teleport = [point for tick, point in actual.draws if tick == 10]
    assert teleport and all(point == expected.ticks[9][-1] for point in teleport)


def main() -> None:
    expected = replay(None)
    for driver in ("direct3d12", "vulkan"):
        with patch.dict(os.environ, SDL_GPU_DRIVER=driver):
            for rate, interpolate in ((30, False), (120, False), (120, True)):
                result = replay(rate, interpolate)
                verify(expected, result, intermediate=interpolate)
                print(f"{driver} {rate} render FPS, interpolation {interpolate}: "
                      f"{len(result.ticks)} matching ticks, {len(result.draws)} platform draws")


if __name__ == "__main__":
    main()
