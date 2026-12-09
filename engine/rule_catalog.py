"""The data contract shared by native event producers, Studio and rule scenarios."""

from collections.abc import Iterable, Mapping
from copy import deepcopy
from typing import Any
from .rule_genre_semantics import GENRE_BOUNDARIES
from .rule_semantics import CORE_BOUNDARIES
from .starters import SIDEVIEW_ADVENTURE_STARTERS, STORY_STARTERS


Record = dict[str, Any]
_EVENTS: dict[str, Record] = {}
_ACTION_ROWS: list[Record] = []
VALUE_TYPES = ("bool", "int", "number", "string", "object")
MOVEMENT_ABILITIES = ("sprint", "dodge")


def _events(
    family: str,
    producer: str,
    phase: str,
    ids: str,
    fields: str = "",
    *,
    capability: str = "",
    platformer: bool = False,
    aliases: str = "",
) -> None:
    payload = dict(field.split(":") for field in fields.split())
    examples: Record = {
        "string": "sample",
        "object": "dispatch/target",
        "number": 3.0,
        "int": 3,
        "bool": True,
        "scalar": 3,
    }
    for event in ids.split():
        if event in _EVENTS:
            raise ValueError(f"Duplicate event {event}")
        label = event.replace(".", " ").replace("_", " ").capitalize()
        _EVENTS[event] = {
            "id": event,
            "label": label,
            "family": family,
            "producer": producer,
            "phase": phase,
            "capability": capability,
            "platformer": platformer,
            "core": not capability,
            "aliases": [name.strip() for name in aliases.split(",") if name.strip()],
            "payload": dict(payload),
            "required": list(payload) if capability else [],
            "participants": {"room": "Room ID", "source": "Room-qualified object ID where applicable"},
            "description": f"{producer} publishes this event when {label.lower()} occurs during {phase}.",
            "example": {
                "event": event,
                "room": "dispatch",
                "source": "dispatch/target",
                "data": {key: examples[kind] for key, kind in payload.items()},
            },
            "negative": f"Observing the existing state again without {label.lower()} leaves this rule idle.",
        }


