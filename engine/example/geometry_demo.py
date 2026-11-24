"""Display a triangle, overlapping cubes, or a mixed scene. Distances are in meters."""

import argparse
from math import sin

from engine.geometry import Color, MeshData, MeshInstance, Position, Vertex
from engine.scene import Camera, SceneObject, show_mesh, show_scene


ORANGE = Color(red=0.98, green=0.34, blue=0.17)
TURQUOISE = Color(red=0.14, green=0.78, blue=0.85)
GOLD = Color(red=1.0, green=0.86, blue=0.36)
CORAL = Color(red=0.98, green=0.43, blue=0.19)
SKY_BLUE = Color(red=0.28, green=0.78, blue=0.96)


def triangle() -> MeshData:
    # Start at the shape's center. Positive x moves right and positive y moves up.
    bottom_left = Vertex(x=-0.9, y=-0.7, color=ORANGE)
    bottom_right = Vertex(x=0.9, y=-0.7, color=TURQUOISE)
    top = Vertex(x=0, y=0.7, color=GOLD)
    return MeshData.triangle(bottom_left, bottom_right, top)


def show_triangle() -> None:
    centered = MeshInstance(position=Position(z=3))
    show_mesh(triangle(), instances=[centered], title="Engine | triangle")


def show_cubes(*, reverse_draw_order: bool = False) -> None:
    cube = MeshData.cube(side_length=1.0)

    # The camera looks along +z, so the smaller z puts the coral cube closer.
    near_cube = MeshInstance(
        position=Position(x=-0.26, y=-0.12, z=3.35),
        tint=CORAL,
    )
    far_cube = MeshInstance(
        position=Position(x=0.49, y=0.28, z=4.25),
        tint=SKY_BLUE,
        rotation_y_degrees=-30,
    )
    draw_order = [near_cube, far_cube]
    if reverse_draw_order:
        draw_order.reverse()

    show_mesh(cube, instances=draw_order, title="Engine | cubes")


def show_mixed(*, pan_camera: bool = False) -> None:
    left_triangle = SceneObject(mesh=triangle(), position=Position(x=-0.8, z=3.5))
    right_cube = SceneObject(
        mesh=MeshData.cube(side_length=1.0),
        position=Position(x=0.8, z=3.5),
        tint=SKY_BLUE,
        rotation_y_degrees=-30,
    )
    camera = Camera(position=Position(z=-0.5))
    elapsed_seconds = 0.0

    def move_camera(seconds_since_last_frame: float) -> None:
        nonlocal elapsed_seconds
        elapsed_seconds += seconds_since_last_frame
        # Glide half a meter to either side while keeping both shapes in view.
        camera.position = Position(x=0.5 * sin(elapsed_seconds), z=-0.5)

    show_scene([left_triangle, right_cube], camera=camera, title="Engine | mixed",
               on_update=move_camera if pan_camera else None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=("triangle", "cubes", "mixed"), default="triangle", nargs="?")
    parser.add_argument("--reverse", action="store_true", help="Reverse the cube draw order")
    parser.add_argument("--pan", action="store_true", help="Move the camera in the mixed scene")
    args = parser.parse_args()
    if args.scene == "triangle":
        show_triangle()
    elif args.scene == "cubes":
        show_cubes(reverse_draw_order=args.reverse)
    else:
        show_mixed(pan_camera=args.pan)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
