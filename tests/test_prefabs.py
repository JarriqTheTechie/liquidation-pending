import json
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, BoxCollider, Wall
from engine.example.level_workshop import LEVELS
from engine.geometry import Position, Transform


GATE = "gate.prefab.json"
BODY = Bounds(width=0.2, height=0.2, depth=0.2)


def empty_level() -> engine.SceneFile:
    return engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(LEVELS / "arrival"))


class PlacementTests(TestCase):
    def test_names_belong_to_handles_even_when_drawables_are_shared(self) -> None:
        scene = engine.Scene()
        model = engine.Model("block.glb")
        first = scene.add(model, name="left")
        second = scene.add(model, name="right")
        anonymous = scene.add(model)
        self.assertIsNone(anonymous.name)
        self.assertIs(scene.entity("right"), second)
        self.assertIs(scene.get(first), scene.get(second))
        for bad in ("right", "   "):
            with self.assertRaises(ValueError):
                scene.add(model, name=bad)
        self.assertEqual(scene.entities, (first, second, anonymous))
        scene.remove(model)
        with self.assertRaisesRegex(KeyError, "missing scene entity 'left'"):
            scene.entity("left")
        self.assertIs(scene.entity("right"), second)
        scene.replace([model])
        with self.assertRaises(KeyError):
            scene.get(second)
        self.assertIsNot(scene.add(model, name="right"), second)

    def test_named_model_without_a_prefab_round_trips(self) -> None:
        level = empty_level()
        model = engine.Model("block.glb")
        level.scene.add(model)
        level.scene.add(model, name="floor")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "room.json"
            engine.save_scene(path, level)
            loaded = engine.load_scene(path, required_entities=["floor"])
            self.assertEqual([entity.name for entity in loaded.scene.entities], [None, "floor"])
            self.assertIs(loaded.scene.entity("floor"), loaded.scene.entities[1])
            with self.assertRaisesRegex(KeyError, "not a prefab"):
                loaded.instance("floor")

    def test_shadow_flags_round_trip_on_models_and_referenced_prefabs(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            copytree(LEVELS / "arrival", assets)
            definition = assets / GATE
            prefab = json.loads(definition.read_text())
            prefab.update(version=3, receives_shadow=False)
            definition.write_text(json.dumps(prefab))
            level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(assets))
            level.place_prefab(GATE, name="gate")
            level.scene.add(engine.Model("block.glb", material=engine.Material(lit=True, casts_shadow=False)),
                            name="platform")
            path = root / "scene.json"
            engine.save_scene(path, level)
            doc = json.loads(path.read_text())
            self.assertEqual(doc["version"], 6)
            self.assertEqual(doc["models"][0]["prefab"], GATE)
            self.assertIs(doc["models"][1]["casts_shadow"], False)
            reload = engine.load_scene(path)
            models = [reload.scene.get(e) for e in reload.scene.entities]
            self.assertEqual([m.material for m in models if isinstance(m, engine.Model)],
                             [engine.Material(lit=prefab.get("lit", False), receives_shadow=False),
                              engine.Material(lit=True, casts_shadow=False)])
            doc["version"] = 5
            path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "shadow flags require scene format 6"):
                engine.load_scene(path)

    def test_two_gates_share_assets_move_independently_and_cross_after_reload(self) -> None:
        level = empty_level()
        first = level.place_prefab(GATE, name="checkpoint", transform=Transform(position=Position(x=1)))
        # Interleave an ordinary registration between the prefab triggers.
        solid = Wall(center=Position(z=10), bounds=BODY)
        level.collision.register(solid)
        mount = Transform(position=Position(x=5))
        local = Transform(position=Position(x=2))
        local.reparent(mount)
        second = level.place_prefab(GATE, name="exit_gate", transform=local)
        mount.position = Position(x=6)
        self.assertEqual(first.transform.position, Position(x=1))
        self.assertEqual(level.marker("exit_gate").to_world(Position()), Position(x=8))
        assert second.trigger is not None
        second.trigger.on_enter = lambda event: self.fail("runtime callback was serialized")
        level.markers["exit_alias"] = second.transform
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "room.json"
            engine.save_scene(path, level)
            doc = json.loads(path.read_text())
            self.assertEqual([m["prefab"] for m in doc["models"]], [GATE, GATE])
            self.assertEqual(doc["version"], 4)
            loaded = engine.load_scene(path, required_entities=["checkpoint", "exit_gate"], required_markers=["exit_gate"])
        a, b = loaded.instance("checkpoint"), loaded.instance("exit_gate")
        self.assertIs(loaded.scene.entity("exit_gate"), b.entity)
        self.assertIs(loaded.marker("exit_alias"), b.transform)
        self.assertIs(b.marker, b.transform)
        self.assertEqual(b.transform.to_world(Position()), Position(x=8))
        assert a.trigger is not None and b.trigger is not None and isinstance(b.trigger.collider, BoxCollider)
        self.assertIs(b.trigger.collider.transform, b.transform)
        self.assertIsNone(b.trigger.on_enter)
        self.assertEqual(loaded.collision.registrations[1].collider, solid)
        self.assertIs(loaded.collision.registrations[0], a.trigger)
        self.assertIs(loaded.collision.registrations[2], b.trigger)
        am, bm = loaded.scene.get(a.entity), loaded.scene.get(b.entity)
        assert isinstance(am, engine.Model) and isinstance(bm, engine.Model)
        ar, br = am.load(loaded.assets), bm.load(loaded.assets)
        self.assertIs(ar.mesh, br.mesh)
        self.assertIsNotNone(ar.texture)
        self.assertIs(ar.texture, br.texture)
        self.assertIs(br.transform, b.transform)
        events: list[str] = []
        a.trigger.on_enter = lambda e: events.append("first")
        b.trigger.on_enter = lambda e: events.append("second")
        player = engine.CharacterController(loaded.collision, bounds=BODY, position=Position(y=1))
        player.step(0.01, planar_velocity=Position(x=250))
        self.assertEqual(events, ["first"])
        player.step(0.01, planar_velocity=Position(x=600))
        self.assertEqual(events, ["first", "second"])

    def test_removing_instances_and_failed_placement_leave_consistent_membership(self) -> None:
        level = empty_level()
        one = level.place_prefab(GATE, name="one")
        two = level.place_prefab(GATE, name="two")
        level.scene.add(engine.Model("block.glb"), name="taken")
        before = level.collision.registrations
        with self.assertRaisesRegex(ValueError, "taken"):
            level.place_prefab(GATE, name="taken")
        self.assertEqual(level.collision.registrations, before)
        self.assertNotIn("taken", level.markers)
        level.scene.remove(one.entity)
        self.assertNotIn("one", level.markers)
        self.assertIs(level.collision.trigger("two"), two.trigger)
        with self.assertRaises(KeyError):
            level.instance("one")
        level.place_prefab(GATE, name="one")
        level.scene.replace([])
        self.assertEqual(level.markers, {})
        self.assertEqual(level.collision.registrations, ())

    def test_edited_definition_propagates_and_removed_components_stay_removed(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = copytree(LEVELS / "arrival", root / "assets" / "doors")
            level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(assets.parent))
            gate = level.place_prefab(Path("doors") / GATE, name="gate")
            level.place_prefab(Path("doors") / GATE, name="intact")
            assert gate.trigger is not None
            level.collision.remove(gate.trigger)
            del level.markers["gate"]
            path = root / "scene.json"
            engine.save_scene(path, level)
            source = assets / GATE
            definition = json.loads(source.read_text())
            definition["trigger"]["bounds"]["width"] = 0.75
            source.write_text(json.dumps(definition))
            loaded = engine.load_scene(path)
            self.assertIsNone(loaded.instance("gate").marker)
            self.assertIsNone(loaded.instance("gate").trigger)
            self.assertEqual(loaded.collision.trigger("intact").collider.bounds.width, 0.75)
            self.assertIs(loaded.marker("intact"), loaded.instance("intact").transform)


