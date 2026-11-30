"""Studio's deterministic campaign playtests. Checkpoints isolate transactions and terminal conditions."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from .adventure import AdventureCampaign, AdventureGame
from .adventure_data import Row
from .adventure_playtest import CampaignPilot
from .adventure_rules import AdventureRules


def _expect(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def day_three(source: AdventureCampaign) -> str:
    # The design's illustrative transaction is a separate authored test case:
    # its $28,000 holding and Day 3 starting balance differ from the new-game campaign.
    car = next(m for m in source.tables["vehicles"].values() if not m.get("water"))
    supplies = next(i for i in source.tables["items"].values() if i.get("kind") == "food")

    def place(key: str, kind: str, x: int, **values: object) -> Row:
        return {"id": key, "name": key, "prefab": kind, "x": x, "y": 100, "overrides": values}

    people = {"id": "courier", "name": "Courier", "dialogue": "The shopping list is ready."}
    data = {
        "version": 1,
        "settings": {
            "startX": 475,
            "startY": 100,
            "startCash": 8400,
            "daySeconds": 1200,
            "escapeFare": 25000,
            "encounterInterval": 9999,
            "interactionRadius": 24,
        },
        "prefabs": [
            {"id": k, "name": k, "kind": k, "width": 8, "height": 8}
            for k in ("bank", "shop", "safehouse", "vehicle", "contact")
        ],
        "districts": [
            {"id": "centre", "name": "Financial centre", "x": 0, "y": 0, "width": 500, "height": 240},
            {"id": "port", "name": "Harbour", "x": 500, "y": 0, "width": 500, "height": 240},
        ],
        "instances": [
            place("capture", "bank", 470),
            place("corner", "shop", 467, items=[supplies["id"]]),
            place("courier", "contact", 475, contact="courier"),
            place("parked", "vehicle", 477, vehicle=car["id"]),
            place("apartment", "safehouse", 640),
        ],
        "vehicles": [car],
        "items": [{**supplies, "price": 2400}],
        "contacts": [people],
        "holdings": [
            {"id": "sample", "name": "Pending holding", "value": 28000, "seconds": 240},
            {"id": "offer", "name": "Eight-minute holding", "value": 120000, "seconds": 480},
        ],
        "missions": [
            {
                "id": "supplies",
                "name": "Collect supplies",
                "kind": "side",
                "source": "courier",
                "target": "corner",
                "reward": 0,
            }
        ],
        "encounters": [{"id": "tail", "name": "Harbour pursuit", "kind": "pursuit", "damage": 1, "duration": 15}],
    }
    with TemporaryDirectory() as tmp:
        g = AdventureGame(AdventureCampaign(data), tmp)
        g.state["clock"] = 2400.0
        g.step(1 / 30)
        _expect(g.state["day"] == 3, "Expected Day 3")
        g.act("release:sample")
        g.act("mission:supplies")
        g.act("buy:" + supplies["id"])
        g.act("complete:supplies")
        g.act("enter:parked")
        g.step(239.0)
        g.start_encounter("pursuit")
        before = g.district()
        g.step(1.5, x=1.0)
        _expect(
            before != g.district() and g.state["encounter"] and g.state["vehicle"],
            "Payout must cross district in a vehicle pursuit",
        )
        _expect(g.balances()["cash"] == 34000, "Expected $34,000 after supplies and payout")
        g.step(15)
        g.act("exit")
        CampaignPilot(g).visit("apartment")
        g.deposit(25000)
        g.act("save")
        g.step(20)
        _expect(g.load(), "Safehouse failed to reload")
        g.step(0.2)
        _expect(
            g.balances()["cash"] == 9000 and g.balances()["fund"] == 25000, "A reload changed the settled balance"
        )
        g.act("release:offer")
        _expect(g.pending_seconds() == 480, "Next holding must run for eight minutes")
    return "Day 3 · $8,400 − $2,400 + $28,000 = $34,000. Reserved $25,000, reloaded with $9,000 and released $120,000."


def _ending(c: AdventureCampaign, key: str, root: Path) -> str:
    g = AdventureGame(c, root)
    rules = AdventureRules(g, c.data)
    if not g.settings.get("saveAnywhere"):
        home = next(p for p in c.interactions if p["kind"] == "safehouse" and not p.get("price"))
        g.state.update(x=home["x"], y=home["y"])
    _expect(g.save(), "The campaign needs a valid checkpoint to test its ending and retry")
    spec = c.tables["endings"][key]
    trigger = spec.get("trigger", key)
    g.state.update(
        stage=spec.get("minStage", 1),
        cash=spec.get("minWealth", g.settings.get(key, 0)),
        settled=list(c.tables["holdings"])[: spec.get("minSettled", 0)],
    )
    if spec.get("requiresChoice"):
        g.state["choices"] = [spec["requiresChoice"]]
    if trigger == "apprehended":
        g.state.update(investigation=100.0, deadline=0.03)
        g.step(0.05)
    elif trigger == "eliminated":
        g.state["health"] = 1.0
        g.start_encounter("combat", mission=True)
        for foe in g.enemies():
            foe.update(x=g.state["x"], y=g.state["y"], phase="windup", timer=0.0, damage=3)
        g.step(0.05)
    elif trigger == "surrender":
        place = next(p for p in c.interactions if p["kind"] == "surrender")
        g.state.update(x=place["x"], y=place["y"])
        g.act("surrender")
    else:
        place = next(p for p in c.interactions if p["kind"] == "escape")
        g.state.update(
            x=place["x"],
            y=place["y"],
            fund=g.settings.get("escapeFare", 25000),
            completed=[g.settings.get("escapeMission", "")],
        )
        if key == "complete":
            g.state["settled"] = list(c.tables["holdings"])
        g.act("depart")
        marker = g.state["escapeRun"]
        CampaignPilot(g).walk((marker["x"], marker["y"]), marker["radius"] * 0.6)
    rules.advance()
    _expect(g.state["ending"] == key, f"Reached {g.state['ending']!r}, expected {key!r}")
    _expect(g.state["epilogue"], "Missing epilogue")
    g.act("retry")
    _expect(
        not g.state["ending"] and g.state["health"] == 100 and not g.state["settled"],
        "Safehouse retry changed the checkpoint",
    )
    return (
        str(c.tables["endings"].get(key, {}).get("name", key))
        + " · terminal conditions, epilogue and safehouse retry verified."
    )


def run_scenarios(campaign: AdventureCampaign) -> list[Row]:
    results: list[Row] = []

    def check(key: str, name: str, run: Callable[[], str]) -> None:
        try:
            detail = run()
            passed = True
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, IndexError, StopIteration) as error:
            detail = str(error) or "The scenario needs an authored location or resource."
            passed = False
        results.append({"id": key, "name": name, "passed": passed, "detail": detail})

    def route(early: bool, errands: bool = False) -> str:
        g = AdventureGame(campaign)
        result = CampaignPilot(g).campaign_route(early=early, include_errands=errands)
        if not early:
            _expect(result["settled"] == len(campaign.tables["holdings"]), "Portfolio was not exhausted")
        return (
            f"{result['completed']} missions, {result['settled']} "
            + ("holding" if result["settled"] == 1 else "holdings")
            + " settled, "
            f"{result['seconds'] / 60:.2f} gameplay minutes. {result['ending'].title()} · ${result['wealth']:,} retained."
        )

    def spawn() -> str:
        g = AdventureGame(campaign)
        _expect(g._can_move(*campaign.start, "land"), "Player spawn is blocked or underwater")
        g.step(1 / 60)
        _expect(g.state["tick"] == 1 and g.district(), "Simulation did not advance in a playable district")
        return "Player spawned on walkable ground and the simulation advanced."

    def checkpoint() -> str:
        with TemporaryDirectory() as tmp:
            g = AdventureGame(campaign, tmp)
            g.step(1 / 60)
            position = g.state["x"], g.state["y"]
            _expect(g.save(), "Player checkpoint was not saved")
            g.step(1 / 60, x=1.0)
            _expect(g.load() and g.state["tick"] == 1 and (g.state["x"], g.state["y"]) == position,
                    "The checkpoint did not restore player progress")
            return "A checkpoint restored the saved player position and tick."

    check("player-spawn", "Player spawn", spawn)
    if campaign.settings.get("saveAnywhere"):
        check("player-checkpoint", "Checkpoint save and load", checkpoint)
    if campaign.settings.get("saveId") == "liquidation-pending-v1":
        check("day-three", "Day 3 transaction and active pursuit", lambda: day_three(campaign))
    if campaign.tables["missions"] and campaign.tables["holdings"] and campaign.settings.get("escapeMission"):
        check("early-route", "New game to early escape", lambda: route(True))
        check("late-route", "New game to liquidation complete", lambda: route(False))
        if any(r.get("kind") == "side" for r in campaign.tables["missions"].values()):
            check("side-route", "Neighbourhood jobs, recovery and dialogue decisions", lambda: route(False, True))
    with TemporaryDirectory() as tmp:
        for index, key in enumerate(campaign.tables["endings"]):

            def verify(ending: str = key, slot: int = index) -> str:
                return _ending(campaign, ending, Path(tmp) / str(slot))

            check("ending-" + key, campaign.tables["endings"][key].get("name", key), verify)
    return results
