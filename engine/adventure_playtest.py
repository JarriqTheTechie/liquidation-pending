"""Repeatable playthroughs driven by ordinary movement and location-bound player actions."""

from __future__ import annotations

import math
import time
from functools import lru_cache
from heapq import heappop, heappush
from typing import Any

from .adventure import AdventureGame


class CampaignPilot:
    def __init__(self, game: AdventureGame, *, realtime: bool = False) -> None:
        self.game = game
        self.realtime = realtime
        self.start = time.monotonic() - game.state["clock"]
        self.distance = 0.0
        self._passable = lru_cache(maxsize=100000)(game._can_move)

    def step(self, dt: float, x: float = 0.0, y: float = 0.0, *, attack: bool = False) -> None:
        g = self.game
        previous = g.state["x"], g.state["y"]
        g.step(dt, x, y, attack=attack)
        self.distance += math.dist(previous, (g.state["x"], g.state["y"]))
        if g.state["health"] < 70 and not g.state["ending"]:
            self.recover()
        if g.state["ending"] in ("apprehended", "eliminated"):
            raise ValueError(f"{g.state['ending']} at {g.state['clock']:.1f}s")
        if self.realtime:
            wait = self.start + g.state["clock"] - time.monotonic()
            if wait > 0:
                time.sleep(wait)

    def point_for(self, key: str) -> tuple[float, float]:
        for place in self.game.world_instances():
            if place["id"] == key:
                return place["x"], place["y"]
        raise ValueError(f"Cannot find {key} at this time")

    def _path(self, target: tuple[float, float], radius: float) -> list[tuple[float, float]]:
        g = self.game
        start = g.state["x"], g.state["y"]
        if math.dist(start, target) <= radius:
            return []
        size = 12
        origin = round(start[0] / size), round(start[1] / size)
        frontier: list[tuple[float, float, tuple[int, int]]] = [(0.0, 0.0, origin)]
        costs = {origin: 0.0}
        parents: dict[tuple[int, int], tuple[int, int]] = {}
        while frontier:
            _, cost, node = heappop(frontier)
            if cost != costs[node]:
                continue
            x, y = node[0] * size, node[1] * size
            if math.dist((x, y), target) <= radius and self._passable(x, y, "land"):
                points: list[tuple[float, float]] = [(x, y)]
                while node in parents:
                    node = parents[node]
                    if node != origin:
                        points.append((node[0] * size, node[1] * size))
                return list(reversed(points))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = node[0] + dx, node[1] + dy
                nx, ny = n[0] * size, n[1] * size
                if not self._passable(nx, ny, "land") or not self._passable((x + nx) / 2, (y + ny) / 2, "land"):
                    continue
                if dx and dy and (not self._passable(nx, y, "land") or not self._passable(x, ny, "land")):
                    continue
                next_cost = cost + math.hypot(dx, dy) * size
                if next_cost >= costs.get(n, math.inf):
                    continue
                parents[n] = node
                costs[n] = next_cost
                heappush(frontier, (next_cost + math.dist((nx, ny), target), next_cost, n))
        raise ValueError(f"No street path from {start} to {target} within {radius}px")

    def walk(self, target: tuple[float, float], radius: float = 25.0) -> None:
        g = self.game
        if g.state["interior"]:
            g.act("outside")
        if g.current_vehicle():
            g.act("exit")
        speed = g.settings.get("walkSpeed", 77)
        for x, y in self._path(target, radius):
            for _ in range(12):
                if g.state["ending"]:
                    return
                dx, dy = x - g.state["x"], y - g.state["y"]
                d = math.hypot(dx, dy)
                if d < 0.5:
                    break
                self.step(min(0.15, d / speed), dx / d, dy / d, attack=True)
            else:
                raise ValueError(f"Movement obstructed toward {(x, y)} at {(g.state['x'], g.state['y'])}")

    def visit(self, key: str) -> None:
        g = self.game
        for _ in range(3):
            if key in {p["id"] for p in g.nearby()}:
                return
            self.walk(self.point_for(key), min(32, g.settings.get("interactionRadius", 44)))
        if key not in {p["id"] for p in g.nearby()}:
            raise ValueError(f"Interaction out of reach: {key}")

    def release_available(self) -> None:
        g = self.game
        for option in g.options():
            if option["id"].startswith("release:"):
                g.act(option["id"])
                return

    def recover(self) -> None:
        g = self.game
        if g.state["health"] < 75:
            for item in g.tables["items"].values():
                if item.get("kind") in ("medical", "food", "recovery") and g.state["inventory"].get(item["id"], 0):
                    g.act("use:" + item["id"])
                    break

    def buy_supplies(self) -> None:
        g = self.game
        stock = g.state["inventory"]
        meds = [m for m in g.tables["items"].values() if m.get("kind") == "medical"]
        if sum(stock.get(m["id"], 0) for m in meds) >= 3 or g.state["cash"] < 4000:
            return
        shops = [
            p
            for p in g.campaign.interactions
            if p["kind"] == "shop"
            and g.open_at(p)
            and g.state["investigation"] < p.get("closeAtInvestigation", 101)
            and any(m["id"] in p.get("items", g.tables["items"]) for m in meds)
        ]
        if not shops:
            return
        place = min(shops, key=lambda p: math.dist((p["x"], p["y"]), (g.state["x"], g.state["y"])))
        self.visit(place["id"])
        for m in sorted(meds, key=lambda item: item["power"], reverse=True):
            buy = "buy:" + m["id"]
            for _ in range(3):
                if buy not in {r["id"] for r in g.options(place["id"])}:
                    break
                g.act(buy, place["id"])
                self.recover()
            if stock.get(m["id"], 0) > 0:
                return

    def finish_fight(self) -> None:
        g = self.game
        for _ in range(1000):
            if not g.enemies():
                return
            # Move into reach when an opponent spawns across a courtyard.
            f = min(g.enemies(), key=lambda foe: math.hypot(foe["x"] - g.state["x"], foe["y"] - g.state["y"]))
            dx, dy = f["x"] - g.state["x"], f["y"] - g.state["y"]
            d = math.hypot(dx, dy)
            self.step(0.12, dx / d if d > 30 else 0.0, dy / d if d > 30 else 0.0, attack=d <= 39)
            self.recover()
        raise ValueError(f"Encounter could not resolve: {g.state['encounter']['name']}")

    def drive(self, water: bool) -> None:
        g = self.game
        vehicles = [
            (k, v)
            for k, v in g.state["vehicles"].items()
            if k in g.state["ownedVehicles"]
            and not v["stored"]
            and bool(g.tables["vehicles"][v["type"]].get("water")) == water
        ]
        key, _ = min(
            vehicles, key=lambda pair: math.hypot(pair[1]["x"] - g.state["x"], pair[1]["y"] - g.state["y"])
        )
        self.visit(key)
        g.act("enter:" + key)
        distance = g.tables["missions"][g.state["activeMission"]].get("distance", 35)
        for direction in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            for _ in range(30):
                self.step(0.1, *direction)
                if g.state["missionTravel"] >= distance:
                    g.act("exit")
                    return
        raise ValueError(f"{key} could not navigate away from its parking place")

    def mission(self, key: str) -> None:
        g = self.game
        m = g.tables["missions"][key]
        self.visit(m["source"])
        g.act("mission:" + key)
        if m.get("objective") in ("drive", "boat"):
            self.drive(m["objective"] == "boat")
        self.visit(m["target"])
        if m.get("objective") == "fight":
            self.step(0.05)
            self.finish_fight()
            self.visit(m["target"])
        g.act("complete:" + key)
        self.release_available()

    def errands(self) -> None:
        """Complete the available neighbourhood jobs and the associated dialogue choices."""
        g = self.game
        for m in g.tables["missions"].values():
            if m.get("kind") == "story" or m["id"] in g.state["completed"] or m.get("stage", 1) > g.state["stage"]:
                continue
            for person in g.tables["contacts"].values():
                choices = person.get("choices", [])
                needed = next(
                    (r for r in choices if r.get("flag") and r.get("flag") == m.get("requiresChoice")), None
                )
                if needed or (
                    m.get("relationship") == person["id"]
                    and g.relationship(person["id"]) < m.get("minRelationship", -2)
                ):
                    selected: dict[str, Any] = needed or max(
                        choices, key=lambda r: r.get("relationship", 0), default={}
                    )
                    if selected and person["id"] + "/" + selected["id"] not in g.state["choices"]:
                        self.visit(person["instance"])
                        g.act(f"choice:{person['id']}:{selected['id']}")
            if g.mission_available(m):
                self.mission(m["id"])

    def wait_for_holding(self, key: str) -> None:
        g = self.game
        # The clock runs at gameplay speed, with no rests or time skips.
        bank = next(p for p in g.campaign.interactions if p["kind"] == "bank" and p.get("interior"))
        self.visit(bank["id"])
        if g.enemies():
            self.finish_fight()
            self.visit(bank["id"])
        if not g.state["interior"]:
            g.act("inside:" + bank["id"])
        for _ in range(len(g.tables["holdings"]) + 1):
            if key in g.state["settled"]:
                return
            self.release_available()
            if not g.state["pending"]:
                raise ValueError(f"{key} cannot be released at stage {g.state['stage']}")
            while g.state["pending"]:
                self.step(min(10.0, g.pending_seconds() + 0.00001))
        raise ValueError(f"{key} did not settle")

    def campaign_route(self, *, early: bool, include_errands: bool = False) -> dict[str, Any]:
        g = self.game
        self.release_available()
        for m in g.tables["missions"].values():
            if m.get("kind") != "story":
                continue
            if holding := m.get("requiresHolding"):
                self.wait_for_holding(holding)
            if include_errands:
                self.buy_supplies()
            self.mission(m["id"])
            if include_errands:
                self.errands()
            if early and m["id"] == g.settings.get("escapeMission"):
                break
        if not early:
            for key in g.tables["holdings"]:
                self.wait_for_holding(key)
        bank = next(p for p in g.campaign.interactions if p["kind"] == "bank")
        self.visit(bank["id"])
        fare = g.settings.get("escapeFare", 25000)
        if g.state["cash"] < fare:
            first = next(iter(g.tables["holdings"]))
            self.wait_for_holding(first)
        g.deposit(fare)
        dock = next(p for p in g.campaign.interactions if p["kind"] == "escape")
        self.visit(dock["id"])
        g.act("depart")
        rendezvous = g.state["escapeRun"]
        self.walk((rendezvous["x"], rendezvous["y"]), rendezvous["radius"] * 0.65)
        if not g.state["ending"]:
            raise ValueError("Did not reach the rendezvous")
        return {
            "ending": g.state["ending"],
            "seconds": round(g.state["clock"], 2),
            "distance": round(self.distance),
            "completed": len(g.state["completed"]),
            "settled": len(g.state["settled"]),
            "stage": g.state["stage"],
            "wealth": g.state["endingWealth"],
            "tick": g.state["tick"],
        }
