from pathlib import Path
from shutil import copytree, ignore_patterns
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase


class StandaloneEngineTests(TestCase):
    def test_project_can_use_the_engine_without_the_example_package(self) -> None:
        engine_source = Path(__file__).resolve().parents[1] / "engine"
        with TemporaryDirectory() as project:
            copytree(engine_source, Path(project) / "engine",
                     ignore=ignore_patterns("example", ".native", "__pycache__"))
            # Use a fresh interpreter so the checkout and modules imported by other
            # tests cannot supply the omitted sample code or assets.
            script = """
import sys
sys.path.insert(0, ".")
import engine
from engine.assets import TextureData
from engine.collision import Bounds, BoxCollider
from engine.geometry import MeshData, Position, Transform
from engine.scene import SceneObject

pose = Transform(position=Position(z=2))
image = TextureData(width=1, height=1, rgba=bytes([255, 255, 255, 255]))
panel = SceneObject(mesh=MeshData.panel(width=1, height=1), position=Position(),
                    transform=pose, texture=image)
collider = BoxCollider(bounds=Bounds(width=1, height=1, depth=1), transform=pose)
assert collider.distance_to(pose.position) == 0
assert panel.transform is collider.transform
assert callable(engine.run)
"""
            result = subprocess.run([sys.executable, "-I", "-c", script], cwd=project,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
