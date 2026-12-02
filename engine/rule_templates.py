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


def _condition(kind: str, key: str, value: Any, op: str = "eq") -> Record:
    return {"op": op, "left": {"kind": kind, "key": key}, "right": {"kind": "literal", "value": value}}


def _binding(key: str, label: str, kind: str, default: str | int | None = None,
             *, object_kind: str | None = None) -> Record:
    row: Record = dict(id=key, label=label, kind=kind)
    if default is not None:
        row["defaultValue"] = default
    if object_kind is not None:
        row["objectKind"] = object_kind
    return row


def _setup(text: str, kind: str = "setup") -> Record:
    return dict(kind=kind, text=text)


def rule_templates() -> list[Record]:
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
            mechanicGroup="Progression",
            setup=[_setup("Place the pickups where the player can collect them before the locked door. Link the door to its destination room.")],
            bindings=[
                _binding("pickups", "Required pickups", "objects", object_kind="pickup"),
                _binding("door", "Locked door", "door"),
                _binding("hint", "Denied message", "text", "Collect the required items to open this door."),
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
            mechanicGroup="Progression",
            setup=[_setup("Place a pickup the player can reach before the locked door. Choose it as the key and bind an existing door linked to a destination room.")],
            bindings=[_binding("key", "Key pickup", "object"), _binding("door", "Locked door", "door")],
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
            mechanicGroup="Interaction",
            setup=[_setup("Place a switch within reach of a safe spot and bind a hazard that starts enabled. Set the duration long enough for the player to cross while the hazard is off.")],
            bindings=[
                _binding("switch", "Switch", "switch"),
                _binding("hazard", "Hazard", "hazard"),
                _binding("ticks", "Duration in ticks", "number", 320),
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
            mechanicGroup="Progression",
            setup=[_setup("Choose two different rooms and connect them by a playable route. Enter the starting room before the destination.")],
            bindings=[_binding("from", "Starting room", "room"), _binding("to", "Destination room", "room")],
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
    ] + _interaction_templates() + _puzzle_templates() + _inventory_templates() + _progression_templates() + _loop_templates()


def _mechanic(key: str, name: str, group: str, description: str,
              bindings: list[Record], rules: list[Record], *,
              setup: list[Record] | None = None, **fragment: Any) -> Record:
    return dict(id=key, name=name, mechanicGroup=group, description=description,
                bindings=bindings, rules=rules, setup=setup or [], **fragment)


def _say(value: str) -> Record:
    return dict(type="message.show", value=value)


def _variable(key: str, name: str, kind: str, default: Any) -> Record:
    return dict(id=key, name=name, type=kind, scope="project", default=default)


def _interaction_templates() -> list[Record]:
    group = "Interaction"
    return [
        _mechanic(
            "press-to-interact", "Press to interact", group,
            "Display a message when the player interacts with a switch.",
            [_binding("switch", "Interaction switch", "switch"),
             _binding("message", "Message", "text", "The switch clicks.")],
            [_rule("interact", "Respond to the switch", "interaction.accepted",
                   [_say("$message")], source="$switch")],
            setup=[_setup("Place and bind a Switch the player can stand next to."),
                   _setup("Press E or the gamepad interact button beside the switch.", "controls")],
        ),
        _mechanic(
            "enter-area", "Enter an area", group,
            "Display a message when the player enters a zone.",
            [_binding("zone", "Player zone", "zone"),
             _binding("message", "Message", "text", "You’ve entered a new area.")],
            [_rule("enter", "Welcome the player", "zone.entered", [_say("$message")], source="$zone")],
            setup=[_setup("Place a Zone across the path where the message should appear. The player needs room to approach and enter its bounds.")],
        ),
        _mechanic(
            "push-pull-feedback", "Push or pull a crate", group,
            "Show feedback when a configured crate starts moving. Hold G or the right shoulder button to grab it.",
            [_binding("prop", "Pushable prop", "prop"),
             _binding("push", "Push message", "text", "Crate pushed."),
             _binding("pull", "Pull message", "text", "Crate pulled.")],
            [_rule("push", "Report a push", "object.pushed", [_say("$push")], source="$prop"),
             _rule("pull", "Report a pull", "object.pulled", [_say("$pull")], source="$prop")],
            setup=[_setup("Apply Push or pull an object first, then bind that prop here. Leave free space beside it and in its travel direction.")],
        ),
        _mechanic(
            "talk", "Talk on interaction", group,
            "Give an NPC or intercom one line of dialogue using a nearby interaction switch.",
            [_binding("switch", "Switch near the speaker", "switch"),
             _binding("message", "Spoken line", "text", "The way ahead is clear.")],
            [_rule("speak", "Speak to the player", "interaction.accepted", [_say("$message")], source="$switch")],
            setup=[_setup("Place a reachable Switch at the speaker or intercom and bind it as the interaction point."),
                   _setup("Place speaker artwork next to the switch if the line belongs to a visible character.", "optional")],
        ),
    ]


def _puzzle_templates() -> list[Record]:
    sequence = [
        _rule("first", "Begin with the first switch", "interaction.accepted",
              [dict(type="variable.set", target="sequence", value=1)], source="$first"),
        _rule("second", "Accept the second switch", "interaction.accepted",
              [dict(type="variable.set", target="sequence", value=2)], source="$second"),
        _rule("third", "Complete the switch sequence", "interaction.accepted",
              [dict(type="variable.set", target="sequence", value=3),
               dict(type="door.unlock", target="$door"), _say("$success")], source="$third"),
    ]
    for index, row in enumerate(sequence[1:], start=1):
        row["if"] = _condition("variable", "sequence", index)
        row["else"] = [dict(type="variable.set", target="sequence", value=0), _say("$wrong")]
    together = _rule("open", "Unlock while both switches are on", "switch.on",
                     [dict(type="door.unlock", target="$door"), _say("$success")],
                     sources=["$first", "$second"])
    together["if"] = dict(op="all", conditions=[
        _condition("switch", "$first", True),
        _condition("switch", "$second", True),
    ])
    return [
        _mechanic(
            "ordered-switches", "Ordered switches", "Interaction",
            "Press three switches in order to unlock a door. A wrong press sends the player back to the first switch.",
            [_binding("first", "First switch", "switch"), _binding("second", "Second switch", "switch"),
             _binding("third", "Third switch", "switch"), _binding("door", "Locked door", "door"),
             _binding("success", "Success message", "text", "Sequence complete. The door is unlocked."),
             _binding("wrong", "Wrong order message", "text", "Start again at the first switch.")],
            sequence,
            setup=[_setup("Place three separate switches the player can reach while the door is locked. Bind them in the intended order and link the door to its destination.")],
            variables=[_variable("sequence", "Switch sequence progress", "int", 0)],
            initial={"doors": {"$door": False}}, distinctBindings=["first", "second", "third"],
        ),
        _mechanic(
            "simultaneous-switches", "Simultaneous switches", "Interaction",
            "Unlock a door while both switches are on. One player can toggle them in either order.",
            [_binding("first", "Switch A", "switch"), _binding("second", "Switch B", "switch"),
             _binding("door", "Locked door", "door"),
             _binding("success", "Success message", "text", "Both switches are on. The door is unlocked.")],
            [together, _rule("close", "Lock when either switch turns off", "switch.off",
                             [dict(type="door.lock", target="$door")], sources=["$first", "$second"])],
            setup=[_setup("Place two different Switch objects before the locked door and link the door to its destination. Both switches should be reachable by one player.")],
            initial={"doors": {"$door": False}, "switches": {"$first": False, "$second": False}},
            distinctBindings=["first", "second"],
        ),
    ]


def _inventory_templates() -> list[Record]:
    group = "Items & economy"
    collect = _rule("complete", "Finish collecting the set", "collection.completed",
                    [dict(type="flag.set", target="complete"), _say("$message")], sources="$pickups")
    equip = _rule("toggle", "Toggle the equipment display", "interaction.accepted",
                  [dict(type="flag.set", target="equipped"), dict(type="object.show", target="$visual")],
                  source="$switch")
    equip["if"] = dict(op="all", conditions=[
        _condition("inventory", "$item", 1, "gte"),
        _condition("variable", "equipped", False),
    ])
    equip["else"] = [dict(type="flag.clear", target="equipped"), dict(type="object.hide", target="$visual")]
    appearance = _rule("appearance", "Apply equipment visibility when entering the room", "room.entered",
                       [dict(type="object.show", target="$visual")])
    appearance.update(room="$visualRoom")
    appearance["if"] = _condition("variable", "equipped", True)
    appearance["else"] = [dict(type="object.hide", target="$visual")]
    spend = _rule("exchange", "Exchange only when the player can afford it", "interaction.accepted", [
        dict(type="inventory.remove", target="$payment", value="$cost"),
        dict(type="inventory.add", target="$reward", value="$quantity"),
        _say("$success"),
    ], source="$switch")
    spend["if"] = _condition("inventory", "$payment", "$cost", "gte")
    spend["else"] = [_say("$denied")]
    consume = _rule("use", "Use the selected inventory item", "interaction.accepted",
                    [dict(type="inventory.use", target="$item", value="$amount"), _say("$success")],
                    source="$switch")
    consume["if"] = _condition("inventory", "$item", "$amount", "gte")
    consume["else"] = [_say("$denied")]
    return [
        _mechanic(
            "collectible-set", "Collect an item set", group,
            "Track unique pickups and mark the set complete when every selected item is collected.",
            [_binding("pickups", "Required pickups", "objects", object_kind="pickup"),
             _binding("message", "Set completed message", "text", "Collection complete.")],
            [collect], variables=[_variable("complete", "Collection complete", "bool", False)],
            setup=[_setup("Place the required pickups and bind the full set. Make every item reachable along the playable route."),
                   _setup("Use the generated Collection complete variable as a condition if the set should unlock another action.", "optional")],
        ),
        _mechanic(
            "pickup-inventory", "Pick up an inventory item", group,
            "Add a stack of items to the player’s inventory when they collect a pickup.",
            [_binding("pickup", "Item pickup", "pickup"), _binding("item", "Item ID", "text", "supply"),
             _binding("amount", "Quantity", "number", 1)],
            [_rule("collect", "Add the item", "pickup.collected",
                   [dict(type="inventory.add", target="$item", value="$amount")], source="$pickup")],
            setup=[_setup("Place and bind a collectible pickup. Use the same item ID in the recipes that spend, trade, or equip it.")],
        ),
        _mechanic(
            "use-inventory-item", "Use an inventory item", group,
            "Consume an item at an interaction switch and show feedback when it is missing.",
            [_binding("switch", "Item use switch", "switch"), _binding("item", "Item ID", "text", "supply"),
             _binding("amount", "Quantity used", "number", 1),
             _binding("success", "Item used message", "text", "Item used."),
             _binding("denied", "Missing item message", "text", "You need an item to use here.")],
            [consume],
            setup=[_setup("Place a Switch for using the item. Give the player a way to obtain the required quantity, such as Pick up an inventory item with the same item ID.")],
        ),
        _mechanic(
            "pickup-currency", "Collect currency", group,
            "Credit a named currency in the inventory when its pickup is collected.",
            [_binding("pickup", "Currency pickup", "pickup"), _binding("currency", "Currency ID", "text", "coins"),
             _binding("amount", "Currency per pickup", "number", 5)],
            [_rule("credit", "Add to the balance", "pickup.collected",
                   [dict(type="inventory.add", target="$currency", value="$amount")], source="$pickup")],
            setup=[_setup("Place and bind a currency pickup. Use the same currency ID at counters that accept it.")],
        ),
        _mechanic(
            "equipment-display", "Toggle an equipped item", group,
            "Use a switch to show or hide a room sprite or rig while the player owns the item.",
            [_binding("switch", "Equipment switch", "switch"), _binding("item", "Owned item ID", "text", "lantern"),
             _binding("visual", "Equipment sprite or rig", "sprite")],
            [appearance, equip], variables=[_variable("equipped", "Item equipped", "bool", False)],
            setup=[_setup("Place a Switch and give the player a pickup or another way to obtain the owned item ID."),
                   _setup("Place the equipment sprite or rig in the scene and bind it as the visual to show when equipped.", "art")],
        ),
        _mechanic(
            "shop-purchase", "Buy from a shop counter", group,
            "Use a counter switch to exchange currency for an item when the player can afford the price.",
            [_binding("switch", "Counter switch", "switch"), _binding("payment", "Currency ID", "text", "coins"),
             _binding("cost", "Price", "number", 5), _binding("reward", "Item ID", "text", "supply"),
             _binding("quantity", "Item quantity", "number", 1),
             _binding("success", "Purchase message", "text", "Purchased."),
             _binding("denied", "Insufficient funds message", "text", "You need more coins.")],
            [deepcopy(spend)],
            setup=[_setup("Place a Switch at the counter. Give the player a currency source, such as Collect currency with the same currency ID and enough to cover the price.")],
        ),
        _mechanic(
            "item-trade", "Trade items", group,
            "Use a trade switch to exchange one stack of inventory items for another.",
            [_binding("switch", "Trade switch", "switch"), _binding("payment", "Give item ID", "text", "parts"),
             _binding("cost", "Quantity given", "number", 2), _binding("reward", "Receive item ID", "text", "tool"),
             _binding("quantity", "Quantity received", "number", 1),
             _binding("success", "Trade message", "text", "Trade complete."),
             _binding("denied", "Missing items message", "text", "Bring more items to make this trade.")],
            [spend],
            setup=[_setup("Place a Switch at the trading spot. Give the player a way to acquire the requested stack using the exact Give item ID.")],
        ),
    ]


def _progression_templates() -> list[Record]:
    group = "Progression"
    unlock = _rule("unlock", "Unlock the ability", "pickup.collected",
                   [dict(type="flag.set", target="unlocked"), _say("$message")], source="$pickup")
    advance = _rule("collect", "Complete the collection objective", "pickup.collected",
                    [dict(type="objective.complete", target="collect")], source="$pickup")
    advance["if"] = _condition("objective", "collect", "active")
    deliver = _rule("deliver", "Complete the delivery objective", "zone.entered",
                    [dict(type="objective.complete", target="deliver"), _say("$success")], source="$zone")
    deliver["if"] = _condition("objective", "deliver", "active")
    ending = _rule("ending", "Choose the ending on arrival", "zone.entered",
                   [dict(type="run.win", value="$goodEnding")], source="$zone")
    ending["if"] = {
        "op": "eq", "left": {"kind": "collected", "sources": ["$pickup"]},
        "right": {"kind": "literal", "value": 1},
    }
    ending["else"] = [dict(type="run.lose", value="$alternateEnding")]
    mobility = [
        _mechanic(
            f"unlock-{ability}", f"Unlock {ability}", group,
            f"Keep {ability} unavailable until the player collects the chosen pickup.",
            [_binding("pickup", "Ability pickup", "pickup"),
             _binding("message", "Unlock message", "text", message)],
            [_rule("unlock", f"Enable {ability}", "pickup.collected",
                   [dict(type="ability.enable", target=ability), _say("$message")], source="$pickup")],
            initial=dict(abilities={ability: False}),
            setup=[_setup(movement_setup + " "
                          "Place and bind the pickup that grants it.")],
        )
        for ability, message, movement_setup in (
            ("sprint", "Sprint unlocked. Hold Shift to sprint.",
             "Apply Sprint with a speed multiplier greater than 1."),
            ("dodge", "Dodge unlocked. Press Ctrl to dodge.",
             "Apply Dodge with a positive dodge speed."),
        )
    ]
    return [
        _mechanic(
            "dialogue-choice", "React to a dialogue choice", group,
            "Record the selection of an existing choice in a Story conversation.",
            [_binding("node", "Dialogue node ID", "text"), _binding("choice", "Choice ID", "text")],
            [_rule("record", "Remember the selected response", "choice.selected",
                   [dict(type="flag.set", target="chosen")], filters=dict(id="$choice", node="$node"))],
            variables=[_variable("chosen", "Choice selected", "bool", False)],
            setup=[_setup("Author a branching conversation in a Story project, attach it to a reachable interaction, and enter the exact node and choice IDs."),
                   _setup("Use the generated Choice selected variable in a rule condition if the choice should affect later gameplay.", "optional")],
        ),
        _mechanic(
            "ability-unlock", "Unlock an ability", group,
            "Show feedback and set a flag that can be used as a condition on an existing ability.",
            [_binding("pickup", "Ability pickup", "pickup"),
             _binding("message", "Unlock message", "text", "New ability unlocked.")],
            [unlock], variables=[_variable("unlocked", "Ability unlocked", "bool", False)],
            setup=[_setup("Place and bind the unlock pickup. Add the generated Ability unlocked variable as an If condition on the existing ability's rule.")],
        ),
        _mechanic(
            "checkpoint-feedback", "Checkpoint feedback", group,
            "Show a message when the chosen checkpoint is activated.",
            [_binding("checkpoint", "Checkpoint", "checkpoint"),
             _binding("message", "Checkpoint message", "text", "Checkpoint reached.")],
            [_rule("activate", "Confirm the checkpoint", "checkpoint.activated",
                   [_say("$message")], source="$checkpoint")],
            setup=[_setup("Place a Checkpoint along the player's route in a starter that supports checkpoints, then bind it.")],
        ),
        _mechanic(
            "objective-chain", "Objective chain", group,
            "Start a collection objective with the run. Finding the chosen item unlocks a delivery objective.",
            [_binding("pickup", "Objective item", "pickup"), _binding("zone", "Delivery zone", "zone"),
             _binding("next", "Delivery instruction", "text", "Item found. Bring it to the delivery area."),
             _binding("success", "Completion message", "text", "Delivery complete.")],
            [_rule("start", "Start the collection objective", "run.started",
                   [dict(type="objective.start", target="collect")]),
             _rule("restart", "Restore the first objective", "run.restarted",
                   [dict(type="objective.start", target="collect")]),
             advance,
             _rule("next", "Start delivery after collecting", "objective.completed",
                   [dict(type="objective.start", target="deliver"), _say("$next")],
                   filters=dict(objective="collect")),
             deliver],
            setup=[_setup("Place a collectible pickup and a separate delivery Zone. Make both reachable in the order the player is meant to visit them.")],
        ),
        _mechanic(
            "branching-endings", "Branching endings", group,
            "Choose a win or loss ending at the final zone according to whether a selected item was collected first.",
            [_binding("pickup", "Ending item", "pickup"), _binding("zone", "Final zone", "zone"),
             _binding("goodEnding", "Item collected ending", "text", "You reached safety with the item."),
             _binding("alternateEnding", "Item missing ending", "text", "You reached the exit without the item.")],
            [ending],
            setup=[_setup("Place the ending pickup before and outside the final Zone. Leave a path to the zone that lets the player reach the alternate ending.")],
        ),
    ] + mobility


def _loop_templates() -> list[Record]:
    group = "Game loops"
    countdown = _rule("begin", "Start the countdown", "room.entered",
                      [dict(type="flag.clear", target="expired"),
                       dict(type="timer.start", target="$timer", value="$ticks"),
                       dict(type="hud.timer", target="$timer", value="$timerLabel")])
    countdown.update(room="$room")
    rounds = _rule("first", "Start the first round", "room.entered",
                   [dict(type="variable.set", target="round", value=1),
                    dict(type="objective.start", target="$objective"),
                    dict(type="timer.start", target="$timer", value="$ticks"),
                    dict(type="hud.variable", target="round", value="$roundLabel"),
                    dict(type="hud.timer", target="$timer", value="$timerLabel")])
    rounds.update(room="$room")
    next_round = _rule("advance", "Advance to the next round", "timer.expired",
                       [dict(type="variable.add", target="round", value=1),
                        dict(type="timer.start", target="$timer", value="$ticks")],
                       filters=dict(timer="$timer"))
    next_round["if"] = _condition("variable", "round", "$rounds", "lt")
    next_round["else"] = [dict(type="objective.complete", target="$objective"), _say("$message")]
    defeat = _rule("lose", "End the run after defeat", "player.defeated", [dict(type="run.lose", value="$message")])
    defeat.update(room="$room")
    combo_actions: list[Record] = [dict(type="variable.add", target="score", value="$points"),
                                    dict(type="variable.add", target="streak", value=1),
                                    dict(type="timer.start", target="$timer", value="$ticks")]
    combo = _rule("score", "Award pickup points and a streak bonus", "pickup.collected",
                  [*combo_actions, dict(type="variable.add", target="score", value="$bonus")], sources="$pickups")
    combo["if"] = _condition("variable", "streak", 0, "gt")
    combo["else"] = deepcopy(combo_actions)
    score_hud = [dict(type="hud.variable", target="score", value="$scoreLabel"),
                 dict(type="hud.variable", target="streak", value="$streakLabel")]
    return [
        _mechanic(
            "pickup-score", "Score for collecting items", group,
            "Award points for each unique pickup and show the current score during play.",
            [_binding("pickups", "Scoring pickups", "objects", object_kind="pickup"),
             _binding("amount", "Points per item", "number", 10), _binding("scoreLabel", "HUD label", "text", "Score")],
            [_rule("display", "Show the score", "game.ready",
                   [dict(type="hud.variable", target="score", value="$scoreLabel")]),
             _rule("restore-display", "Restore the score display on restart", "run.restarted",
                   [dict(type="hud.variable", target="score", value="$scoreLabel")]),
             _rule("score", "Award points", "pickup.collected",
                   [dict(type="variable.add", target="score", value="$amount")], sources="$pickups")],
            variables=[_variable("score", "Score", "int", 0)],
            setup=[_setup("Place and bind the pickups that should award points. Other pickups can remain on the route without scoring.")],
        ),
        _mechanic(
            "combo-score", "Combo scoring", group,
            "Award base points for each pickup and bonus points for every pickup before the streak timer expires.",
            [_binding("pickups", "Combo pickups", "objects", object_kind="pickup"),
             _binding("points", "Base points per pickup", "number", 10),
             _binding("bonus", "Streak bonus per pickup", "number", 5),
             _binding("ticks", "Combo window in ticks", "number", 128),
             _binding("scoreLabel", "Score HUD label", "text", "Score"),
             _binding("streakLabel", "Streak HUD label", "text", "Streak")],
            [_rule("hud", "Show the score and streak", "game.ready", score_hud),
             _rule("restart-hud", "Restore the displays on restart", "run.restarted", deepcopy(score_hud)),
             combo,
             _rule("expire", "Reset the streak when the timer expires", "timer.expired",
                   [dict(type="variable.set", target="streak", value=0)], filters=dict(timer="$timer"))],
            variables=[_variable("score", "Score", "int", 0), _variable("streak", "Streak", "int", 0)],
            setup=[_setup("Bind at least two pickups the player can reach within the combo window. At the standard simulation rate, 64 ticks is one second.")],
        ),
        _mechanic(
            "countdown", "Room countdown", group,
            "Show a live timer on entry and mark it expired when the time runs out.",
            [_binding("room", "Countdown room", "room"), _binding("ticks", "Duration in ticks", "number", 640),
             _binding("timerLabel", "HUD label", "text", "Time"),
             _binding("message", "Time expired message", "text", "Time is up.")],
            [countdown, _rule("expire", "Finish the countdown", "timer.expired",
                              [dict(type="flag.set", target="expired"), _say("$message")],
                              filters=dict(timer="$timer"))],
            variables=[_variable("expired", "Countdown expired", "bool", False)],
            setup=[_setup("Enter the selected room to start the countdown.", "controls")],
        ),
        _mechanic(
            "timed-rounds", "Timed rounds", group,
            "Show the round and time remaining, then complete an objective after the final round.",
            [_binding("room", "Round room", "room"), _binding("rounds", "Number of rounds", "number", 3),
             _binding("ticks", "Ticks per round", "number", 640),
             _binding("roundLabel", "Round HUD label", "text", "Round"),
             _binding("timerLabel", "Timer HUD label", "text", "Round time"),
             _binding("message", "Final round message", "text", "All rounds complete.")],
            [rounds, next_round], variables=[_variable("round", "Current round", "int", 0)],
            setup=[_setup("Enter the selected room and let the timer advance through the configured rounds.", "controls")],
        ),
        _mechanic(
            "run-win", "Win on entering an area", group,
            "End the run with a win when the player enters the chosen goal zone.",
            [_binding("zone", "Goal zone", "zone"), _binding("message", "Win message", "text", "You won.")],
            [_rule("win", "Win at the goal", "zone.entered", [dict(type="run.win", value="$message")], source="$zone")],
            setup=[_setup("Place a Zone where the player should finish the run and bind it as the goal.")],
        ),
        _mechanic(
            "run-lose", "Lose on player defeat", group,
            "End the run when the player is defeated in the selected room.",
            [_binding("room", "Defeat room", "room"),
             _binding("message", "Loss message", "text", "The run ended.")],
            [defeat],
            setup=[_setup("Choose a room with a defeat condition, such as a lethal hazard or enemies that can defeat the player.")],
        ),
        _mechanic(
            "restart-run", "Restart on input", group,
            "Restart the game when the configured Restart control is pressed.",
            [],
            [_rule("restart", "Restart the run", "input.pressed", [dict(type="run.restart")],
                   filters=dict(action="restart"))],
            setup=[_setup("Press the project's Restart control in playtest.", "controls")],
        ),
        _mechanic(
            "run-outcome", "Win and loss feedback", group,
            "Remember the outcome and show feedback when the game reports a win or loss.",
            [_binding("win", "Win message", "text", "You won."),
             _binding("loss", "Loss message", "text", "The run ended.")],
            [_rule("win", "Record the win", "run.won",
                   [dict(type="variable.set", target="outcome", value="won"), _say("$win")]),
             _rule("lose", "Record the loss", "run.lost",
                   [dict(type="variable.set", target="outcome", value="lost"), _say("$loss")]),
             _rule("reset", "Clear the previous outcome", "run.restarted",
                   [dict(type="variable.set", target="outcome", value="")])],
            variables=[_variable("outcome", "Run outcome", "string", "")],
            setup=[_setup("Use a game that reports wins or losses, or add Win on entering an area or Lose on player defeat to produce an outcome.")],
        ),
        _mechanic(
            "restart-feedback", "Restart feedback", group,
            "Show a message when the game restarts the current run.",
            [_binding("message", "Restart message", "text", "New run started.")],
            [_rule("restart", "Confirm the restart", "run.restarted", [_say("$message")])],
            setup=[_setup("Restart the run in playtest to see the message.", "controls")],
        ),
    ]


def instantiate_template(template: Record | str, bindings: Record, prefix: str) -> Record:
    """Resolve template inputs and allocate independent rule, group, variable, timer and test IDs."""
    if isinstance(template, str):
        template = next((t for t in rule_templates() if t["id"] == template), {})
    if not template or not isinstance(prefix, str) or not prefix.strip():
        raise ValueError("Choose a template and an instance ID.")
    values: Record = {f"${k}": v for k, v in bindings.items()}
    object_kinds = {"door", "object", "switch", "hazard", "zone", "pickup", "checkpoint", "sprite", "rig", "prop"}
    for inp in template.get("bindings", []):
        key, kind = inp["id"], inp["kind"]
        v = bindings.get(key, inp.get("defaultValue"))
        if kind == "objects":
            if not isinstance(v, list) or not v or not all(isinstance(obj, str) and "/" in obj for obj in v):
                raise ValueError(f"Choose qualified object IDs for {key}.")
        elif kind == "number":
            if type(v) is not int or v < 1:
                raise ValueError(f"Choose a positive whole number for {key}.")
        elif (
            not isinstance(v, str)
            or not v.strip()
            or (kind in object_kinds and "/" not in v)
        ):
            raise ValueError(f"Supply {inp.get('label', key)}.")
        values["$" + key] = v
        if kind in object_kinds:
            values.setdefault("$" + key + "Room", v.split("/", 1)[0])
    distinct = [values["$" + key] for key in template.get("distinctBindings", ())]
    if any(value in distinct[:index] for index, value in enumerate(distinct)):
        raise ValueError("Choose a different object for each switch.")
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
            family, _, operation = str(result.get("type", "")).partition(".")
            action_scope = operation if family == "hud" else "variable" if family == "flag" else family
            action_ids = scoped.get(action_scope, {})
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