_events(
    "Game and simulation",
    "Game session",
    "session boundary",
    "game.ready run.started run.resumed run.restarted run.won run.lost",
    "reason:string",
)
_events(
    "Game and simulation",
    "Simulation clock",
    "simulation boundary",
    "game.paused game.resumed",
    "reason:string",
)
_events(
    "Game and simulation", "Simulation clock", "fixed tick", "simulation.tick interval.elapsed", "tick:int"
)
_events(
    "Rooms and travel",
    "Room session",
    "room transition",
    "room.entered room.exited room.revisited travel.requested travel.blocked travel.completed arrival.reached",
    "target:string reason:string",
)
_events(
    "Input and focus",
    "Named controls",
    "input sampling",
    "input.pressed input.released input.canceled",
    "action:string",
    aliases="key,button,gamepad",
)
_events(
    "Input and focus",
    "Named controls",
    "input sampling",
    "axis.crossed",
    "axis:string previous:number value:number threshold:number direction:string",
)
_events(
    "Input and focus",
    "Pointer hit test",
    "input sampling",
    "pointer.pressed pointer.released pointer.clicked",
    "x:number y:number button:string target:object",
)
_events(
    "Input and focus",
    "Named controls",
    "input sampling",
    "input.context_changed device.changed",
    "previous:string value:string",
)
_events(
    "Input and focus",
    "Named controls",
    "input sampling",
    "controller.connected controller.disconnected window.focus_gained window.focus_lost",
)
_events(
    "Objects and world",
    "World objects",
    "world update",
    "object.spawned object.despawned object.enabled object.disabled object.shown object.hidden",
    "reason:string",
)
_events("Objects and world", "World objects", "world update", "tag.added tag.removed", "tag:string")
_events(
    "Objects and world",
    "World objects",
    "world update",
    "object.teleported map.entered map.exited tile.entered",
    "x:number y:number",
)
_events(
    "Objects and world", "Tile layer", "world update", "tile.replaced", "x:int y:int previous:int value:int"
)
_events(
    "Movement", "Character controller", "resolved motion", "movement.started movement.stopped", "speed:number"
)
_events(
    "Movement", "Character controller", "resolved motion", "facing.changed", "previous:string value:string"
)
_events(
    "Movement",
    "Character controller",
    "resolved motion",
    "speed.crossed",
    "previous:number value:number threshold:number direction:string",
)
_events(
    "Movement",
    "Platformer controller",
    "resolved motion",
    "jump.launched jump.apex falling.started movement.landed ground.left wall.hit ceiling.hit movement.bounced "
    "support.changed platform.boarded platform.left platform.endpoint",
    "target:object reason:string",
    platformer=True,
)
_events(
    "Collision, zones and proximity",
    "Character contacts",
    "resolved motion",
    "contact.began contact.ended impact.occurred",
    "target:object normalX:number normalY:number",
    aliases="collision,touch,hit",
)
_events(
    "Collision, zones and proximity",
    "Zone sensor",
    "resolved motion",
    "zone.entered zone.exited zone.crossed",
    "actor:object",
    aliases="touch,overlap,walk into,trigger",
)
_events(
    "Collision, zones and proximity",
    "Attached trigger",
    "resolved motion",
    "trigger.entered trigger.exited",
    "actor:object",
    aliases="sensor,overlap,walk behind,trigger collider",
)
_events(
    "Collision, zones and proximity",
    "Proximity sensor",
    "resolved motion",
    "proximity.entered proximity.exited",
    "target:object distance:number",
)
_events(
    "Collision, zones and proximity",
    "Interaction focus",
    "interaction sampling",
    "target.gained target.changed target.lost",
    "target:object previous:string",
)
_events(
    "Interaction and mechanisms",
    "Interaction controller",
    "interaction resolution",
    "interaction.attempted interaction.accepted interaction.denied interaction.canceled",
    "actor:object target:object reason:string",
    aliases="use,interact,activate",
)
_events(
    "Interaction and mechanisms",
    "Mechanism state",
    "state committed",
    "switch.on switch.off plate.pressed plate.released door.locked door.unlocked door.traversed "
    "hazard.activated hazard.deactivated hazard.triggered",
    "actor:object target:object",
)
_events(
    "Interaction and mechanisms",
    "Pushable props",
    "resolved motion",
    "object.pulled",
    "actor:object",
    aliases="crate,grab,drag",
)
_events(
    "Pickups and inventory",
    "Collection ledger",
    "pickup committed",
    "pickup.collected collection.completed",
    "item:string amount:int",
    aliases="chime,sample,parcel,collect",
)
_events(
    "Pickups and inventory",
    "Inventory",
    "inventory committed",
    "inventory.added inventory.removed inventory.used inventory.denied inventory.changed",
    "item:string previous:int value:int amount:int reason:string",
)
_events(
    "Pickups and inventory",
    "Inventory",
    "inventory committed",
    "inventory.crossed",
    "item:string previous:int value:int threshold:number direction:string",
)
_events(
    "Player and progression",
    "Player lifecycle",
    "gameplay resolution",
    "player.defeated player.respawned enemy.defeated checkpoint.activated checkpoint.restored goal.reached",
    "reason:string target:object",
)
_events("Player and progression", "Score", "state committed", "score.changed", "previous:int value:int")
_events(
    "Player and progression",
    "Objective tracker",
    "state committed",
    "objective.started objective.advanced objective.completed objective.failed objective.reset",
    "objective:string previous:string value:string progress:int",
)
_events(
    "State and time",
    "Variable store",
    "state committed",
    "variable.changed flag.set flag.cleared",
    "key:string previous:scalar value:scalar",
)
_events(
    "State and time",
    "Variable store",
    "state committed",
    "value.crossed",
    "key:string previous:number value:number threshold:number direction:string",
)
_events(
    "State and time",
    "Simulation timers",
    "fixed tick",
    "timer.started timer.paused timer.resumed timer.canceled timer.expired timer.repeated cooldown.ready",
    "timer:string ticks:int",
)
_events(
    "Animation, sound and camera",
    "Sprite clip",
    "animation advance",
    "clip.started clip.paused clip.resumed clip.interrupted clip.looped clip.finished frame.reached marker.reached",
    "clip:string frame:int marker:string",
    aliases="animation,sprite",
)
_events(
    "Animation, sound and camera",
    "Logical audio clock",
    "logical playback",
    "sound.started sound.stopped sound.finished",
    "cue:string",
)
_events(
    "Animation, sound and camera",
    "Camera bounds",
    "camera update",
    "camera.target_changed camera.entered camera.exited",
    "target:object",
    aliases="visible,viewport,screen",
)
_events("HUD, menus and saves", "HUD", "presentation state", "message.shown message.dismissed", "text:string")
_events(
    "HUD, menus and saves",
    "Menu controls",
    "UI dispatch",
    "menu.opened menu.closed ui.focus_changed button.activated selection.changed selection.confirmed setting.changed",
    "target:string previous:scalar value:scalar",
)
_events(
    "HUD, menus and saves",
    "Save slots",
    "storage result",
    "save.completed save.failed load.completed load.failed",
    "slot:string reason:string",
)


