"""Lumenwake's full player-input walkthrough and its authored Studio scenarios."""

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

import engine
from engine.example.lumenwake.campaign import ROOT
from engine.example.lumenwake.main import Lumenwake, recorded_inputs, replay
from engine.example.lumenwake_orbital import materialize
from engine.input import GamepadButton, Key
from engine.project import project_manifest
from engine.rules import run_scenario
from engine.starters import validate_project


class GardenTests(TestCase):
    def test_air_bloom_rule_controls_launch_strength_and_uses(self) -> None:
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            root = shutil.copytree(ROOT, work / "garden", ignore=shutil.ignore_patterns(".studio", "__pycache__"))
            rule_path = root / "rules.json"
            rules = json.loads(rule_path.read_bytes())
            activation = next(rule for rule in rules["rules"] if rule["id"] == "air-bloom.activate")

            def launches(*, level: str = "arboretum", blocked: str = "") -> list[float]:
                rule_path.write_text(json.dumps(rules), encoding="utf-8")
                garden = Lumenwake(root=root, level_id=level, save_directory=work / "saves", resume=False)
                speeds: list[float] = []

                def observe(row: dict[str, Any]) -> None:
                    if row["event"] == "jump.launched" and row["data"].get("reason") == "air-bloom":
                        speeds.append(garden.game.controller.velocity.y)

                garden.rules.runtime.on_trace = observe
                buttons = {
                    8: Key.SPACE, 9: Key.X, 11: GamepadButton.EAST, 13: Key.X,
                    99: Key.X, 100: Key.SPACE, 101: Key.X,
                }

                def inputs(tick: int) -> engine.InputFrame:
                    if tick == 9 and blocked == "death":
                        body = garden.game.controller
                        body.teleport(engine.Vec2(body.position.x, garden.game.course.height + 64))
                    elif tick == 9 and blocked == "win":
                        garden.game.won = True
                    held = frozenset((buttons[tick],)) if tick in buttons else frozenset()
                    return engine.InputFrame(held=held)

                engine.run_headless(scene=garden.manager, controls=garden.controls, ticks=103, inputs=inputs)
                return speeds

            self.assertEqual(launches(level="intake"), [])
            self.assertEqual(launches(), [-310., -310.])
            self.assertEqual(launches(blocked="death"), [-310.])
            self.assertEqual(launches(blocked="win"), [])
            activation["then"][0]["data"].update(upwardSpeed=360, usesPerAirborne=2)
            self.assertEqual(launches(), [-360., -360., -360.])

            activation["if"]["right"]["value"] = False
            self.assertEqual(launches(), [])
            activation["if"]["right"]["value"] = True
            activation["enabled"] = False
            self.assertEqual(launches(), [])
            rules["rules"].remove(activation)
            self.assertEqual(launches(), [])
            rules["hooks"].clear()
            self.assertEqual(launches(), [-310., -310.])

    def test_a_single_landing_edit_drives_painted_and_vector_keepers(self) -> None:
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            painted = shutil.copytree(ROOT, work / "painted", ignore=shutil.ignore_patterns(".studio", "__pycache__"))
            vector = materialize(work / "vector")
            asset = Path("controllers/seedkeeper.json")
            self.assertEqual((painted / asset).read_bytes(), (vector / asset).read_bytes())
            edited = json.loads((painted / asset).read_bytes())
            landing = next(t for t in edited["transitions"] if t["id"] == "land-walking")
            landing["finished"] = False
            frames = recorded_inputs(ROOT / ".studio/route-replay.json")[:152]
            trajectories = []
            for root in (painted, vector):
                for early_exit in (False, True):
                    if early_exit:
                        (root / asset).write_text(json.dumps(edited), encoding="utf-8")
                    game = Lumenwake(root=root, save_directory=work / "saves", resume=False)
                    controller = game.game.player.animation_controller
                    assert controller is not None
                    transitions = []
                    controller.on_transition = transitions.append
                    path = []

                    def sample(tick: int) -> engine.InputFrame:
                        body = game.game.controller
                        path.append((body.position, body.velocity, body.grounded))
                        return frames[tick]

                    engine.run_headless(scene=game.manager, controls=game.controls, ticks=len(frames), inputs=sample)
                    trajectories.append(path)
                    enter = next(t["tick"] for t in transitions if t["id"] == "touchdown")
                    leave = next(t for t in transitions if t["id"] == "land-walking")
                    self.assertEqual(leave["finished"], not early_exit)
                    if early_exit:
                        self.assertEqual(leave["tick"], enter + 1)
                    else:
                        self.assertGreater(leave["tick"], enter + 1)
            self.assertTrue(all(path == trajectories[0] for path in trajectories))

    def test_orbital_edition_mirrors_the_keeper_visual_and_restores_its_own_save(self) -> None:
        with TemporaryDirectory() as temporary:
            work = Path(temporary)
            vector = materialize(work / "Editable Orbital Deco")
            self.assertTrue(project_manifest(vector).complete)
            self.assertEqual(validate_project(vector).art_profile, "vector")
            game = Lumenwake(root=vector, save_directory=work / "saves")
            keeper = game.game.player
            self.assertIsInstance(keeper, engine.CutoutRig)
            assert isinstance(keeper, engine.CutoutRig)
            self.assertEqual(set(keeper.clips), {"idle", "walk", "jump", "fall", "land", "air-bloom"})
            self.assertEqual(game.scene.art_profile, "vector")
            self.assertTrue(all(Path(str(p.texture)).suffix == ".svg" for p in keeper.parts.values()))
            location = game.game.controller.position
            keeper.play("walk")
            keeper.seek(.09)
            left = keeper.bones["near-boot"].world_matrix()
            keeper.flip_x = True
            right = keeper.bones["near-boot"].world_matrix()
            self.assertAlmostEqual(left[4] - location.x, location.x - right[4])
            self.assertAlmostEqual(left[5], right[5])
            self.assertEqual(location, game.game.controller.position)
            clips = set()
            deaths = []

            def observe(row: dict[str,Any]) -> None:
                if row["event"] == "clip.started":
                    clips.add((row["source"], row["data"]["clip"]))
                if row["event"] == "player.defeated":
                    deaths.append(row)

            game.rules.runtime.on_trace = observe
            replay(game, vector / ".studio/route-replay.json")
            self.assertEqual(deaths, [])
            self.assertTrue(game.game.won)
            self.assertEqual(len(game.rules.runtime.state["collected"]), 5)
            self.assertTrue({("arboretum/shutter-mechanism","open"), ("lens/crown-mechanism","open")} <= clips)
            self.assertTrue({"walk","jump","fall","land","air-bloom"} <=
                            {name for source,name in clips if source.endswith("/courier")})
            self.assertTrue(Lumenwake(root=vector,save_directory=work/"saves").game.won)
            painted = Lumenwake(root=ROOT,save_directory=work/"saves")
            self.assertFalse(painted.game.won)
            self.assertEqual(len(painted.rules.runtime.state["collected"]), 0)
            rules = json.loads((vector / "rules.json").read_bytes())
            rooms = {p.stem:json.loads(p.read_bytes()) for p in (vector / "levels").glob("*.json")}
            scenarios = json.loads((vector / ".studio/rule-tests.json").read_bytes())
            self.assertEqual(len(scenarios), 8)
            for scenario in scenarios:
                with self.subTest(scenario=scenario["name"]):
                    result = run_scenario(rules,scenario,rooms,"bellhop")
                    self.assertTrue(result["passed"], result["steps"])

    def test_complete_recorded_route_and_resume_ending(self) -> None:
        with TemporaryDirectory() as tmp:
            game=Lumenwake(save_directory=Path(tmp))
            events: set[tuple[str,str]] = set()
            visits: list[str] = ["intake"]
            deaths: list[dict[str,Any]] = []
            blooms = 0
            played: set[tuple[str,str]] = set()

            def observe(row: dict[str,Any]) -> None:
                nonlocal blooms
                events.add((row["event"], row["source"]))
                if row["event"] == "room.entered" and visits[-1] != row["room"]:
                    visits.append(row["room"])
                if row["event"] == "player.defeated":
                    deaths.append(row)
                if row["event"]=="jump.launched" and row["data"].get("reason")=="air-bloom":
                    blooms += 1
                if row["event"] == "clip.started":
                    played.add((row["source"],row["data"]["clip"]))

            game.rules.runtime.on_trace=observe
            replay(game,ROOT/".studio"/"route-replay.json")
            self.assertEqual(visits, ["intake","arboretum","intake","arboretum","lens"])
            self.assertEqual(deaths, [])
            self.assertGreaterEqual(blooms, 2)
            self.assertTrue({("arboretum/shutter-mechanism","open"),("lens/crown-mechanism","open")} <= played)
            self.assertTrue({"walk","jump","fall","land","air-bloom"} <=
                            {clip for source,clip in played if source.endswith("/courier")})
            self.assertIn(("interaction.denied","intake/service-lift"),events)
            self.assertIn(("hazard.deactivated","arboretum/pollen-curtain"),events)
            self.assertIn(("door.unlocked","intake/service-lift"),events)
            self.assertIn(("plate.pressed","lens/focus-pedal"),events)
            self.assertIn(("run.won",""),events)
            self.assertTrue(game.game.won)
            self.assertEqual(len(game.rules.runtime.state["collected"]),5)
            self.assertEqual(game.rules.runtime.state["objectives"]["wake-lens"],"complete")
            resumed=Lumenwake(save_directory=Path(tmp))
            self.assertTrue(resumed.game.won)
            self.assertEqual(resumed.rules.room,"lens")
            self.assertTrue(resumed.view.end_story.layout.visible)
            mechanism = resumed.view.mechanism
            assert mechanism is not None
            self.assertEqual(mechanism.clip_name,"open")
            self.assertEqual(mechanism.time,mechanism.clips["open"].duration)
            self.assertEqual(resumed.rules.runtime.state["variables"],game.rules.runtime.state["variables"])

    def test_catalogued_scenarios_and_narrow_viewport_hint(self) -> None:
        rules=json.loads((ROOT/"rules.json").read_bytes())
        rooms={p.stem:json.loads(p.read_bytes()) for p in (ROOT/"levels").glob("*.json")}
        for scenario in json.loads((ROOT/".studio/rule-tests.json").read_bytes()):
            with self.subTest(scenario=scenario["name"]):
                result=run_scenario(rules,scenario,rooms,"bellhop")
                self.assertTrue(result["passed"], result["steps"])
        with TemporaryDirectory() as tmp:
            game=Lumenwake(save_directory=Path(tmp))
            game.scene.viewport=engine.Viewport(window_size=(480,540))
            msg="Recover three ancient lumen seeds and carry them to the iris beyond the intake checkpoint."
            game.view.message(msg)
            game.view.refresh(0.)
            self.assertIn("\n",game.view.caption.text)
            self.assertLessEqual(game.view.strip.layout.width or 0,480/540*278-18)

    def test_painted_frames_and_logical_tile_size(self) -> None:
        with TemporaryDirectory() as tmp:
            game=Lumenwake(save_directory=Path(tmp))
            self.assertEqual(game.scene.art_profile,"hand-painted")
            level=game.manager.level
            assert level is not None
            player=game.game.player
            atlas=level.assets.texture(player.texture)
            seen=set()
            for clip in player.clips.values():
                for frame in clip.frames:
                    region=frame.region
                    pose=b"".join(atlas.rgba[(y*atlas.width+region.x)*4:(y*atlas.width+region.x+region.width)*4]
                                  for y in range(region.y,region.y+region.height))
                    self.assertTrue(any(pose[3::4]))
                    seen.add(pose)
            self.assertEqual(len(player.clips["walk"].frames),8)
            self.assertEqual(len(seen),24)
            layer=next(obj for obj in game.scene.objects if isinstance(obj,engine.TileLayer))
            self.assertEqual((layer.tileset.tile_width,layer.tileset.tile_height),(16,16))
            self.assertTrue(all(tile.region.width==64 for tile in layer.tileset.tiles))
