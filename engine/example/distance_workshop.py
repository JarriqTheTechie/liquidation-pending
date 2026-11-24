"""A checkerboard path, sharp sign and row of firs on a repeatable camera route."""
from dataclasses import replace
from math import cos, pi, sin

import engine
from engine.assets import TextureData
from engine.geometry import Color, MeshData, Position, Vertex, WHITE
from engine.scene import SceneObject


def checker(width: int, height: int, cell: int) -> TextureData:
    pixels = bytearray()
    for y in range(height):
        for x in range(width):
            value = 240 if ((x // cell) ^ (y // cell)) & 1 else 16
            pixels.extend((value, value, value, 255))
    return TextureData(width=width, height=height, rgba=bytes(pixels))


def tree(sides: int) -> MeshData:
    tint = Color(.12, .45, .22)
    vertices = [Vertex(x=0, y=3, color=tint), Vertex(x=0, y=0, color=tint)]
    for i in range(sides):
        angle = i * 2*pi/sides
        vertices.append(Vertex(x=.9*cos(angle), y=0, z=.9*sin(angle), color=tint))
    indices: list[int] = []
    for i in range(sides):
        a, b = 2+i, 2+(i+1)%sides
        indices.extend((0, a, b, 1, b, a))
    return MeshData(vertices, indices)


def course(*, reference: bool = False) -> list[SceneObject]:
    """Use reference=True to replay the same geometry on the original base-level renderer."""
    builder = engine.MeshBuilder()
    builder.add_quad((-4, 0, 12), (4, 0, 12), (4, 0, 0), (-4, 0, 0))
    tile, = builder.build()
    texture = checker(512, 512, 2)
    path_material = engine.Material() if reference else engine.Material(sampling="mipmap")
    path = [SceneObject(mesh=tile, texture=texture, material=path_material, position=Position(z=12*i)) for i in range(7)]
    crown = tree(36)
    trees = [SceneObject(mesh=crown, position=Position(x=x, z=z))
             for z in range(6, 80, 4) for x in (-4.6, 4.6)]
    if not reference:
        lods = (engine.MeshLOD(.19, tree(8)), engine.MeshLOD(.09, tree(3)))
        trees = [replace(obj, lods=lods) for obj in trees]
    sign_material = engine.Material() if reference else engine.Material(sampling="sharp")
    sign = SceneObject(mesh=MeshData.panel(width=1, height=1), texture=checker(8, 8, 1), material=sign_material,
                       position=Position(x=-1.4, y=1.9, z=8), tint=WHITE)
    return path + trees + [sign]


def pose(camera: engine.Camera, frame: float) -> None:
    camera.position = Position(x=.12*sin(frame*.09), y=1.6, z=frame*.18)
    camera.pitch_degrees = -6


def main() -> None:
    camera = engine.Camera()
    elapsed = 0.
    pose(camera, 0)

    def move(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds
        pose(camera, 23*(1-cos(elapsed*.6))/2)

    engine.run("Distance rendering", objects=course(), camera=camera, on_update=move)


if __name__ == "__main__":
    main()
