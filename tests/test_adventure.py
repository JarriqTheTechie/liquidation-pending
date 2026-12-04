"""Adventure transactions, physical travel, save restoration and campaign outcomes."""

from copy import deepcopy
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

from engine.adventure import AdventureCampaign, AdventureGame
from engine.adventure_rules import AdventureRules


def district_fixture() -> dict[str, Any]:
    prefabs = [
        {"id": k, "name": k, "kind": k, "width": 10, "height": 10}
        for k in ("bank", "safehouse", "shop", "contact", "vehicle", "dock", "garage", "escape", "surrender")
    ]

    def at(key: str, kind: str, x: float, y: float, **props: Any) -> dict[str, Any]:
        return {"id": key, "name": key, "prefab": kind, "x": x, "y": y, "overrides": props}

    return {
        "version": 1,
        "settings": {
            "startX": 475,
            "startY": 130,
            "startCash": 8400,
            "escapeFare": 25000,
            "comfortable": 300000,
            "millionaire": 1000000,
            "interactionRadius": 20,
            "walkSpeed": 64,
            "encounterInterval": 99999,
            "daySeconds": 1800,
            "investigationPerMinute": 0.2,
            "bountyPerMinute": 0.3,
        },
        "districts": [
            {"id": "banking", "name": "Banking", "x": 0, "y": 0, "width": 500, "height": 300},
            {"id": "harbour", "name": "Harbour", "x": 500, "y": 0, "width": 500, "height": 300},
        ],
        "prefabs": prefabs,
        "instances": [
            at("bank", "bank", 470, 128),
            at("supplies", "shop", 475, 127),
            at("compact1", "vehicle", 478, 135, vehicle="compact"),
            at("flat", "safehouse", 600, 130),
            at("harbour-office", "escape", 608, 132),
            at("inquiry", "surrender", 602, 125),
            at("rachel", "contact", 473, 126, contact="rachel"),
            at("slip", "dock", 720, 160),
            at("garage", "garage", 600, 125),
        ],
        "holdings": [
            {"id": "test-holding", "name": "Pending holding", "value": 28000, "seconds": 240, "stage": 1},
            {"id": "reserve", "name": "Second holding", "value": 2000000, "seconds": 2, "stage": 1},
        ],
        "vehicles": [
            {
                "id": "compact",
                "name": "Compact",
                "speed": 120,
                "acceleration": 250,
                "handling": 300,
                "durability": 75,
                "capacity": 3,
                "price": 8000,
            },
            {
                "id": "boat",
                "name": "Boat",
                "speed": 105,
                "acceleration": 175,
                "handling": 170,
                "durability": 90,
                "capacity": 7,
                "price": 1800,
                "water": True,
            },
        ],
        "items": [{"id": "supplies", "name": "Supplies", "kind": "food", "price": 2400, "power": 30}],
        "routes": [
            {
                "id": "ferry",
                "name": "Ferry",
                "kind": "water",
                "points": [[710, 190], [950, 190]],
                "vehicle": "boat",
                "width": 45,
                "loop": False,
            }
        ],
        "contacts": [
            {
                "id": "rachel",
                "name": "Rachel",
                "dialogue": "Welcome back.",
                "choices": [
                    {
                        "id": "promise",
                        "label": "Promise to return",
                        "text": "Rachel remembers.",
                        "relationship": 1,
                        "flag": "promise",
                    }
                ],
            }
        ],
        "missions": [
            {
                "id": "delivery",
                "name": "A new day",
                "kind": "story",
                "stage": 1,
                "source": "rachel",
                "target": "flat",
                "reward": 0,
                "relationship": "rachel",
                "minRelationship": 1,
                "requiresChoice": "promise",
                "objective": "drive",
                "advanceStage": True,
            }
        ],
        "encounters": [{"id": "followed", "name": "Followed", "kind": "pursuit", "duration": 12, "damage": 1}],
        "endings": [
            {"id": i, "name": i, "text": i}
            for i in (
                "desperate",
                "comfortable",
                "millionaire",
                "complete",
                "apprehended",
                "eliminated",
                "surrender",
            )
        ],
    }


