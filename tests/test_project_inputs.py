import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from engine.adventure_assets import inspect_adventure
from engine.adventure_data import AdventureCampaign
from engine.adventure_view import AdventureView
from engine.assets import AssetDirectory
from engine.example.depot.main import Depot
from engine.input import Controls, GamepadButton, InputFrame, Key, MouseButton, Stick
from engine.mechanic_bindings import MechanicBindings
from engine.platformfighter_game import FighterGame
from engine.rules import empty_rules


class ProjectInputs(unittest.TestCase):
    def test_project_action_runs_a_rule_in_each_runtime(self):
        templates = Path(__file__).resolve().parents[1] / "engine/example"
        bindings = {"project.parry": {"keys": ["C"], "mouse": ["RIGHT"], "gamepad": ["WEST"]}}
        with TemporaryDirectory() as folder:
            for starter in ("depot", "adventure", "platformfighter"):
                with self.subTest(starter=starter):
                    root = Path(folder) / starter
                    shutil.copytree(templates / starter, root)
                    path = root / "game.json"
                    config = json.loads(path.read_bytes())
                    config["mechanicBindings"] = bindings
                    if starter == "adventure":
                        path.write_text(json.dumps(config), encoding="utf-8")
                        campaign = json.loads((root / "campaign.json").read_bytes())
                        campaign["rules"] = [
                            {
                                "id": "parry",
                                "event": "input.pressed",
                                "source": "project.parry",
                                "message": "Parried",
                            }
                        ]
                        (root / "campaign.json").write_text(json.dumps(campaign), encoding="utf-8")
                        inspect_adventure(root, config)
                        game = AdventureView(
                            AdventureCampaign.load(root),
                            AssetDirectory(root),
                            config,
                            root / "saves",
                            resume=False,
                        )
                        update = game.tick
                    else:
                        config.update(rulesAdapter=1, rules="rules.json")
                        path.write_text(json.dumps(config), encoding="utf-8")
                        sheet = empty_rules()
                        sheet["rules"] = [
                            {
                                "id": "parry",
                                "name": "Parry",
                                "policy": "every",
                                "enabled": True,
                                "when": {"event": "input.pressed", "filters": {"action": "project.parry"}},
                                "then": [{"type": "message.show", "value": "Parried"}],
                            }
                        ]
                        (root / "rules.json").write_text(json.dumps(sheet), encoding="utf-8")
                        if starter == "depot":
                            game = Depot(root, save_directory=root / "saves", resume=False)
                            update = game.update
                        else:
                            game = FighterGame(root, mode="training")
                            game._play(game.stage)
                            update = game.update
                    self.assertEqual(
                        game.controls.action_buttons("project.parry"),
                        (Key.C, GamepadButton.WEST, MouseButton.RIGHT),
                    )
                    InputFrame().apply(game.controls)
                    update(1 / 60)
                    InputFrame(held=frozenset({MouseButton.RIGHT})).apply(game.controls)
                    update(1 / 60)
                    if starter == "adventure":
                        self.assertEqual(game.game.state["ruleNotice"], "Parried")
                    elif starter == "platformfighter":
                        self.assertEqual(game.rule_message.text, "Parried")
                    else:
                        self.assertEqual(game.rules.notice, "Parried")

    def test_invalid_project_action_and_mouse_button(self):
        for data in ({"project.bad-name!": {}}, {"project.good": {"mouse": ["MISSING"]}}):
            with self.assertRaises(ValueError):
                MechanicBindings.read(data)

    def test_action_axis_direction_deadzone_and_digital_hold(self):
        controls = Controls()
        action = "project.pan"
        controls.mechanic_bindings = MechanicBindings.read(
            {action: {"keys": ["C"], "axis": {"source": "rightX", "direction": -1, "deadzone": 0.4}}}
        )
        InputFrame(right_stick=Stick(-0.2, 0)).apply(controls)
        self.assertEqual(controls.action_strength(action), 0)
        controls._finish_frame()
        InputFrame(right_stick=Stick(-0.7, 0)).apply(controls)
        self.assertTrue(controls.action_pressed(action))
        self.assertAlmostEqual(controls.action_strength(action), 0.5)
        controls._finish_frame()
        InputFrame(held=frozenset({Key.C})).apply(controls)
        self.assertFalse(controls.action_released(action))
        self.assertFalse(controls.action_pressed(action))
        self.assertEqual(controls.action_strength(action), 1)
        controls._finish_frame()
        InputFrame().apply(controls)
        self.assertTrue(controls.action_released(action))
