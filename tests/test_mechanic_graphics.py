"""Exercise native room artwork overrides across construction and interaction states."""

import json
from pathlib import Path
from random import Random
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.advanced_mechanics import Feature, RoomFeatures
from engine.assets import TextureData
from engine.character2d import TopDownController2D
from engine.collision2d import Box2D
from engine.example.depot.main import Depot, ROOT
from engine.geometry import Color
from engine.input import Controls
from engine.interaction_mechanics import PushableSpec, RoomProps
from engine.mechanic_stages import Stage
from engine.object_mechanics import RoomObjectSpec, RoomObjects
from engine.project import project_manifest
from engine.scene import Scene
from engine.starters import validate_project
from engine.vector import parse_svg
from engine.world2d import Sprite, Transform2D, Vec2
from engine.world_mechanics import RoomWorld, WorldSpec, WorldState


class MechanicGraphicsTests(TestCase):
    def test_assigned_graphic_is_loaded_and_included_in_export(self) -> None:
        with TemporaryDirectory() as folder:
            root = copytree(ROOT, Path(folder) / "depot")
            artwork = root / "art" / "mechanic-graphic.svg"
            artwork.write_text('<svg width="19" height="22"><rect width="19" height="22" fill="#31a6a2"/></svg>',
                               encoding="utf-8")
            file = root / "levels" / "dispatch.json"
            level = json.loads(file.read_bytes())
            level["mechanics"] = {"props":[dict(id="custom-crate",x=70,y=125,width=19,height=22)],
                                  "graphics":{"custom-crate":"art/mechanic-graphic.svg"}}
            file.write_text(json.dumps(level), encoding="utf-8")

            validate_project(root)
            game = Depot(root, resume=False)
            assert game.rules.props is not None
            crate = game.rules.props.crates[0]
            self.assertIs(crate.art.texture, game.rules.graphics["custom-crate"])
            self.assertEqual(crate.body.shape, Box2D(19,22))
            dependency = next(item for item in project_manifest(root).files if item.path == artwork)
            self.assertTrue(dependency.size)
            self.assertIn("levels/dispatch.json -> mechanic graphic 'custom-crate'", dependency.references)

    def test_room_artwork_survives_socket_grip_and_construction_states(self) -> None:
        size = Vec2(220, 160)
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(20, 20)))
        collider = scene.add_collider(actor, Box2D(12, 12), layer=1, mask=2)
        assert scene.collision2d is not None
        body = TopDownController2D(scene.collision2d, collider)
        raster = TextureData(width=1, height=1, rgba=bytes((229, 77, 142, 255)))
        vector = parse_svg('<svg width="12" height="12"><rect width="12" height="12" fill="#31a6a2"/></svg>')
        plain = Color(1., 1., 1.)

        def row(name: str, x: int, y: int, **fields: object) -> dict[str, object]:
            return dict(id=name, x=x, y=y, width=12, height=12, **fields)

        def emit(*args: object, **data: object) -> None:
            pass

        props = RoomProps(PushableSpec.read({"props": [row("crate", 26, 14)]}, size, set()),
                          scene, body, size, 2, emit, graphics={"crate": raster})
        props.begin(True)
        body.move(Vec2(50, 0), .05)
        props.finish(.05)
        self.assertGreater(props.snapshot()["crate"][0], 32)
        self.assertIs(props.crates[0].art.texture, raster)
        self.assertEqual(props.crates[0].art.tint, plain)
        props.close()

        spec = RoomObjectSpec.read({
            "objects": [row("box", 68, 14)],
            "sockets": [row("socket", 90, 14)],
            "surfaces": [row("belt", 120, 14, kind="conveyor")],
        }, size)
        assert spec is not None
        objects = RoomObjects(spec, scene, body, size, 2, emit,
                              saved={"box": {"x": 74, "y": 20, "socket": "socket"}},
                              graphics={"box": "art/box.png", "socket": raster, "belt": vector})
        self.assertEqual(objects.sockets["socket"].occupant, "box")
        self.assertEqual(objects.sprites["box"].texture, "art/box.png")
        self.assertIs(objects.sprites["belt"].texture, vector)
        self.assertEqual(objects.sprites["belt"].opacity, 1.)
        self.assertEqual(objects.sprites["socket"].tint, plain)
        objects.set_object_enabled("socket", False)
        self.assertIs(objects.sprites["socket"].texture, raster)
        self.assertEqual(objects.sprites["socket"].tint, plain)

        features = Feature.read({"features": [row("scaffold", 18, 14, kind="build")]}, size, set())
        station = RoomFeatures(features, scene, body, "test", 2, emit=emit,
                               exchange=lambda *args: True, enabled=lambda name: True, rng=Random(5),
                               saved=["scaffold"], graphics={"scaffold": raster})
        self.assertNotIn("scaffold", station.barriers)
        body.teleport(Vec2(150, 100))
        station.step(1 / 64, Controls())
        self.assertIn("scaffold", station.barriers)
        self.assertIs(station.art["scaffold"].texture, raster)

        spec_world = WorldSpec.read(Stage.read({"stages": [
            row("shop", 30, 90, kind="shop"), row("weather", 60, 90, kind="weather-cycle"),
        ]}, size, set()))
        assert spec_world is not None
        world = RoomWorld(spec_world, scene, "test", 2, WorldState(), emit=emit,
                          enabled=lambda name: True, exchange=lambda *args: True,
                          quantity=lambda name: 0, restock=lambda name: False,
                          graphics={"shop": vector, "weather/rain": raster})
        shop = scene.get(scene.entity("shop"))
        assert isinstance(shop, Sprite)
        self.assertIs(shop.texture, vector)
        self.assertTrue(world.rain)
        self.assertTrue(all(drop.texture is raster for drop in world.rain))
