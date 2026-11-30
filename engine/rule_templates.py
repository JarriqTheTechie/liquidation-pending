"""Portable, parameterized rule group fragments including executable examples."""

from copy import deepcopy
from typing import Any

from .rule_catalog import Record


def _rule(key: str, label: str, event: str, actions: list[Record], **when: Any) -> Record:
    return dict(
        id=key,
        name=label,
        group="$group",
        enabled=True,
        policy="every",
        when=dict(event=event, **when),
        then=actions,
        **{"else": []},
    )


def _condition(kind: str, key: str, value: Any) -> Record:
    return {"op": "eq", "left": {"kind": kind, "key": key}, "right": {"kind": "literal", "value": value}}


def rule_templates() -> list[Record]:
    def binding(key: str, label: str, kind: str) -> Record:
        return dict(id=key, label=label, kind=kind)

    gate = _rule(
        "unlock",
        "Unlock after collecting the set",
        "pickup.collected",
        [{"type": "door.unlock", "target": "$door"}],
        sources="$pickups",
    )
    gate.update(policy="run")
    gate["if"] = {
        "op": "eq",
        "left": {"kind": "collected", "sources": "$pickups"},
        "right": {"kind": "literal", "value": "$pickupCount"},
    }
    locked = _rule(
        "hint",
        "Explain the locked door",
        "interaction.denied",
        [{"type": "message.show", "value": "$hint"}],
        source="$door",
        filters={"reason": "locked"},
    )
    key_rule = _rule(
        "unlock",
        "Use the key",
        "pickup.collected",
        [{"type": "door.unlock", "target": "$door"}],
        source="$key",
    )
    timed_on = _rule(
        "disable",
        "Turn hazard off",
        "switch.on",
        [
            {"type": "object.disable", "target": "$hazard"},
            {"type": "timer.start", "target": "$timer", "value": "$ticks"},
        ],
        source="$switch",
    )
    timed_off = _rule(
        "enable",
        "Restore the hazard",
        "timer.expired",
        [{"type": "object.enable", "target": "$hazard"}, {"type": "switch.off", "target": "$switch"}],
        filters={"timer": "$timer"},
    )
    start = _rule(
        "begin", "Start the delivery", "room.entered", [{"type": "objective.start", "target": "$objective"}]
    )
    start.update(room="$from", policy="run")
    finish = _rule(
        "finish",
        "Complete the delivery",
        "room.entered",
        [{"type": "objective.complete", "target": "$objective"}],
    )
    finish.update(room="$to", policy="run")
    finish["if"] = _condition("objective", "$objective", "active")
    return [
        dict(
            id="collectible-gate",
            name="Collectible gate",
            description="Open a door after collecting a specific set of pickups.",
            bindings=[
                binding("pickups", "Required pickups", "objects"),
                binding("door", "Locked door", "door"),
                binding("hint", "Denied message", "text"),
            ],
            initial={"doors": {"$door": False}},
            rules=[gate, locked],
            variables=[],
            groups=[],
            scenarios=[
                {
                    "id": "gate",
                    "name": "The complete set unlocks the door",
                    "room": "$doorRoom",
                    "when": [{"event": "pickup.collected", "source": "$eachPickup"}],
                    "then": [_condition("door", "$door", True)],
                }
            ],
        ),
        dict(
            id="key-door",
            name="Key and door",
            description="Unlock a door by picking up one key.",
            bindings=[binding("key", "Key pickup", "object"), binding("door", "Locked door", "door")],
            initial={"doors": {"$door": False}},
            rules=[key_rule],
            variables=[],
            groups=[],
            scenarios=[
                {
                    "id": "unlock",
                    "name": "The key opens the door",
                    "room": "$doorRoom",
                    "when": [{"event": "pickup.collected", "source": "$key"}],
                    "then": [_condition("door", "$door", True)],
                }
            ],
        ),
        dict(
            id="timed-switch",
            name="Timed switch",
            description="Switch off a hazard for a number of fixed ticks.",
            bindings=[
                binding("switch", "Switch", "switch"),
                binding("hazard", "Hazard", "hazard"),
                binding("ticks", "Duration in ticks", "number"),
            ],
            initial={},
            rules=[timed_on, timed_off],
            variables=[],
            groups=[],
            scenarios=[
                {
                    "id": "switch",
                    "name": "Hazard returns on expiry",
                    "room": "$switchRoom",
                    "when": [{"event": "switch.on", "source": "$switch"}, {"ticks": "$ticks"}],
                    "then": [_condition("enabled", "$hazard", True)],
                }
            ],
        ),
        dict(
            id="room-objective",
            name="Multi-room objective",
            description="Track a delivery from its starting room to its destination.",
            bindings=[binding("from", "Starting room", "room"), binding("to", "Destination room", "room")],
            initial={},
            rules=[start, finish],
            variables=[],
            groups=[],
            scenarios=[
                {
                    "id": "delivery",
                    "name": "Delivery completes in the destination room",
                    "room": "$from",
                    "when": [{"enterRoom": "$from"}, {"enterRoom": "$to"}],
                    "then": [_condition("objective", "$objective", "complete")],
                }
            ],
        ),
    ]