class TestAdventureCampaign(TestCase):
    def test_campaign_actors_use_room_controllers_and_save_live_positions(self) -> None:
        data=district_fixture()
        data["settings"].update(startX=160,startY=70,saveAnywhere=True)
        data["presentation"]={"motion":{"mode":"top-down","speed":80},
                              "physics":{"shape":{"kind":"circle","radius":4},"layer":1,"mask":2}}
        data["instances"][:0]=[
            {"id":"wall","prefab":"bank","x":192,"y":70,"overrides":{"physics":{"shape":{"kind":"box","width":8,"height":64},"layer":2,"mask":1}}},
            {"id":"scout","prefab":"bank","x":30,"y":70,"overrides":{"motion":{"mode":"top-down","input":"follow","target":"player","speed":60},
                "physics":{"shape":{"kind":"circle","radius":3},"layer":1,"mask":2}}},
        ]
        with TemporaryDirectory() as folder:
            game=AdventureGame(AdventureCampaign(data),folder)
            for _ in range(120):game.step(1/60,1)
            self.assertAlmostEqual(game.state["x"],184,delta=1)
            pos=game.state["actorPositions"]["scout"]
            self.assertGreater(pos["x"],140)
            self.assertEqual(next(r for r in game.world_instances() if r["id"]=="scout")["x"],pos["x"])
            self.assertTrue(game.save())
            restored=AdventureGame(game.campaign,folder)
            self.assertTrue(restored.load())
            self.assertEqual(restored.spatial.poses["scout"].position.x,pos["x"])
    def test_day_three_crossing_payout_during_pursuit_and_restore_once(self) -> None:
        with TemporaryDirectory() as tmp:
            game = AdventureGame(AdventureCampaign(district_fixture()), tmp)
            game.state["clock"] = 2 * 1800.0
            game.step(1 / 60)
            self.assertEqual(game.state["day"], 3)
            game.act("release:test-holding")
            game.act("buy:supplies")
            self.assertEqual(game.balances(), {"portfolio": 2000000, "pending": 28000, "cash": 6000, "fund": 0})
            game.paused = True
            game.step(900)
            game.paused = False
            self.assertAlmostEqual(game.pending_seconds(), 240)
            game.act("enter:compact1")
            game.step(239.25)
            game.start_encounter("pursuit")
            self.assertEqual(game.district(), "banking")
            game.step(1.2, x=1)
            self.assertEqual(game.district(), "harbour")
            self.assertEqual(game.state["vehicle"], "compact1")
            self.assertIsNotNone(game.state["encounter"])
            self.assertEqual(game.balances()["cash"], 34000)
            self.assertEqual(sum(e["id"] == "holding.settled" for e in game.events), 1)
            game.step(0.1, x=1)
            game.step(15)
            while game.state["x"] < 580:
                game.step(0.05, x=1)
            game.deposit(25000)
            self.assertEqual(game.balances()["cash"], 9000)
            game.act("save")
            restored = AdventureGame(game.campaign, tmp)
            self.assertTrue(restored.load())
            self.assertEqual(restored.balances(), game.balances())
            restored.step(3)
            self.assertEqual(restored.balances()["cash"], 9000)
            self.assertFalse(any(e["id"] == "holding.settled" for e in restored.events))

    def test_safehouse_rest_settles_and_active_save_resumes_pending(self) -> None:
        with TemporaryDirectory() as tmp:
            data = district_fixture()
            data["instances"][3].update(x=475, y=130)
            data["instances"][3]["overrides"]["restSeconds"] = 300
            g = AdventureGame(AdventureCampaign(data), tmp)
            g.act("release:test-holding")
            g.act("save")
            g.act("rest:flat")
            self.assertEqual(g.state["settled"], ["test-holding"])
            self.assertGreater(g.state["investigation"], 0)
            self.assertTrue(g.load())
            self.assertFalse(g.state["settled"])
            self.assertEqual(g.pending_seconds(), 240)
            g.act("rest:flat")
            self.assertEqual(g.balances()["cash"], 36400)

    def test_safehouse_round_trip_preserves_rule_notice_pending_timer_and_cash(self) -> None:
        with TemporaryDirectory() as tmp:
            data = district_fixture()
            data["instances"][3].update(x=475, y=130)
            data["rules"] = [
                {
                    "id": "deposit-alert",
                    "name": "Reserve receipt",
                    "event": "fund.deposited",
                    "once": True,
                    "message": "The reserve receipt is ready.",
                }
            ]
            c = AdventureCampaign(data)
            game = AdventureGame(c, tmp)
            rules = AdventureRules(game, data)
            game.act("release:test-holding")
            game.deposit(1900)
            rules.advance()
            self.assertEqual(game.state["ruleNotice"], "The reserve receipt is ready.")
            game.step(12.75)
            game.act("save")
            expected = deepcopy(game.state)
            restored = AdventureGame(c, tmp)
            bridge = AdventureRules(restored, data)
            self.assertTrue(restored.load())
            self.assertEqual(restored.state["ruleNotice"], expected["ruleNotice"])
            self.assertEqual(restored.state["ruleNoticeUntil"], expected["ruleNoticeUntil"])
            self.assertEqual(restored.state["ruleState"], expected["ruleState"])
            self.assertEqual(restored.balances(), game.balances())
            self.assertEqual(restored.pending_seconds(), game.pending_seconds())
            original = restored.state["ruleNoticeUntil"]
            restored.deposit(1)
            bridge.advance()
            self.assertEqual(restored.state["ruleNoticeUntil"], original)
            restored.step(restored.pending_seconds() + 0.1)
            self.assertEqual(restored.state["cash"], 8400 - 1901 + 28000)

    def test_live_bindings_ownership_route_and_relationship_gates(self) -> None:
        data = district_fixture()
        game = AdventureGame(AdventureCampaign(data))
        with self.assertRaises(ValueError):
            game.act("mission:delivery")
        game.act("choice:rachel:promise")
        game.act("mission:delivery")
        game.act("enter:compact1")
        for _ in range(23):
            game.step(0.05, x=1)
        game.act("complete:delivery")
        self.assertEqual((game.state["stage"], game.relationship("rachel")), (2, 2))
        game.act("store")
        game.act("retrieve:compact1")
        game.act("enter:compact1")
        game.state["vehicles"]["compact1"]["durability"] -= 12
        cash = game.state["cash"]
        game.act("repair")
        self.assertLess(game.state["cash"], cash)
        self.assertEqual(game.state["vehicles"]["compact1"]["durability"], 75)
        game.act("exit")
        game.state.update(x=720, y=160)
        game.act("purchase:boat")
        game.act("enter:@owned-boat")
        game.step(0.4, x=1)
        self.assertTrue(game.campaign.water_at(game.state["x"], game.state["y"]))
        game.act("exit")
        self.assertFalse(game.campaign.water_at(game.state["x"], game.state["y"]))
        first = game.traffic()[0]
        game.step(1)
        self.assertNotEqual(first["x"], game.traffic()[0]["x"])

    def test_all_endings_and_failure_leaves_last_save_intact(self) -> None:
        for wealth, settled, expected in (
            (25000, [], "desperate"),
            (350000, [], "comfortable"),
            (1025000, [], "millionaire"),
            (1025000, ["test-holding", "reserve"], "complete"),
        ):
            with self.subTest(expected=expected):
                g = AdventureGame(AdventureCampaign(district_fixture()))
                g.state.update(x=601, y=130, cash=wealth - 25000, fund=25000, settled=settled)
                g.act("depart")
                self.assertIsNone(g.state["ending"] or None)
                marker = g.state["escapeRun"]
                g.state.update(x=marker["x"], y=marker["y"])
                g.step(1 / 60)
                self.assertEqual(g.state["ending"], expected)
                self.assertEqual(g.state["endingWealth"], wealth - 25000)
        with TemporaryDirectory() as tmp:
            g = AdventureGame(AdventureCampaign(district_fixture()), tmp)
            g.state.update(x=601, y=130)
            g.act("save")
            g.act("surrender")
            self.assertEqual(g.state["ending"], "surrender")
            g.act("retry")
            g.state.update(investigation=100, deadline=g.state["clock"])
            g.step(1)
            self.assertEqual(g.state["ending"], "apprehended")
            g.act("retry")
            g.start_encounter("pursuit")
            g.state["health"] = 1
            for f in g.enemies():
                f.update(x=g.state["x"], y=g.state["y"], phase="windup", timer=0, damage=2)
            g.step(0.01)
            self.assertEqual(g.state["ending"], "eliminated")
            g.act("retry")
            self.assertEqual(g.state["health"], 100)
            self.assertEqual(len(g.slots.load("endings")), 3)  # type: ignore[union-attr,arg-type]

    def test_dangling_references_and_identity_overrides(self) -> None:
        base = district_fixture()
        for table, delta in (
            ("missions", {"target": "absent"}),
            ("instances", {"overrides": {"id": "replacement"}}),
            ("vehicles", {"price": -1}),
            ("missions", {"requires": ["delivery"]}),
        ):
            doc = deepcopy(base)
            doc[table][0].update(delta)
            with self.subTest(table=table, delta=delta), self.assertRaises(ValueError):
                AdventureCampaign(doc)
