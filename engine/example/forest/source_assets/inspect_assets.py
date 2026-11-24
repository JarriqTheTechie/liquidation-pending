"""Orbit the Douglas-fir source model and its forest-floor material sample."""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from functools import partial
from math import atan2, cos, degrees, exp, radians, sin, tau
from pathlib import Path
from random import Random

import engine
from engine._runtime import _run_window
from engine.assets import AssetDirectory, TextureData, load_png
from engine.geometry import WHITE, Color, MeshData, Position, Vertex
from engine.input import Controls, Key
from engine.scene import (
    Camera,
    DirectionalLight,
    Material,
    Perspective,
    Scene,
    SceneManager,
    SceneObject,
)
from engine.ui import Anchor, Text

from ..trail_materials import material_detail
from .fern import fern_mesh
from .hero_tree import HEIGHT, tree_parts
from .preview_renderer import InspectorRenderer

_FOLDER = Path(__file__).resolve().parent
_VIEWS = ("roots", "bark", "floor", "bough", "tree")
_ORIGIN = Position()
_UP = Position(y=1)
_LIT = Material(lit=True)


def _point(x: float, y: float, z: float) -> Position:
    return Position(x=x, y=y, z=z)


def _unit(p: Position) -> Position:
    return p.scaled(1.0 / max(0.00001, p.length()))


def _vertex(
    p: Position, n: Position, color: Color = WHITE, u: float = 0, v: float = 0
) -> Vertex:
    return Vertex(x=p.x, y=p.y, z=p.z, color=color, normal=n, u=u, v=v)


def _mesh_batches(mesh: MeshData) -> Iterator[MeshData]:
    """Keep triangle material boundaries and the engine's unsigned-16 vertex indices."""
    if len(mesh.vertices) <= 65535:
        yield mesh
        return
    vertices: list[Vertex] = []
    indices: list[int] = []
    remap: dict[int, int] = {}
    for i in range(0, len(mesh.indices), 3):
        triangle = mesh.indices[i : i + 3]
        if len(vertices) + 3 > 65535:
            yield MeshData(vertices, indices)
            vertices, indices, remap = [], [], {}
        for index in triangle:
            if index not in remap:
                remap[index] = len(vertices)
                vertices.append(mesh.vertices[index])
            indices.append(remap[index])
    if indices:
        yield MeshData(vertices, indices)


def _moss(x: float, z: float) -> float:
    return min(
        1.0,
        max(
            0.0,
            0.54
            + 0.31 * sin(1.65 * x + 0.71 * z)
            + 0.19 * cos(1.45 * z - 0.72 * x)
            + 0.12 * sin(5.7 * x - 2.5 * z) * sin(3.4 * z)
            + 0.07 * sin(10.4 * z + 1.3 * x),
        ),
    )


def _height(x: float, z: float) -> float:
    return (
        0.026 * sin(2 * x - 0.9 * z)
        + 0.023 * cos(3.1 * z + x)
        + 0.044
        + 0.028 * _moss(x, z)
    )


def _floor() -> tuple[MeshData, MeshData]:
    top, sides = MeshData([], []), MeshData([], [])
    segments, rings = 144, 52
    for j in range(rings + 1):
        radius = j / rings
        for i in range(segments):
            a = i * tau / segments
            edge = 1.0 + 0.041 * cos(3 * a) + 0.025 * sin(7 * a + 0.5)
            x, z = 3.80 * radius * edge * cos(a), 3.72 * radius * edge * sin(a)
            y = _height(x, z)
            n = _unit(
                _point(
                    _height(x - 0.012, z) - _height(x + 0.012, z),
                    0.024,
                    _height(x, z - 0.012) - _height(x, z + 0.012),
                )
            )
            # Shader receives the moss blend weight and broad ground-contact occlusion.
            ambient = 0.86 + 0.14 * min(1.0, (x * x + z * z) / 1.48)
            top.vertices.append(
                _vertex(
                    _point(x, y, z),
                    n,
                    Color(_moss(x, z), ambient, 1),
                    x / 1.2,
                    -z / 1.2,
                )
            )
            if j:
                k = j * segments + i
                next_k = j * segments + (i + 1) % segments
                if j > 1:
                    top.indices.extend((k - segments, next_k - segments, k))
                top.indices.extend((k, next_k - segments, next_k))
            if j == rings:
                n = _unit(_point(x, 0.03, z))
                k = len(sides.vertices)
                sides.vertices.append(
                    _vertex(_point(x, y, z), n, Color(0.26, 0.215, 0.16), a * 2, 0)
                )
                sides.vertices.append(
                    _vertex(
                        _point(x * 0.986, -0.24, z * 0.986),
                        n,
                        Color(0.19, 0.15, 0.125),
                        a * 2,
                        0.27,
                    )
                )
                nxt = (k + 2) % (2 * segments)
                sides.indices.extend((k, nxt, k + 1, nxt, nxt + 1, k + 1))
    return top, sides