def _genre(family: str, capability: str, ids: str, fields: str) -> None:
    _events(family, family + " provider", "provider commit", ids, fields, capability=capability)


_genre(
    "Health, combat and abilities",
    "combat",
    "battle.started battle.won battle.lost",
    "id:string result:string",
)
_genre(
    "Health, combat and abilities",
    "combat",
    "attack.started attack.hit attack.missed attack.interrupted "
    "attack.recovered damage.attempted damage.dealt damage.received damage.blocked damage.parried healing.received "
    "health.crossed shield.crossed actor.downed actor.defeated actor.revived",
    "target:object amount:number",
)
_genre(
    "Health, combat and abilities",
    "combat",
    "status.applied status.stacked status.refreshed status.expired "
    "status.removed ability.cast_started ability.cast_completed ability.cast_failed ability.cast_canceled",
    "target:object effect:string",
)
_genre(
    "Weapons and projectiles",
    "weapons",
    "weapon.equipped weapon.unequipped weapon.fired weapon.dry_fired "
    "reload.started reload.completed reload.interrupted ammunition.changed",
    "weapon:string amount:int",
)
_genre(
    "Weapons and projectiles",
    "weapons",
    "projectile.spawned projectile.hit projectile.pierced projectile.ricocheted projectile.expired",
    "projectile:object",
)
_genre(
    "AI, navigation and stealth",
    "navigation",
    "ai.target_acquired ai.target_changed ai.target_lost ai.heard_noise "
    "sight.gained sight.lost suspicion.crossed alert.changed behavior.changed patrol.reached path.found path.blocked "
    "path.failed destination.reached actor.stuck actor.recovered",
    "actor:object",
)
_genre(
    "Traversal and physics",
    "traversal",
    "dash.started dash.ended climb.started climb.ended swim.started swim.ended "
    "glide.started glide.ended ladder.mounted ladder.dismounted grapple.attached grapple.released body.slept body.woke "
    "object.pushed object.carried object.dropped object.thrown object.broken object.crushed",
    "actor:object",
)
_genre(
    "Adventure, dialogue and quests",
    "adventure",
    "item.examined item.combined conversation.started conversation.ended "
    "dialogue.shown dialogue.advanced choice.offered choice.selected quest.accepted quest.advanced quest.completed "
    "quest.failed quest.abandoned quest.rewarded cutscene.started cutscene.skipped cutscene.finished",
    "id:string",
)
_genre(
    "Puzzles and board games",
    "puzzle",
    "piece.selected piece.placed piece.moved piece.rotated piece.matched piece.removed "
    "move.rejected sequence.advanced sequence.broken sequence.completed puzzle.solved puzzle.reset moves.exhausted",
    "id:string",
)
_genre(
    "Turns, cards and tactics",
    "tactics",
    "round.started round.ended turn.started turn.ended phase.started phase.ended "
    "action_points.changed action_points.exhausted card.drawn card.played card.discarded card.exhausted deck.shuffled "
    "deck.depleted unit.selected unit.moved unit.committed",
    "id:string",
)
_genre(
    "Encounters, waves and defense",
    "encounters",
    "encounter.triggered encounter.cleared encounter.failed "
    "wave.started wave.cleared spawn_group.exhausted enemy.reached_exit base.health_changed boss.phase_changed "
    "reward.offered reward.claimed",
    "id:string",
)
_genre(
    "Economy, crafting and building",
    "economy",
    "currency.changed purchase.requested purchase.completed purchase.denied "
    "sale.requested sale.completed sale.denied recipe.discovered crafting.started crafting.completed crafting.failed "
    "crafting.canceled building.placed building.upgraded building.damaged building.repaired building.removed",
    "id:string",
)
_genre(
    "Farming, survival and world simulation",
    "survival",
    "resource.gathered resource.depleted crop.planted crop.watered "
    "crop.matured crop.harvested day.changed season.changed weather.changed hunger.crossed stamina.crossed "
    "temperature.crossed area.discovered",
    "id:string",
)
_genre(
    "Racing, sports and rhythm",
    "competition",
    "countdown.started countdown.finished lap.completed sector.completed "
    "wrong_way.entered wrong_way.cleared finish.crossed possession.changed sports.goal_scored beat.reached bar.reached "
    "note.hit note.held note.released note.missed combo.changed",
    "id:string",
)