class ValidatorTests(TestCase):
    def test_cli_reports_file_placement_and_broken_dependency_without_opening_window(self) -> None:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "course.json"
            assets = copytree(LEVELS / "arrival", folder / "arrival")
            source.write_bytes((LEVELS / "arrival.json").read_bytes())
            base = [sys.executable, "-m", "engine.validate_scene", str(source)]

            def run(*extra: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run([*base, *extra], capture_output=True, text=True, check=False, timeout=15)

            good = run("--require-entity", "exit_gate", "--require-marker", "checkpoint")
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertIn("valid", good.stdout)
            self.assertNotIn("SDL GPU driver", good.stdout)
            missing = run("--require-entity", "start_gate")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("missing scene entity 'start_gate'", missing.stderr)
            doc = json.loads(source.read_text())
            doc["colliders"].append({"instance": "lost_gate"})
            source.write_text(json.dumps(doc))
            broken = run()
            self.assertNotEqual(broken.returncode, 0)
            for part in (str(source), "colliders[2]", "lost_gate"):
                self.assertIn(part, broken.stderr)
            src = assets / GATE
            prefab = json.loads(src.read_text())
            prefab["texture"] = "absent.png"
            src.write_text(json.dumps(prefab))
            broken = run(str(LEVELS / "landing.json"))
            self.assertNotEqual(broken.returncode, 0)
            self.assertIn("valid", broken.stdout)
            for part in (str(source), "models[2]", "checkpoint", GATE, "absent.png"):
                self.assertIn(part, broken.stderr)
            self.assertNotIn("Traceback", broken.stderr)
