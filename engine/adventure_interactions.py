"""Location-bound options and transactions shared by adventure play and Studio scenarios."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from .adventure_data import INTERACTIVE, AdventureCampaign, Row, number


class AdventureInteractions:
    campaign: AdventureCampaign
    settings: Row
    tables: dict[str, dict[str, Row]]
    state: Row
    if TYPE_CHECKING:

        def hour(self) -> float:
            raise NotImplementedError

        def _clock(self, seconds: float) -> None:
            raise NotImplementedError

        def _can_move(self, x: float, y: float, mode: str) -> bool:
            raise NotImplementedError

        def _start(self) -> None:
            raise NotImplementedError

        def save(self) -> bool:
            raise NotImplementedError

        def load(self) -> bool:
            raise NotImplementedError

        def emit(self, event: str, source: str, **payload: Any) -> None:
            raise NotImplementedError

        def finish(self, ending: str) -> None:
            raise NotImplementedError

        def start_encounter(self, kind: str = "", *, mission: bool = False) -> None:
            raise NotImplementedError

        def _end_encounter(self, victory: bool) -> None:
            raise NotImplementedError

        def raise_threat(self, key: str, amount: float) -> None:
            raise NotImplementedError

        def notice(self, text: str) -> str:
            raise NotImplementedError

        def objective(self) -> Row | None:
            raise NotImplementedError

        def balances(self) -> dict[str, int]:
            raise NotImplementedError

        def current_vehicle(self) -> Row | None:
            raise NotImplementedError

    def open_at(self, row: Row) -> bool:
        start, end = row.get("openHour", 0), row.get("closeHour", 24)
        hour = self.hour()
        return bool(start == end or (start <= hour < end if start < end else hour >= start or hour < end))

    def relationship(self, key: str) -> int:
        return int(self.state["relationships"].get(key, 0))

    def _relation(self, key: str, delta: int) -> None:
        if key and delta:
            value = min(2, max(-2, self.relationship(key) + delta))
            self.state["relationships"][key] = value
            self.emit("relationship.changed", key, value=value)

    def _contact_home(self, contact: Row) -> str:
        for interval in contact.get("schedule", []):
            if self.open_at({"openHour": interval["from"], "closeHour": interval["to"]}):
                return str(interval["instance"])
        return str(contact.get("instance", ""))

    def _scheduled_place(self, place: Row) -> Row:
        if position:=self.state.get("actorPositions",{}).get(place["id"]):return {**place,**position}
        if place["kind"] == "contact" and (person := self.tables["contacts"].get(place.get("contact", ""))):
            address = self.campaign.instances[self._contact_home(person) or place["id"]]
            return {**place, "x": address["x"], "y": address["y"]}
        return place

    def _vehicle_row(self, key: str) -> Row | None:
        state = self.state["vehicles"][key]
        if state["stored"]:
            return None
        model = self.tables["vehicles"][state["type"]]
        base = self.campaign.instances.get(key, {})
        return {
            **model,
            **base,
            **state,
            "id": key,
            "name": base.get("name", model["name"]),
            "kind": "vehicle",
            "vehicle": state["type"],
            "width": base.get("width", model.get("width", 28)),
            "height": base.get("height", model.get("height", 16)),
        }

    def world_instances(self) -> list[Row]:
        """Resolve visual prefab overrides, scheduled contacts and parked vehicle transforms."""
        rows = []
        for row in self.campaign.instances.values():
            if row["kind"] == "vehicle" and row["id"] in self.state["vehicles"]:
                continue
            if row["kind"] == "contact" and row.get("contact"):
                contact = self.tables["contacts"][row["contact"]]
                if contact.get("instance", row["id"]) != row["id"]:
                    continue
                if not self.open_at(contact):
                    continue
                row = self._scheduled_place(row)
            rows.append({**row,**self.state.get("actorPositions",{}).get(row["id"],{})})
        for key in self.state["vehicles"]:
            car = self._vehicle_row(key)
            if car:
                rows.append(car)
        return rows

    def nearby(self) -> list[Row]:
        s = self.state
        if s["interior"]:
            place = self.campaign.instances.get(s["interior"])
            return [place] if place is not None else []
        radius = self.settings.get("interactionRadius", 44)
        hits = []
        # Only interactive placements can open a transaction. A mission can use
        # an otherwise decorative waypoint as its destination.
        objective_id = self.tables["missions"].get(s["activeMission"], {}).get("target")
        sources = {m["source"] for m in self.tables["missions"].values()}
        for row in self.world_instances():
            if row["kind"] not in INTERACTIVE and row["id"] != objective_id and row["id"] not in sources:
                continue
            if row["id"] == s["vehicle"]:
                continue
            dx = max(0.0, abs(s["x"] - row["x"]) - row["width"] / 2)
            dy = max(0.0, abs(s["y"] - row["y"]) - row["height"] / 2)
            distance = math.hypot(dx, dy)
            if distance <= float(row.get("radius", radius) or 0):
                hits.append((distance, row["id"], row))
        return [r for _, _, r in sorted(hits, key=lambda entry: (entry[0], entry[1]))]

    def nearest(self) -> Row | None:
        rows = self.nearby()
        return rows[0] if rows else None

    def mission_available(self, row: Row) -> bool:
        s = self.state
        return (
            not s["activeMission"]
            and row["id"] not in s["completed"]
            and row.get("stage", 1) <= s["stage"]
            and all(key in s["completed"] for key in row.get("requires", []))
            and (not row.get("requiresHolding") or row["requiresHolding"] in s["settled"])
            and (not row.get("requiresChoice") or row["requiresChoice"] in s["choices"])
            and self.relationship(row.get("relationship", "")) >= row.get("minRelationship", -2)
        )

    def _objective_ready(self, mission: Row) -> bool:
        obj = mission.get("objective", "visit")
        if obj == "fight":
            return bool(self.state.get("missionCleared", self.state["wins"] > self.state["missionWins"]))
        if obj in ("drive", "boat"):
            return bool(self.state.get("missionTravel", 0) >= mission.get("distance", 35))
        return True

    def _price(self, item: Row, place: Row) -> int:
        rel = self.relationship(place.get("contact", ""))
        return round(float(item.get("price", 0)) * (1 - 0.1 * rel))

    def _capacity(self) -> int:
        car = self.current_vehicle()
        return int(
            self.settings.get("inventoryCapacity", 8)
            + self.state.get("capacityBonus", 0)
            + (car["capacity"] if car else 0)
        )

    def _departure_ready(self) -> bool:
        s = self.state
        return (
            s["fund"] >= self.settings.get("escapeFare", 25000)
            and not s["escapeRun"]
            and (not self.settings.get("escapeMission") or self.settings["escapeMission"] in s["completed"])
        )

    def options(self, instance_id: str | None = None) -> list[Row]:
        """Return actions the player can take now. The same conditions are checked again on execution."""
        s = self.state
        result: dict[str, Row] = {}

        def add(key: str, label: str, detail: str = "", source: str = "") -> None:
            result.setdefault(key, {"id": key, "label": label, "detail": detail, "source": source})

        if s["ending"]:
            add("retry", "Return to last safehouse")
            add("new", "Begin a new campaign")
            return list(result.values())
        if s["vehicle"]:
            add("exit", "Leave vehicle")
        if s["interior"]:
            add("outside", "Return to the street")
        places = self.nearby()
        for place in places:
            pid = place["id"]
            kind = place["kind"]
            if instance_id and instance_id != pid:
                continue

            def local(key: str, label: str, detail: str = "", source: str = pid) -> None:
                add(key, label, detail, source)

            if not self.open_at(place) or s["investigation"] >= place.get("closeAtInvestigation", 101):
                continue
            for mission in self.tables["missions"].values():
                mid = mission["id"]
                if mission["source"] == pid and self.mission_available(mission):
                    local("mission:" + mid, "Accept · " + mission["name"], mission.get("description", ""))
                if mission["target"] == pid and s["activeMission"] == mid and self._objective_ready(mission):
                    local("complete:" + mid, "Complete · " + mission["name"], mission.get("completeText", ""))
            if kind == "contact" and (key := place.get("contact")):
                contact = self.tables["contacts"][key]
                local("talk:" + key, "Talk to " + contact["name"], contact.get("dialogue", ""))
                chosen_groups = {
                    r.get("group", "conversation")
                    for r in contact.get("choices", [])
                    if key + "/" + r["id"] in s["choices"]
                }
                for choice in contact.get("choices", []):
                    if choice.get("group", "conversation") not in chosen_groups and s["cash"] >= choice.get(
                        "price", 0
                    ):
                        local("choice:" + key + ":" + choice["id"], choice["label"], choice.get("text", ""))
            if (
                kind == "vehicle"
                and not s["vehicle"]
                and (pid in s["ownedVehicles"] or place.get("public", False))
            ):
                local(
                    "enter:" + pid,
                    "Board " + place["name"]
                    if self.tables["vehicles"][place["vehicle"]].get("water")
                    else "Drive " + place["name"],
                )
            owned = kind != "safehouse" or pid in s["properties"]
            if kind == "safehouse" and not owned:
                if s["cash"] >= place.get("price", 0):
                    local("property:" + pid, f"Acquire {place['name']} · ${place.get('price', 0):,}")
                continue
            if (
                kind in {"safehouse", "bank", "garage", "shop", "contact"}
                and place.get("interior")
                and not s["interior"]
                and not s["vehicle"]
                and not s["encounter"]
            ):
                local("inside:" + pid, "Enter " + place["name"])
            if kind in {"safehouse", "bank"}:
                if not s["pending"]:
                    for h in self.tables["holdings"].values():
                        if h["id"] not in s["settled"] and h.get("stage", 1) <= s["stage"]:
                            local(
                                "release:" + h["id"],
                                f"Release {h['name']} · ${h['value']:,}",
                                f"{h['seconds'] / 60:g} minutes",
                            )
                for amount in sorted({v for v in (1000, 5000, 25000, 100000, s["cash"]) if 0 < v <= s["cash"]}):
                    local("deposit:" + str(amount), f"Reserve ${amount:,} for departure")
            if kind in {"shop", "garage", "dock", "safehouse"}:
                for key in place.get("items", list(self.tables["items"]) if kind == "shop" else []):
                    item = self.tables["items"][key]
                    price = self._price(item, place)
                    if s["cash"] >= price and sum(s["inventory"].values()) < self._capacity():
                        local("buy:" + key, f"Buy {item['name']} · ${price:,}", item.get("description", ""))
            if kind in {"garage", "safehouse", "dock"}:
                if kind in {"garage", "dock"}:
                    for key, car in self.tables["vehicles"].items():
                        if bool(car.get("water", False)) != (kind == "dock"):
                            continue
                        price = self._price(car, place)
                        if s["cash"] >= price and not any(
                            v["type"] == key and k in s["ownedVehicles"] for k, v in s["vehicles"].items()
                        ):
                            local("purchase:" + key, f"Purchase {car['name']} · ${price:,}")
                if s["vehicle"]:
                    v = s["vehicles"][s["vehicle"]]
                    car = self.tables["vehicles"][v["type"]]
                    if bool(car.get("water")) == (kind == "dock"):
                        repair = self._repair_price(v)
                        if repair and repair <= s["cash"]:
                            local("repair", "Repair vehicle · $" + f"{repair:,}")
                        if s["vehicle"] in s["ownedVehicles"]:
                            local("store", "Store vehicle here")
                if not s["vehicle"]:
                    for key, v in s["vehicles"].items():
                        if v["stored"] == pid:
                            local("retrieve:" + key, "Retrieve " + self.tables["vehicles"][v["type"]]["name"])
            if kind == "safehouse" and not s["encounter"]:
                local("save", "Save at " + place["name"])
                local("rest:" + pid, "Rest and recover", f"Advance {self._rest_time(place) / 60:g} minutes")
                cost = int(place.get("upgradePrice", 4500) * (1 + s["upgrades"].get(pid, 0)))
                if s["cash"] >= cost and s["upgrades"].get(pid, 0) < 3:
                    local("upgrade:" + pid, f"Improve facilities · ${cost:,}")
                space = (
                    place.get("storageCapacity", 12)
                    + 6 * s["upgrades"].get(pid, 0)
                    - sum(s["stash"].get(pid, {}).values())
                )
                for key, count in s["inventory"].items():
                    if count > 0 and space > 0:
                        local("stash:" + key, "Store " + self.tables["items"][key]["name"])
                for key, count in s["stash"].get(pid, {}).items():
                    if count > 0 and sum(s["inventory"].values()) < self._capacity():
                        local("take:" + key, "Collect " + self.tables["items"][key]["name"])
            if kind in {"escape", "dock"} and self._departure_ready():
                local(
                    "depart",
                    "Begin final departure",
                    f"Fare ${self.settings.get('escapeFare', 25000):,} · retain ${self.retained():,}",
                )
            if kind == "surrender":
                local("surrender", "Surrender to the investigation", "Ends this run.")
        for key, count in s["inventory"].items():
            if count > 0:
                item = self.tables["items"][key]
                add("use:" + key, "Use " + item["name"], item.get("description", ""))
        add("info:portfolio", "Review portfolio")
        add("info:mission", "Review current objective")
        return list(result.values())

    def retained(self) -> int:
        return int(max(0, self.state["cash"] + self.state["fund"] - self.settings.get("escapeFare", 25000)))

    def _spend(self, amount: int, source: str) -> None:
        number(amount, "Purchase amount", 0, integer=True)
        if amount > self.state["cash"]:
            raise ValueError("Insufficient available cash")
        self.state["cash"] -= amount
        self.emit("cash.spent", source, amount=amount, cash=self.state["cash"])

    def deposit(self, amount: int) -> str:
        number(amount, "Deposit", 1, integer=True)
        places = self.nearby()
        if self.state["ending"] or not any(
            self.open_at(p)
            and self.state["investigation"] < p.get("closeAtInvestigation", 101)
            and (p["kind"] == "bank" or (p["kind"] == "safehouse" and p["id"] in self.state["properties"]))
            for p in places
        ):
            raise ValueError("Reserve funds at a bank or an owned safehouse")
        if amount > self.state["cash"]:
            raise ValueError("Insufficient available cash")
        self.state["cash"] -= amount
        self.state["fund"] += amount
        self.emit("fund.deposited", "escape", amount=amount, value=self.state["fund"])
        return self.notice(f"${amount:,} reserved for departure.")

    def _repair_price(self, vehicle: Row) -> int:
        cost: float = (
            (self.tables["vehicles"][vehicle["type"]]["durability"] - vehicle["durability"])
            * self.settings.get("repairPerPoint", 12)
        )
        return math.ceil(cost)

    def _rest_time(self, place: Row) -> float:
        return float(place["restSeconds"] if "restSeconds" in place else self.settings.get("restSeconds", 60))

    def _parking(self, x: float, y: float, water: bool) -> tuple[float, float]:
        mode = "water" if water else "land"
        for radius in (0, 14, 28, 44, 60, 82, 110, 150, 200):
            for i in range(16):
                angle = i * math.pi / 8
                px, py = x + radius * math.cos(angle), y + radius * math.sin(angle)
                if self._can_move(px, py, mode):
                    return px, py
        raise ValueError("There is no usable parking or landing here")

    def act(self, option_id: str, instance_id: str | None = None) -> str:
        """Execute a currently available menu choice and return player-facing feedback."""
        available = {o["id"]: o for o in self.options(instance_id)}
        if option_id not in available:
            raise ValueError("This action is unavailable here: " + option_id)
        selected = available[option_id]
        kind, _, key = option_id.partition(":")
        pid = selected["source"]
        place = self.campaign.instances.get(pid, {})
        s = self.state
        if kind == "info":
            if key == "portfolio":
                b = self.balances()
                return self.notice(
                    f"Portfolio ${b['portfolio']:,}   Pending ${b['pending']:,}   Cash ${b['cash']:,}   Fund ${b['fund']:,}"
                )
            target = self.objective()
            return self.notice(
                target["description"] if target else "Explore Nassau, review the portfolio or prepare to depart."
            )
        if kind == "new":
            self._start()
            return self.notice("A new campaign begins.")
        if kind == "retry":
            if not self.load():
                self._start()
            return self.notice("Back in Nassau.")
        if kind == "inside":
            s["interior"] = key
            return self.notice(place["name"])
        if kind == "outside":
            s["interior"] = ""
            return self.notice("Back on the street.")
        if kind == "save":
            if not self.save():
                raise ValueError("No save directory is available")
            return self.notice("Safehouse progress saved.")
        if kind == "deposit":
            return self.deposit(int(key))
        if kind == "release":
            h = self.tables["holdings"][key]
            s["pending"] = {"id": key, "amount": h["value"], "due": s["clock"] + h["seconds"]}
            self.emit("holding.started", key, amount=h["value"], seconds=h["seconds"])
            return self.notice(h["name"] + " is pending.")
        if kind == "rest":
            duration = self._rest_time(place)
            if s["pending"]:
                # Rest advances every deadline in the same order as uninterrupted play.
                before = max(0.0, min(duration, s["pending"]["due"] - s["clock"]))
                self._clock(before)
                duration -= before
            while duration > 0 and not s["ending"]:
                piece = min(duration, 15.0)
                self._clock(piece)
                duration -= piece
            if s["ending"]:
                return str(s["epilogue"])
            s["health"] = min(100.0, s["health"] + 35 + 15 * s["upgrades"].get(pid, 0))
            s["stamina"] = 100.0
            s["nextEncounter"] = max(s["nextEncounter"], s["clock"] + 12)
            self.emit("safehouse.rested", pid, day=s["day"])
            return self.notice("Recovered. Time and the investigation advanced.")
        if kind == "property":
            self._spend(place["price"], pid)
            s["properties"].append(pid)
            self.emit("property.acquired", pid)
            return self.notice("Safehouse acquired.")
        if kind == "upgrade":
            level = s["upgrades"].get(pid, 0)
            self._spend(int(place.get("upgradePrice", 4500) * (1 + level)), pid)
            s["upgrades"][pid] = level + 1
            self.emit("property.upgraded", pid, value=level + 1)
            return self.notice("Facilities improved. Storage and recovery increased.")
        if kind in ("buy", "use", "stash", "take"):
            return self._item_action(kind, key, place)
        if kind in ("purchase", "enter", "exit", "store", "retrieve", "repair"):
            return self._car_action(kind, key, place)
        if kind == "talk":
            person = self.tables["contacts"][key]
            self.emit("npc.spoken", key, value=self.relationship(key))
            return self.notice(str(person["dialogue"]))
        if kind == "choice":
            contact_id, choice = key.split(":", 1)
            row = next(r for r in self.tables["contacts"][contact_id]["choices"] if r["id"] == choice)
            self._spend(row.get("price", 0), contact_id)
            s["choices"].append(contact_id + "/" + choice)
            if row.get("flag"):
                s["choices"].append(row["flag"])
            self._relation(contact_id, row.get("relationship", 0))
            return self.notice(str(row.get("text", "Decision remembered.")))
        if kind in ("mission", "complete"):
            mission = self.tables["missions"][key]
            if kind == "mission":
                s["activeMission"] = key
                s["missionWins"] = s["wins"]
                s["missionTravel"] = 0.0
                s["missionCleared"] = False
                self.emit("mission.started", key, stage=s["stage"])
                return self.notice(str(mission.get("acceptText", mission.get("description", mission["name"]))))
            s["activeMission"] = ""
            s["completed"].append(key)
            s["cash"] += mission.get("reward", 0)
            if mission.get("advanceStage"):
                s["stage"] = min(5, max(s["stage"], mission.get("stage", 1) + 1))
            self.raise_threat(
                "investigation", mission.get("investigationCost", 4.5 if mission.get("advanceStage") else 0)
            )
            self.raise_threat("bounty", mission.get("bountyCost", 3.5 if mission.get("advanceStage") else 0))
            self._relation(mission.get("relationship", ""), mission.get("relationshipReward", 1))
            self.emit("mission.completed", key, amount=mission.get("reward", 0), stage=s["stage"])
            self.emit("cash.earned", key, amount=mission.get("reward", 0), cash=s["cash"])
            return self.notice(mission.get("completeText", "Completed " + mission["name"]))
        if kind == "surrender":
            self.finish("surrender")
            return str(s["epilogue"])
        if kind == "depart":
            target = self.campaign.instances.get(
                str(place.get("escapeTarget", self.settings.get("escapeTarget", "")))
            )
            if target is None:
                mode = bool((self.current_vehicle() or {}).get("water"))
                x, y = self._parking(s["x"] + 70, s["y"] + 35, mode)
            else:
                x, y = target["x"], target["y"]
            s["escapeRun"] = {"x": x, "y": y, "radius": self.settings.get("escapeRadius", 28)}
            s["interior"] = ""
            return self.notice("Final departure. Reach the rendezvous marker.")
        raise ValueError("Unknown adventure action: " + kind)

    def _item_action(self, kind: str, key: str, place: Row) -> str:
        s = self.state
        item = self.tables["items"][key]
        inv = s["inventory"]
        if kind == "buy":
            price = self._price(item, place)
            self._spend(price, key)
            inv[key] = inv.get(key, 0) + 1
            self.emit("item.purchased", key, amount=price)
            return self.notice(item["name"] + " added to inventory.")
        if kind in ("stash", "take"):
            stash = s["stash"].setdefault(place["id"], {})
            src, dst = (inv, stash) if kind == "stash" else (stash, inv)
            src[key] -= 1
            dst[key] = dst.get(key, 0) + 1
            return self.notice(item["name"] + (" stored." if kind == "stash" else " retrieved."))
        power = item.get("power", 20)
        effect = item.get("kind", "food")
        if effect == "equipment":
            s["equipped"] = key
        elif effect == "clothing":
            s["outfit"] = key
        elif effect == "capacity":
            s["capacityBonus"] = s.get("capacityBonus", 0) + power
        else:
            s["health"] = min(100.0, s["health"] + power)
            if effect in ("food", "recovery"):
                s["stamina"] = min(100.0, s["stamina"] + power)
        if effect not in ("equipment", "clothing"):
            inv[key] -= 1
        self.emit("item.used", key, kind=effect)
        return self.notice(
            item["name"] + " equipped." if effect in ("equipment", "clothing") else item["name"] + " used."
        )

    def _car_action(self, kind: str, key: str, place: Row) -> str:
        s = self.state
        cars = s["vehicles"]
        pid = place.get("id", "")
        if kind == "purchase":
            car = self.tables["vehicles"][key]
            x, y = self._parking(s["x"], s["y"], bool(car.get("water")))
            self._spend(self._price(car, place), key)
            vehicle_id = "@owned-" + key
            cars[vehicle_id] = {
                "x": x,
                "y": y,
                "angle": s["facing"],
                "type": key,
                "stored": "",
                "durability": car["durability"],
            }
            s["ownedVehicles"].append(vehicle_id)
            self.emit("vehicle.purchased", vehicle_id, kind=key)
            return self.notice(car["name"] + " ready nearby.")
        if kind == "retrieve":
            v = cars[key]
            model = self.tables["vehicles"][v["type"]]
            x, y = self._parking(s["x"], s["y"], bool(model.get("water")))
            v.update(stored="", x=x, y=y)
            return self.notice(model["name"] + " ready nearby.")
        if kind == "enter":
            v = cars[key]
            s.update(vehicle=key, x=v["x"], y=v["y"], facing=v["angle"], speed=0.0, interior="")
            self.emit("vehicle.entered", key, kind=v["type"])
            return self.notice(self.tables["vehicles"][v["type"]]["name"])
        v = cars[s["vehicle"]]
        if kind == "repair":
            price = self._repair_price(v)
            self._spend(price, s["vehicle"])
            v["durability"] = self.tables["vehicles"][v["type"]]["durability"]
            self.emit("vehicle.repaired", s["vehicle"], amount=price)
            return self.notice("Vehicle repaired.")
        x, y = self._parking(
            s["x"] + 15 * math.cos(s["facing"] + math.pi / 2),
            s["y"] + 15 * math.sin(s["facing"] + math.pi / 2),
            False,
        )
        old = s["vehicle"]
        if kind == "store":
            v["stored"] = pid
        s.update(vehicle="", x=x, y=y, speed=0.0)
        self.emit("vehicle.exited", old, kind=v["type"])
        return self.notice("Vehicle stored." if kind == "store" else "On foot.")

    def finish_escape(self) -> None:
        s = self.state
        fare = self.settings.get("escapeFare", 25000)
        if s["fund"] < fare:
            raise ValueError("Insufficient departure funds")
        s["fund"] -= fare
        wealth = s["cash"] + s["fund"]
        if len(s["settled"]) == len(self.tables["holdings"]):
            ending = "complete"
        elif wealth >= self.settings.get("millionaire", 1000000):
            ending = "millionaire"
        elif wealth >= self.settings.get("comfortable", 250000):
            ending = "comfortable"
        else:
            ending = "desperate"
        self.finish(ending)
