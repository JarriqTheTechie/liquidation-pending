"""Interactions between physics, baked navigation, scene files and project export."""

from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import Position
from engine.project import discover


BLOCK = Path(__file__).resolve().parents[1] / "engine/example/levels/landing/block.glb"


class IntegratedSceneTests(TestCase):
    def test_moving_body_does_not_leave_a_permanent_navigation_barrier(self) -> None:
        bridge = Wall(center=Position(y=-0.25), bounds=Bounds(width=6, height=0.5, depth=1))
        world = CollisionWorld([bridge])
        physics = engine.PhysicsWorld(world)
        crate = physics.add_box(Bounds(width=1, height=2, depth=2), position=Position(y=1))
        walker = engine.NavigationProfile(name="walker", bounds=Bounds(width=0.4, height=1, depth=0.4))
        mesh = engine.NavigationMesh(world, walker)
        start, end = Position(x=-2), Position(x=2)
        self.assertIsNotNone(mesh.find_path(start, end))
        self.assertIsNone(mesh.find_path(Position(y=2), end))
        physics.remove(crate)
        body = engine.CharacterController(world, position=start + Position(y=0.5), bounds=walker.bounds)
        agent = engine.NavigationAgent(body, mesh)
        agent.move_to(end)
        for _ in range(180):
            agent.step(1 / 60)
        self.assertEqual(agent.status, engine.NavigationStatus.ARRIVED)

    def test_model_lods_and_collision_surfaces_round_trip_into_export_manifest(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("near.glb", "far.glb"):
                copyfile(BLOCK, root / name)
            level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(root))
            level.scene.add(engine.Model("near.glb", lods=(engine.ModelLOD(0.1, "far.glb"),)), name="crate")
            level.collision.register(Wall(center=Position(), bounds=Bounds(width=1, height=1, depth=1),
                                          surface="wood"))
            scene_path = root / "level.json"
            engine.save_scene(scene_path, level)
            loaded = engine.load_scene(scene_path)
            self.assertEqual(loaded.collision.registrations[0].collider.surface, "wood")
            manifest = discover([scene_path], project=root)
            self.assertTrue(manifest.complete)
            self.assertEqual({entry.path.name for entry in manifest.files}, {"level.json", "near.glb", "far.glb"})
