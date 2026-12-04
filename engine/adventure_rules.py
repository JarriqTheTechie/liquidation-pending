"""Publish adventure gameplay events to data-authored rules and Studio playtests."""
from __future__ import annotations

import json
import os
from typing import Any

from .rules import RuleRuntime, empty_rules


EVENTS = (
    "campaign.started", "clock.period_changed", "district.entered", "holding.started", "holding.settled",
    "cash.spent", "cash.earned", "fund.deposited", "mission.started", "mission.completed", "relationship.changed",
    "threat.changed", "encounter.started", "encounter.completed", "vehicle.entered", "vehicle.exited",
    "vehicle.purchased", "vehicle.repaired", "item.purchased", "item.used", "property.acquired", "property.upgraded",
    "npc.spoken", "ending.reached", "safehouse.saved", "safehouse.rested", "player.dodged", "player.struck",
    "player.damaged", "safehouse.loaded", "input.pressed", "input.released",
)


def adventure_sheet(data: dict[str, Any]) -> dict[str, Any]:
    """Translate the campaign editor's event/filter/message rows to native rules."""
    sheet = empty_rules()
    fields = {"amount":"number", "value":"number", "text":"string", "subject":"string", "kind":"string", "stage":"number"}
    sheet["hooks"] = [{"id":"custom."+event, "kind":"event", "name":event, "payload":fields} for event in EVENTS]
    for row in data.get("rules", []):
        event = row.get("event", "")
        if event not in EVENTS:
            raise ValueError(f"Unknown adventure rule event {event!r}")
        when: dict[str, Any] = {"event":"custom."+event}
        if row.get("source"):
            when["filters"] = {"subject":row["source"]}
        sheet["rules"].append({"id":row["id"], "name":row.get("name",row["id"]), "enabled":row.get("enabled",True),
                               "policy":"run" if row.get("once",False) else "every", "when":when,
                               "then":[{"type":"message.show","value":row["message"]}]})
    return sheet


class AdventureRules:
    def __init__(self, game: Any, data: dict[str, Any]) -> None:
        self.game = game
        self.debug = os.environ.get("STUDIO_RULE_DEBUG") == "1"
        self.runtime = RuleRuntime(adventure_sheet(data), starter="adventure", on_action=self._action)
        self.initial = self.runtime.snapshot()
        self.previous = getattr(game, "on_event", None)
        self.state = game.state
        self.restore()
        game.on_event = self.observe
        if not self.state.get("ruleState"):
            for record in tuple(game.events):
                self.observe(record)

    def restore(self) -> None:
        self.state = self.game.state
        snapshot = self.state.get("ruleState")
        self.runtime.restore(snapshot or self.initial)

    def _action(self, action: dict[str, Any]) -> None:
        if action["type"] == "message.show":
            self.game.state["ruleNotice"] = action["value"]
            self.game.state["ruleNoticeUntil"] = self.game.state.get("clock",0) + 6

    def _send(self, record: dict[str, Any]) -> None:
        print("STUDIO_RULE "+json.dumps({**record,"type":"adventure"}, ensure_ascii=True), flush=True)

    def observe(self, record: dict[str, Any]) -> None:
        if self.previous:
            self.previous(record)
        if self.game.state is not self.state or record["id"] == "safehouse.loaded":
            self.restore()
        event = record["id"]
        if event in EVENTS:
            body = record.get("payload", {})
            source = str(record.get("source", ""))
            value = body.get("value", "")
            fields = {"amount":body.get("amount",0), "value":value if type(value) in (int,float) else 0, "text":str(value),
                      "stage":self.game.state.get("stage",1), "subject":source, "kind":str(body.get("kind",""))}
            self.runtime.emit("custom."+event,room=record.get("room",""),source=source,data=fields)
            if event == "safehouse.saved" or self.runtime.watches("custom."+event):
                self.game.state["ruleState"] = self.runtime.snapshot()
        if self.debug:
            self._send(record)

    def advance(self) -> None:
        if self.state is not self.game.state:
            self.restore()
        self.runtime.advance()