_DETAILS = {
    "pickup.collected": (
        "A distinct room-qualified pickup has been committed to the run ledger.",
        "Touching that pickup again or restoring it from a checkpoint does not collect it.",
    ),
    "jump.launched": (
        "The controller accepted a jump and launched the actor upward.",
        "Pressing Jump in midair after the coyote window does not launch a jump.",
    ),
    "zone.entered": (
        "The actor's resolved position went from outside to inside the sensor bounds.",
        "Standing inside the zone for another tick does not enter again.",
    ),
    "zone.crossed": (
        "The swept player crossed a zone within one fixed tick with both endpoints outside.",
        "Passing alongside the zone without intersecting its bounds does not cross it.",
    ),
    "trigger.entered": (
        "The player's collision body first overlaps an attached trigger on the source object, including at spawn.",
        "Moving between overlapping triggers on the same object keeps the player inside.",
    ),
    "trigger.exited": (
        "The player's collision body leaves the last overlapping trigger on the source object.",
        "Leaving one shape while touching another trigger on the same object keeps the player inside.",
    ),
    "interaction.denied": (
        "An interaction was attempted on a target and refused; reason identifies the gate.",
        "Looking at a locked door without interacting does not produce a denial.",
    ),
    "object.pulled": (
        "The player moves a grabbed prop while retreating.",
        "A held prop that is blocked by a wall or stays still registers no pull.",
    ),
    "room.revisited": (
        "A room was entered after a previous visit in this run.",
        "The first entry and hydrating a saved room do not count as a revisit.",
    ),
    "simulation.tick": (
        "A fixed simulation step advanced once.",
        "Rendering another frame while paused does not advance time.",
    ),
    "interval.elapsed": (
        "The fixed tick number is a multiple of the rule's positive interval in ticks.",
        "Paused wall-clock time does not count toward an interval.",
    ),
    "value.crossed": (
        "A numeric state change crossed the configured boundary in either direction.",
        "A value that stays on the same side or is written unchanged does not cross.",
    ),
    "sound.finished": (
        "A finite sound cue reached its declared length on the game clock.",
        "Stopping a cue early emits Sound stopped, even if the device buffer drains later.",
    ),
}

for _id, (_desc, _negative) in {**_DETAILS, **CORE_BOUNDARIES, **GENRE_BOUNDARIES}.items():
    _EVENTS[_id].update(description=_desc, negative=_negative)


def _context(ids: Iterable[str], fields: Mapping[str, tuple[str, Any]]) -> None:
    """Optional producer context remains available to the editor as typed filters."""
    for key in ids:
        row = _EVENTS[key]
        for field, (kind, example) in fields.items():
            row["payload"][field] = kind
            row["example"]["data"][field] = example


