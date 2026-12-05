"""Play both Hollowmere Ledger routes through the ordinary campaign actions."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine import AssetDirectory, Sprite
from engine.adventure import AdventureGame
from engine.adventure_assets import inspect_adventure
from engine.adventure_playtest import CampaignPilot
from engine.example.hollowmere_ledger.main import LedgerView


ROOT = Path(__file__).parents[1] / "engine/example/hollowmere_ledger"
CONFIG = json.loads((ROOT / "game.json").read_bytes())


class HollowmereLedgerTest(TestCase):
    def test_choices_and_checkpoint_survive_an_investigation(self):
        for choice, ending in (("speak", "spoken"), ("seal", "sealed")):
            with self.subTest(choice=choice), TemporaryDirectory() as storage:
                campaign, _ = inspect_adventure(ROOT, CONFIG)
                game = AdventureGame(campaign, storage)
                pilot = CampaignPilot(game)
                pilot.visit("mora")
                game.act("talk:mora")
                game.act(f"choice:mora:{choice}")
                game.act("mission:find-ledger")
                pilot.visit("ledger")
                self.assertEqual(game.district(), "drowned-bank")
                game.act("buy:rubbing")
                game.act("complete:find-ledger")
                game.act("mission:report-ledger")
                self.assertTrue(game.save())
                game = AdventureGame(campaign, storage)
                self.assertTrue(game.load())
                self.assertEqual(game.state["inventory"].get("rubbing"), 1)
                pilot = CampaignPilot(game)
                pilot.visit("mora")
                game.act("complete:report-ledger")
                pilot.visit("departure")
                game.act("depart")
                pilot.walk((1100, 154), radius=10)
                self.assertEqual(game.state["ending"], ending)

    def test_walk_clip_advances_through_the_painted_frames(self):
        campaign, _ = inspect_adventure(ROOT, CONFIG)
        view = LedgerView(campaign, AssetDirectory(ROOT), CONFIG, None, resume=False)
        keeper = view.scene.get(view.scene.entity("player"))
        self.assertIsInstance(keeper, Sprite)
        self.assertEqual(keeper.clip_name, "idle")
        view.game.step(.1, x=1.)
        view.update_view()
        self.assertEqual(keeper.clip_name, "walk")
        self.assertEqual(len({frame.region for frame in keeper.clips["walk"].frames}), 3)
