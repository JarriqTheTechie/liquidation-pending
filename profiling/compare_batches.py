"""Compare individual draws with meshes merged at scene load time."""

import argparse
from collections.abc import Callable, Sequence
from math import cos, radians, sin
from unittest.mock import patch

from engine import scene
from engine.assets import TextureData
from engine.geometry import Color, MeshData, Position, Transform, Vertex
from engine.input import Controls, Keyboard
from profiling.profile_engine import benchmark


def merge_objects(objects: Sequence[scene.SceneObject]) -> list[scene.SceneObject]:
    batches: list[scene.SceneObject] = []
    mesh = MeshData([], [])
    parent: Transform | None = None
    texture: TextureData | None = None

    def flush() -> None:
        nonlocal mesh
        if mesh.indices:
            batches.append(scene.SceneObject(mesh=mesh, position=Position(), transform=parent, texture=texture))
        mesh = MeshData([], [])

    for obj in objects:
        source = obj.mesh
        if not source.indices:
            continue
        if obj.transform is not parent or obj.texture is not texture or len(mesh.vertices) + len(source.vertices) > 65536:
            flush()
        parent = obj.transform
        texture = obj.texture
        if len(source.vertices) > 65536 or len(source.indices) % 3:
            # Let the renderer handle unusually large meshes and incomplete triangle lists.
            flush()
            batches.append(obj)
            continue
        if min(source.indices) < 0 or max(source.indices) >= len(source.vertices):
            raise ValueError("Mesh index refers to a missing vertex")
        base = len(mesh.vertices)
        angle = radians(obj.rotation_y_degrees)
        cosine, sine = cos(angle), sin(angle)
        for v in source.vertices:
            mesh.vertices.append(Vertex(
                x=obj.position.x + cosine * v.x + sine * v.z,
                y=obj.position.y + v.y,
                z=obj.position.z - sine * v.x + cosine * v.z,
                u=v.u, v=v.v,
                color=Color(v.color.red * obj.tint.red, v.color.green * obj.tint.green,
                            v.color.blue * obj.tint.blue),
            ))
        mesh.indices.extend(base + index for index in source.indices)
    flush()
    return batches


def run(name: str, mode: str, frames: int, warmup: int, cubes: int) -> None:
    show_scene = scene.show_scene

    def show(objects: Sequence[scene.SceneObject], *, camera: scene.Camera | None = None,
             title: str = "Engine", on_update: Callable[[float], None] | None = None,
             keyboard: Keyboard | None = None, controls: Controls | None = None,
             fixed_step: scene.FixedStep | None = None) -> None:
        draws = merge_objects(objects) if mode == "merged" else objects
        print(f"{mode} | {len(objects)} objects | {sum(bool(d.mesh.indices) for d in draws)} draws/frame")
        show_scene(draws, camera=camera, title=title, on_update=on_update, keyboard=keyboard, controls=controls,
                   fixed_step=fixed_step)

    with patch.object(scene, "show_scene", show):
        benchmark(name, frames, warmup, cubes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("room", "grid"))
    parser.add_argument("mode", choices=("original", "merged"))
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--warmup", type=int, default=60)
    parser.add_argument("--cubes", type=int, default=1024)
    args = parser.parse_args()
    if min(args.frames, args.warmup, args.cubes) < 1:
        parser.error("frames, warmup and cubes must be positive")
    run(args.scene, args.mode, args.frames, args.warmup, args.cubes)