_context(("pickup.collected", "enemy.defeated"), {"actor": ("object", "dispatch/player")})
_context(("weapon.fired",), {
    "hit": ("string", "signal-target"), "result": ("string", "target"),
    "x": ("number", 320), "y": ("number", 200),
})
_context(("switch.on", "switch.off"), {"value": ("bool", True)})
_context(("travel.completed",), {"previous": ("string", "sorting")})
_context(("collection.completed",), {"set": ("string", '["dispatch/key", "sorting/gem"]')})
_context(
    ("object.shown", "object.hidden", "object.enabled", "object.disabled"),
    {"target": ("object", "dispatch/lamp")},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.endswith(".crossed") and e != "finish.crossed"),
    {
        "previous": ("number", 51),
        "value": ("number", 48),
        "threshold": ("number", 50),
        "direction": ("string", "down"),
    },
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("attack.", "damage."))),
    {"attack": ("string", "shield-bash"), "sourceActor": ("object", "dispatch/guard")},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith("status.")), {"stacks": ("int", 2), "duration": ("int", 60)}
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith("projectile.")), {"owner": ("object", "dispatch/archer")}
)
_context(
    ("projectile.hit", "projectile.pierced", "projectile.ricocheted"),
    {"target": ("object", "dispatch/crate")},
)
_context(
    ("ai.target_acquired", "ai.target_changed", "ai.target_lost", "sight.gained", "sight.lost"),
    {"target": ("object", "dispatch/courier")},
)
_context(("suspicion.crossed",), {
    "previous": ("number", 40), "value": ("number", 60),
    "threshold": ("number", 50), "direction": ("string", "up"),
})
_context(
    ("path.found", "path.blocked", "path.failed", "destination.reached"),
    {"destination": ("string", "east-exit")},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("quest.", "conversation.", "dialogue.", "choice."))),
    {"node": ("string", "meet-the-foreman")},
)
_context((e for e in GENRE_BOUNDARIES if e.startswith("piece.")), {"x": ("int", 2), "y": ("int", 5)})
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("turn.", "phase.", "round."))),
    {"round": ("int", 3), "player": ("string", "blue")},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("encounter.", "wave.", "spawn_group."))),
    {"group": ("string", "east-gate"), "wave": ("int", 2)},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("purchase.", "sale."))),
    {
        "item": ("string", "rope"),
        "quantity": ("int", 2),
        "price": ("number", 12),
        "currency": ("string", "coins"),
    },
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("crafting.", "building."))),
    {"recipe": ("string", "workbench"), "actor": ("object", "dispatch/builder")},
)
_context(
    (
        "day.changed",
        "season.changed",
        "weather.changed",
        "possession.changed",
        "behavior.changed",
        "alert.changed",
    ),
    {"previous": ("scalar", "previous"), "value": ("scalar", "next")},
)
_context(
    (e for e in GENRE_BOUNDARIES if e.startswith(("beat.", "bar.", "note."))),
    {"beat": ("number", 8.5), "track": ("string", "melody")},
)
_context(
    (
        e
        for e in GENRE_BOUNDARIES
        if e.endswith((".denied", ".failed", ".canceled", ".interrupted", ".rejected"))
    ),
    {"reason": ("string", "unavailable")},
)


_NATIVE_ROOM_EVENTS = {
    "object.carried", "object.dropped", "object.thrown", "object.broken",
    "ai.target_acquired", "ai.target_lost", "ai.heard_noise", "sight.gained", "sight.lost",
    "suspicion.crossed", "behavior.changed",
    "ladder.mounted", "ladder.dismounted", "grapple.attached", "grapple.released",
}
_NEW_ROOM_EVENTS: set[str] = set()


def _room_events(family: str, producer: str, ids: str, fields: str = "") -> None:
    _events(family, producer, "resolved motion", ids, fields)
    for event in ids.split():
        _EVENTS[event]["required"] = list(_EVENTS[event]["payload"])
    _NEW_ROOM_EVENTS.update(ids.split())
    _NATIVE_ROOM_EVENTS.update(ids.split())