def instantiate_template(template: Record | str, bindings: Record, prefix: str) -> Record:
    """Resolve template inputs and allocate independent rule, group, variable, timer and test IDs."""
    if isinstance(template, str):
        template = next((t for t in rule_templates() if t["id"] == template), {})
    if not template or not isinstance(prefix, str) or not prefix.strip():
        raise ValueError("Choose a template and an instance ID.")
    values: Record = {f"${k}": v for k, v in bindings.items()}
    for inp in template.get("bindings", []):
        key, kind = inp["id"], inp["kind"]
        v = bindings.get(key)
        if kind == "objects":
            if not isinstance(v, list) or not v or not all(isinstance(obj, str) and "/" in obj for obj in v):
                raise ValueError(f"Choose qualified object IDs for {key}.")
        elif kind == "number":
            if type(v) is not int or v < 1:
                raise ValueError(f"Choose a positive whole number for {key}.")
        elif (
            not isinstance(v, str)
            or not v.strip()
            or (kind in ("door", "object", "switch", "hazard") and "/" not in v)
        ):
            raise ValueError(f"Supply {inp.get('label', key)}.")
    values.update({"$group": prefix, "$objective": prefix + ".objective", "$timer": prefix + ".timer"})
    for key in ("door", "switch"):
        if key in bindings:
            values["$" + key + "Room"] = bindings[key].split("/", 1)[0]
    pickups = list(dict.fromkeys(bindings.get("pickups", [])))
    values["$pickupCount"] = len(pickups)
    ids = {g["id"]: prefix + "." + g["id"] for g in template.get("groups", [])}
    var_ids = {v["id"]: prefix + "." + v["id"] for v in template.get("variables", [])}
    scoped = {"variable": var_ids, "timer": {}, "objective": {}}
    for rule in template.get("rules", []):
        for action in (*rule.get("then", []), *rule.get("else", [])):
            family = str(action.get("type", "")).partition(".")[0]
            target = action.get("target", "")
            if family in ("timer", "objective") and target and not target.startswith("$"):
                scoped[family][target] = prefix + "." + target

    def replace(item: Any) -> Any:
        if isinstance(item, str):
            return deepcopy(values.get(item, item))
        if isinstance(item, list):
            return [replace(x) for x in item]
        if isinstance(item, dict):
            result = {replace(k): replace(v) for k, v in item.items()}
            operand_ids = scoped.get(result.get("kind", ""), {})
            if result.get("key") in operand_ids:
                result["key"] = operand_ids[result["key"]]
            family = str(result.get("type", "")).partition(".")[0]
            action_ids = scoped.get("variable" if family == "flag" else family, {})
            if result.get("target") in action_ids:
                result["target"] = action_ids[result["target"]]
            for key in ("filters", "data"):
                if "event" in result and isinstance(result.get(key), dict):
                    for field, scope in (("timer", "timer"), ("objective", "objective"), ("key", "variable")):
                        old = result[key].get(field)
                        if old in scoped[scope]:
                            result[key][field] = scoped[scope][old]
            return result
        return item

    frag: Record = {
        key: replace(template.get(key, {} if key == "initial" else []))
        for key in ("rules", "groups", "variables", "scenarios", "initial")
    }
    for row in frag["groups"]:
        row["id"] = ids[row["id"]]
    frag["groups"].insert(0, {"id": prefix, "name": template.get("name", prefix)})
    for row in frag["variables"]:
        row["id"] = var_ids[row["id"]]
    for row in frag["rules"]:
        row["id"] = prefix + "." + row["id"]
        row["group"] = ids.get(row.get("group", ""), prefix)
    for row in frag["scenarios"]:
        row["id"] = prefix + "." + row["id"]
        steps: list[Record] = []
        for step in row.get("when", []):
            if step.get("source") == "$eachPickup":
                steps.extend({**step, "source": p} for p in pickups)
            else:
                steps.append(step)
        row["when"] = steps
        given = row.get("given", {})
        for field, mapping in (
            ("variables", var_ids),
            ("objectives", scoped["objective"]),
            ("progress", scoped["objective"]),
            ("timers", scoped["timer"]),
        ):
            if field in given:
                given[field] = {mapping.get(k, k): v for k, v in given[field].items()}
        for values_by_room in given.get("roomVariables", {}).values():
            for old in list(values_by_room):
                if old in var_ids:
                    values_by_room[var_ids[old]] = values_by_room.pop(old)
    return frag
