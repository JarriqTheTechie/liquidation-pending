"""Read back diagonal coverage and the unaffected HUD on both Windows renderers."""

from pathlib import Path
from tempfile import TemporaryDirectory

import engine
from engine.geometry import Color
from engine.rendering2d import Rendering2D, WHITE_PIXEL
from tests.verify_render_environment import samples


def verify():
    scene = engine.Scene()
    scene.add(engine.Sprite(WHITE_PIXEL, size=engine.Vec2(42, 18),
        transform=engine.Transform2D(position=engine.Vec2(60, 44), rotation_degrees=35)))
    scene.add(engine.FilledRect(layout=engine.ScreenLayout(width=11, height=11, tint=Color(1, 0, 0))))
    coords = [(x,y) for y in range(16,73) for x in range(25,96)] + [(3,3)]
    with TemporaryDirectory() as directory:
        for driver in ("direct3d12", "vulkan"):
            scene.rendering2d = Rendering2D({})
            original = samples(Path(directory), scene, driver, coords)
            scene.rendering2d = Rendering2D({"antialiasing":"spatial"})
            filtered = samples(Path(directory), scene, driver, coords)
            assert original[-1] == filtered[-1] == (255,0,0), (driver, "HUD color")
            edge = [(a,b) for a,b in zip(original, filtered) if abs(a[0]-b[0]) > 8]
            assert len(edge) >= 20 and all(0 < b[0] < 255 for _,b in edge), (driver, edge[:10])
            assert original[coords.index((60,44))] == filtered[coords.index((60,44))] == (255,255,255)
    print("Spatial antialiasing softened diagonal edges and preserved flat artwork and HUD on D3D12 and Vulkan.")


if __name__ == "__main__":
    verify()