_room_events("Object handling", "Room objects", "object.caught bounce.activated", "actor:object")
_room_events("Object handling", "Room objects", "object.stacked socket.filled socket.emptied", "actor:object target:object")
_room_events("Traversal and physics", "Room surfaces", "surface.entered surface.exited", "actor:object kind:string")
_room_events("AI, navigation and stealth", "Room perception", "ai.help_called escort.completed", "actor:object target:object")
_room_events("Interaction and mechanisms", "Interaction stations", "mechanic.completed", "actor:object seconds:number")
_room_events("Interaction and mechanisms", "Interaction stations", "mechanic.charged", "actor:object charge:number seconds:number")
_room_events("Interaction and mechanisms", "Interaction stations", "mechanic.timed", "actor:object success:bool")
_room_events("Building and economy", "Room crafting", "mechanic.gathered mechanic.crafted mechanic.loot", "actor:object item:string amount:int")
_room_events("Building and economy", "Room crafting", "mechanic.built", "actor:object")
_room_events("Building and economy", "Room crafting", "mechanic.denied", "actor:object reason:string")
_room_events("Health, combat and abilities", "Player resources", "power_up.collected", "actor:object")
_room_events("Challenges", "Room race", "race.started", "actor:object")
_room_events("Challenges", "Room race", "race.split race.lap_completed race.completed", "actor:object lap:int elapsed:number seconds:number")
_room_events("Movement and travel", "Waypoint routes", "route.arrived", "actor:object waypoint:int")
_room_events("Movement and travel", "Waypoint routes", "route.departed route.branched", "actor:object waypoint:int destination:int")
_room_events("Movement and travel", "Waypoint routes", "vehicle.boarded vehicle.exited camera.rail_entered camera.rail_exited", "actor:object")
_room_events("Traversal and physics", "Traversal zones",
    "ledge.grabbed ledge.mantled ledge.released wall.slide_started wall.slide_ended wall.jumped zipline.mounted zipline.dismounted",
    "actor:object")
_room_events("Puzzles and board games", "Room puzzles",
    "puzzle.switch_changed puzzle.power_changed puzzle.light_changed puzzle.arrived", "actor:object active:bool")
_room_events("Puzzles and board games", "Room puzzles", "puzzle.spring_activated", "actor:object")
_room_events("Puzzles and board games", "Tactical board",
    "tactics.turn_started tactics.turn_ended tactics.round_started tactics.round_ended "
    "tactics.unit_moved tactics.unit_committed tactics.points_changed tactics.points_exhausted",
    "actor:object unit:string side:string round:int points:int")
_room_events("Health, combat and abilities", "Room guard", "guard.broken", "target:object amount:number")
_room_events("World simulation", "Game clock", "world.day_changed", "actor:object day:int")
_room_events("World simulation", "Game clock", "world.weather_changed", "actor:object previous:string value:string")
_room_events("World simulation", "Game clock", "world.schedule_changed", "actor:object target:object present:bool")
_room_events("World simulation", "Game clock", "world.restocked", "actor:object target:object")
_room_events("Building and economy", "Inventory stations",
    "economy.traded economy.storage_changed economy.production_started economy.produced", "actor:object item:string amount:int")
_room_events("Local multiplayer", "Local co-op", "coop.joined coop.left coop.downed coop.revived", "actor:object target:object")


def _actions(ids: str, target: str = "", value: str = "", description: str = "") -> None:
    for name in ids.split():
        label = name.replace(".", " ").title()
        _ACTION_ROWS.append(
            dict(id=name, label=label, target=target, value=value, description=description or label)
        )


_actions("variable.set", "variable", "scalar")
_actions("variable.add", "variable", "number")
_actions("flag.set flag.clear", "variable")
_actions("inventory.add inventory.remove inventory.use", "item", "int")
_actions("door.lock door.unlock", "door")
_actions("object.enable object.disable object.show object.hide", "object")
_actions("switch.on switch.off", "switch")
_actions("objective.start objective.complete objective.fail objective.reset", "objective")
_actions("objective.advance", "objective", "int")
_actions("timer.start", "timer", "int", "Start a timer for a positive number of fixed ticks.")
_actions("timer.cancel timer.pause timer.resume", "timer")
_actions("message.show", "", "string")
_actions("message.dismiss")
_actions("hud.variable", "variable", "string", "Show a live project or room variable in the HUD.")
_actions("hud.timer", "timer", "string", "Show a named timer in the room HUD.")
_actions("run.win run.lose", "", "string", "End the current run and show a result message.")
_actions("run.restart", "", "", "Start the current game over at its initial room.")
_actions("ability.enable ability.disable", "ability", "", "Enable or disable the player's sprint or dodge.")
_actions("player.heal player.restore_stamina player.restore_shield", "", "number")
_actions("player.effect", "effect", "", "Apply a named status effect with its authored duration.")
_actions("clip.play", "sprite", "string")
_ACTION_ROWS.append(dict(id="sequence.play", label="Play sequence", target="sequence", value="",
                         description="Start a cutscene in the current room when the player is free."))