def _studio() -> MeshData:
    mesh = MeshData([], [])
    # A continuous matte cyclorama leaves the silhouette readable at every orbit angle.
    for j, (radius, y, col) in enumerate(
        (
            (0.01, -0.245, (0.27, 0.29, 0.28)),
            (5.0, -0.245, (0.36, 0.39, 0.37)),
            (22.0, -0.245, (0.48, 0.51, 0.49)),
            (62.0, -0.245, (0.52, 0.55, 0.55)),
            (84.0, 3.0, (0.54, 0.57, 0.57)),
            (90.0, 13.0, (0.57, 0.61, 0.62)),
            (90.0, 48.0, (0.65, 0.70, 0.72)),
            (75.0, 81.0, (0.67, 0.72, 0.74)),
            (0.01, 94.0, (0.65, 0.70, 0.73)),
        )
    ):
        for i in range(72):
            a = tau * i / 72
            mesh.vertices.append(
                _vertex(_point(radius * cos(a), y, radius * sin(a)), _UP, Color(*col))
            )
            if j:
                k = j * 72 + i
                nxt = j * 72 + (i + 1) % 72
                mesh.indices.extend((k - 72, nxt - 72, k, k, nxt - 72, nxt))
    return mesh


class Inspection:
    def __init__(self, view: str = "roots", *, clean: bool = False) -> None:
        self.clean = clean
        self.camera = Camera(
            projection=Perspective(vertical_fov_degrees=45.0, near=0.045, far=180.0)
        )
        self.controls = Controls()
        self.objects: list[SceneObject] = []
        self.casters: list[SceneObject] = []
        self.kinds: dict[int, int] = {}
        self.details: dict[int, TextureData] = {}
        self.scene = Scene()
        self.spin = False
        assets = _FOLDER / "materials"
        bark, duff, moss = (
            assets / name for name in ("fir_bark", "needle_duff", "moss_bank")
        )
        self.moss = load_png(moss / "basecolor.png")
        self.moss_detail = material_detail(moss)
        wood = load_png(bark / "basecolor.png")
        relief = material_detail(bark)
        sprays, fern = (
            load_png(_FOLDER / "textures" / filename)
            for filename in ("fir_spray.png", "sword_fern.png")
        )
        self.add(_studio(), 0, casts=False)
        floor, edge = _floor()
        self.add(floor, 3, load_png(duff / "basecolor.png"), material_detail(duff))
        self.add(edge, 1)
        parts = tree_parts(lod=0)
        for name, geometry in parts.items():
            if name == "bark":
                self.add(geometry, 1, wood, relief)
            elif name == "needles":
                self.add(geometry, 2, sprays)
            else:
                self.add(geometry, 1)
        rng = Random(4563)
        for x, z, size in (
            (-1.25, -1.05, 0.62),
            (1.61, -0.48, 0.66),
            (1.33, 1.37, 0.72),
            (-1.33, 1.53, 0.58),
            (-2.18, 0.38, 0.43),
            (0.71, -1.42, 0.32),
            (0.35, 2.12, 0.39),
        ):
            self.add(
                fern_mesh(size, seed=rng.randrange(2**31)),
                2,
                fern,
                # The final transparent rows of the frond card lie below the soil.
                position=_point(x, _height(x, z) - 0.026 * size, z),
            )
        # Select an actual near-facing branch tip from the lower living crown.
        tips = (v for v in parts["needles"].vertices if 5.6 < v.y < 12.0)
        branch = min(tips, key=lambda v: v.z + 0.12 * abs(v.y - 8.0), default=None)
        self.branch = (
            _point(branch.x, branch.y, branch.z) if branch else _point(0, 8, -2)
        )
        self.set_view(view)

    def add(
        self,
        geometry: MeshData,
        mode: int,
        texture: TextureData | None = None,
        detail: TextureData | None = None,
        *,
        position: Position = _ORIGIN,
        casts: bool = True,
    ) -> None:
        for batch in _mesh_batches(geometry):
            obj = SceneObject(
                position=position,
                mesh=batch,
                texture=texture,
                material=_LIT if mode else Material(),
            )
            self.objects.append(obj)
            self.kinds[id(obj)] = mode
            if detail is not None:
                self.details[id(obj)] = detail
            if casts:
                self.casters.append(obj)

    def set_view(self, name: str) -> None:
        presets = {
            "roots": (_point(0, 0.76, 0), 4.8, -147.0, 12.0),
            "bark": (_point(0, 1.56, 0), 1.72, -128.0, 6.0),
            "floor": (_point(1.07, 0.06, -2.12), 1.45, 175.0, 57.0),
            "bough": (self.branch, 2.4, -150.0, 14.0),
            "tree": (_point(0, HEIGHT * 0.50, 0), HEIGHT * 1.38, -149.0, 4.0),
        }
        self.target, self.distance, self.angle, self.elevation = presets[name]
        self.name = name
        self.present()
        self.labels()

    def labels(self) -> None:
        title = {
            "roots": "Root flare",
            "bark": "Bark",
            "floor": "Forest floor",
            "bough": "Living bough",
            "tree": "Whole tree",
        }[self.name]
        labels = (
            []
            if self.clean
            else [
                Text(
                    text=title,
                    anchor=Anchor.TOP_LEFT,
                    inset_x=30,
                    inset_y=26,
                    pixel_scale=3,
                ),
                Text(
                    text="TAB view  |  Arrows orbit  |  W/S zoom  |  SPACE turntable  |  C hide  |  ESC exit",
                    anchor=Anchor.BOTTOM_LEFT,
                    inset_x=30,
                    inset_y=26,
                    pixel_scale=2,
                ),
            ]
        )
        self.scene.replace([*self.objects, *labels])

    def present(self) -> None:
        a, e = radians(self.angle), radians(self.elevation)
        d = _point(cos(e) * sin(a), sin(e), cos(e) * cos(a))
        self.camera.position = self.target + d.scaled(self.distance)
        self.camera.rotation_y_degrees = degrees(atan2(-d.x, -d.z))
        self.camera.pitch_degrees = -self.elevation

    def update(self, dt: float) -> None:
        ctl = self.controls
        if ctl.pressed(Key.ESCAPE):
            engine.request_quit()
            return
        if ctl.pressed(Key.TAB):
            self.set_view(_VIEWS[(_VIEWS.index(self.name) + 1) % len(_VIEWS)])
        if ctl.pressed(Key.SPACE):
            self.spin = not self.spin
        if ctl.pressed(Key.C):
            self.clean = not self.clean
            self.labels()
        dt = min(dt, 0.1)
        self.angle += dt * (
            50 * (ctl.held(Key.RIGHT) - ctl.held(Key.LEFT)) + (12 if self.spin else 0)
        )
        self.elevation = min(
            82.0,
            max(
                2.0, self.elevation + 36 * dt * (ctl.held(Key.UP) - ctl.held(Key.DOWN))
            ),
        )
        self.distance = min(
            65.0,
            max(0.66, self.distance * exp(dt * (ctl.held(Key.S) - ctl.held(Key.W)))),
        )
        # The orbit stays above the physical set when looking downward from small radii.
        self.present()

    def run(self) -> None:
        assets, manager = AssetDirectory(_FOLDER), SceneManager(self.scene)
        renderer = partial(
            InspectorRenderer,
            camera=self.camera,
            assets=assets,
            manager=manager,
            light=DirectionalLight(direction=_point(-0.60, 0.77, -0.38), ambient=0.60),
            kinds=self.kinds,
            casters=self.casters,
            details=self.details,
            moss=self.moss,
            moss_detail=self.moss_detail,
        )
        _run_window(
            "Alderwatch | Douglas-fir study",
            renderer,
            self.controls,
            self.update,
            assets=assets,
            manager=manager,
            window_size=(1920, 1080),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=_VIEWS, default="roots")
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Open the selected camera without overlay text.",
    )
    args = parser.parse_args()
    Inspection(args.view, clean=args.clean).run()
