"""Verify the Adventure starter variants through the native game's input path."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.adventure import AdventureCampaign
from engine.adventure_playtest import CampaignPilot
from engine.adventure_scenarios import run_scenarios
from engine.adventure_view import AdventureView
from engine.input import InputFrame, Key


SOURCE = Path(__file__).resolve().parents[1] / "engine" / "example" / "adventure"


def press(view: AdventureView, *keys: Key) -> None:
    frames = [InputFrame(held=frozenset({key})) if key else InputFrame()
              for pressed in keys for key in (pressed, None)]
    engine.run_headless(scene=view.scene, controls=view.controls, ticks=len(frames), inputs=frames.__getitem__)


class TestAdventureStarter(TestCase):
    def test_original_campaign_dialogue_mission_and_checkpoint(self) -> None:
        campaign = AdventureCampaign.load(SOURCE)
        config = json.loads((SOURCE / "game.json").read_bytes())
        with TemporaryDirectory() as tmp:
            app = AdventureView(campaign, engine.AssetDirectory(SOURCE), config, Path(tmp))
            game = app.game
            pilot = CampaignPilot(game)
            pilot.visit("rowan-at-dispatch")
            press(app, Key.E, Key.DOWN, Key.E)
            self.assertIn("evening boats", game.state["message"])
            press(app, Key.E, Key.E)
            self.assertEqual(game.state["activeMission"], "check-signal")
            pilot.visit("signal-beacon")
            self.assertEqual(game.district(), "beacon-head")
            press(app, Key.E, Key.E)
            self.assertEqual(game.state["completed"], ["check-signal"])
            pilot.visit("rowan-at-dispatch")
            self.assertEqual(game.district(), "dispatch-yard")
            press(app, Key.E, Key.E, Key.E, Key.E)
            self.assertEqual(game.state["completed"], ["check-signal", "report-signal"])

            press(app, Key.G)
            position = game.state["x"], game.state["y"]
            press(app, Key.LEFT)
            self.assertNotEqual((game.state["x"], game.state["y"]), position)
            press(app, Key.L)
            self.assertEqual((game.state["x"], game.state["y"]), position)
            self.assertEqual(game.state["completed"], ["check-signal", "report-signal"])

    def test_blank_district_starts_walks_and_saves_without_authored_gameplay(self) -> None:
        campaign = AdventureCampaign(json.loads((SOURCE / ".blank" / "campaign.json").read_bytes()), SOURCE)
        self.assertEqual(len(campaign.districts), 1)
        self.assertFalse(campaign.instances)
        self.assertFalse(campaign.tables["missions"])
        results = run_scenarios(campaign)
        self.assertEqual([row["id"] for row in results], ["player-spawn", "player-checkpoint"])
        self.assertTrue(all(row["passed"] for row in results), results)
        with TemporaryDirectory() as tmp:
            app = AdventureView(campaign, engine.AssetDirectory(SOURCE), {}, Path(tmp))
            press(app, Key.RIGHT, Key.G, Key.RIGHT, Key.L)
            self.assertGreater(app.game.state["x"], campaign.start[0])
            self.assertEqual(app.game.state["message"], "Checkpoint loaded.")