_ACTION_ROWS.append(dict(id="sprite.fade", label="Fade to opacity", target="sprite", value="number",
                         description="Fade the sprite from its current opacity over the chosen duration."))
_actions("sound.play sound.stop", "sound")
_actions("light.set", "light", "number", "Fade a room light to the given intensity. Use room/light as the target.")
_actions("weather.rain", "room", "number", "Fade rain to the given density in the target room.")
_actions("wind.gust", "room", "number", "Send a short gust through the target room.")
_actions("prop.shake", "sprite", "number", "Shake the sprite artwork by the given angle.")
_actions("event.emit", "event")
_actions("custom.call", "hook")


def action_catalog(hooks: Iterable[Mapping[str, Any]] = (), *, starter: str = "") -> list[Record]:
    """Action arguments are typed picker inputs; named hook signatures live in the project."""
    return deepcopy([
        row for row in _ACTION_ROWS
        if (starter in STORY_STARTERS or row["id"] not in ("light.set", "weather.rain", "wind.gust", "prop.shake"))
        and (row["id"] != "sequence.play" or starter in SIDEVIEW_ADVENTURE_STARTERS)
        and (not row["id"].startswith(("run.", "ability.", "hud.", "player.", "sprite."))
             or starter in ("bellhop", "depot", "empty-2d", "sideview", "sideview-action"))
    ])


def catalog(
    starter: str = "depot",
    capabilities: Iterable[str] = (),
    hooks: Iterable[Mapping[str, Any]] = (),
    *,
    persistence: str = "session",
) -> list[Record]:
    capabilities = set(capabilities)
    if starter in STORY_STARTERS:
        capabilities.update(("combat", "weapons"))
    exploration = starter in ("bellhop", "depot", "empty-2d") or starter in SIDEVIEW_ADVENTURE_STARTERS
    records = []
    for event, row in _EVENTS.items():
        reason = ""
        if (row["platformer"] and starter != "bellhop" and starter not in STORY_STARTERS) or (
            event == "enemy.defeated" and starter != "bellhop" and "combat" not in capabilities
        ):
            reason = "Requires the platformer starter."
        elif (
            event.startswith(("save.", "load.")) or event in ("checkpoint.restored", "run.resumed")
        ) and persistence != "checkpoint":
            reason = "Requires checkpoint persistence."
        elif event == "object.pulled" and not exploration:
            reason = "Requires an exploration room with pushable props."
        elif (event in _NEW_ROOM_EVENTS or event in ("trigger.entered", "trigger.exited")) and not exploration:
            reason = "Requires an exploration room."
        elif row["capability"] and row["capability"] not in capabilities and not (
            starter in STORY_STARTERS and event.startswith(("conversation.", "dialogue.", "choice.", "cutscene."))
        ) and not (exploration and (event == "object.pushed" or event in _NATIVE_ROOM_EVENTS)):
            reason = f"Requires the {row['capability']} provider."
        details = dict(family="Interaction and mechanisms", producer="Pushable props", phase="resolved motion",
                       capability="") if event == "object.pushed" and exploration else {}
        if exploration and event in _NATIVE_ROOM_EVENTS and event not in _NEW_ROOM_EVENTS:
            producer = ("Room objects" if event.startswith("object.") else "Traversal zones"
                        if event.startswith(("grapple.","ladder.")) else "Room perception")
            details.update(producer=producer, capability="")
        records.append(dict(deepcopy(row), **details, available=not reason, unavailableReason=reason))
    for hook in hooks:
        if isinstance(hook, Mapping) and hook.get("kind") == "event" and isinstance(hook.get("id"), str):
            payload = hook.get("payload", {})
            if not isinstance(payload, dict):
                continue
            records.append(
                dict(
                    id=hook["id"],
                    label=hook.get("name", hook["id"]),
                    family="Custom",
                    producer="Game hook",
                    phase="provider commit",
                    capability="custom",
                    available=True,
                    core=False,
                    aliases=[],
                    description=hook.get("description", "Published by the registered game hook."),
                    payload=dict(payload),
                    required=list(payload),
                    participants={"source": "Game-defined source"},
                    example={"event": hook["id"]},
                    negative="The provider did not publish the event.",
                )
            )
    return records
