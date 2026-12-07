"""Exercise native rule producers, the portable catalog, scenarios, and restore boundaries."""

from copy import deepcopy
import unittest
from typing import Any

from engine.character2d import PlatformMotion2D, TopDownController2D
from engine.collision2d import Box2D, CollisionWorld2D
from engine.input import Controls, InputDevice, InputFrame, Key, MouseButton, Stick
from engine.mesh_builder import AtlasRegion
from engine.rule_catalog import catalog
from engine.rule_genre_semantics import GENRE_BOUNDARIES
from engine.rule_validation import diagnose_scenarios
from engine.rule_sources import RuleSources
from engine.rules import (
    RuleRuntime,
    diagnose,
    empty_rules,
    instantiate_template,
    rule_templates,
    run_scenario,
)
from engine.scene import Scene
from engine.tiles import Tile, TileLayer, TileSet
from engine.world2d import Sprite, SpriteClip, SpriteFrame, Transform2D, Vec2


def rule(key: str, event: str, actions: list[dict[str, Any]], **when: Any) -> dict[str, Any]:
    return {"id": key, "name": key, "when": {"event": event, **when}, "then": actions}


class RuleTests(unittest.TestCase):
    def test_catalog_has_distinct_concrete_genre_boundaries_and_project_requirements(self) -> None:
        rows = catalog("depot")
        self.assertEqual(set(GENRE_BOUNDARIES), {event["id"] for event in rows if not event["core"]})
        self.assertEqual(len(set(GENRE_BOUNDARIES.values())), len(GENRE_BOUNDARIES))
        available = {event["id"] for event in rows if event["available"]}
        self.assertNotIn("enemy.defeated", available)
        self.assertNotIn("save.completed", available)
        self.assertIn(
            "save.completed", {e["id"] for e in catalog(persistence="checkpoint") if e["available"]}
        )

    def test_platform_endpoints_and_pointer_input_preserve_every_transition(self) -> None:
        game = RuleRuntime(empty_rules(), starter="bellhop")
        game.enter_room("roof")
        source = RuleSources(game)
        motion = PlatformMotion2D(Transform2D(), travel=Vec2(5, 0), speed=5)
        source.bind_platform("lift", motion)
        motion.step(0.5)
        self.assertNotIn("platform.endpoint", [r["event"] for r in game.trace])
        motion.step(2.5)
        self.assertEqual(
            [r["data"]["reason"] for r in game.trace if r["event"] == "platform.endpoint"],
            ["end", "start", "end"],
        )
        motion.step(0)
        controls = Controls()

        def sample(frame: InputFrame, target: str = "lift") -> None:
            controls._finish_frame()
            frame.apply(controls)
            source.input(controls, {"use": (Key.E,)}, pointer_target=target)

        sample(InputFrame())
        sample(InputFrame(held=frozenset({MouseButton.LEFT})))
        sample(InputFrame())
        sample(InputFrame(held=frozenset({MouseButton.LEFT})))
        sample(InputFrame(), "other")
        sample(InputFrame(held=frozenset({Key.E}), gamepad_connected=True))
        sample(InputFrame(focused=False, gamepad_connected=False))
        sample(InputFrame(focused=True))
        clicks = [r for r in game.trace if r["event"] == "pointer.clicked"]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(clicks[0]["data"]["target"], "roof/lift")
        for name in (
            "window.focus_lost",
            "window.focus_gained",
            "input.canceled",
            "controller.connected",
            "controller.disconnected",
            "device.changed",
        ):
            self.assertIn(name, [r["event"] for r in game.trace])

    def test_camera_axis_tags_and_ui_commit_only_actual_edges(self) -> None:
        doc = empty_rules()
        doc["rules"] = [rule("axis", "axis.crossed", [], filters={"threshold": 0.5})]
        game = RuleRuntime(doc)
        game.enter_room("dock")
        source = RuleSources(game)
        controls = Controls()
        source.input(controls, {})
        for x in (0.4, 0.6, 0.8):
            controls._finish_frame()
            InputFrame(left_stick=Stick(x=x), active_device=InputDevice.GAMEPAD).apply(controls)
            source.input(controls, {})
        for rect, target in [
            ((0, 0, 10, 10), "player"),
            ((6, 0, 10, 10), "lift"),
            ((7, 0, 10, 10), "lift"),
            ((25, 0, 10, 10), "lift"),
        ]:
            source.camera(target, rect, {"lamp": (12, 0, 1, 1)})
        for tags in [[], ["lit"], ["lit"], []]:
            source.tags("lamp", tags)
        source.ui_focus("menu")
        source.ui_focus("audio")
        source.selection("sound", 0)
        source.selection("sound", 1, True)
        source.button("save")
        source.setting("volume", 0)
        source.setting("volume", 1)
        source.setting("volume", 1)
        for name in (
            "axis.crossed",
            "camera.entered",
            "camera.exited",
            "camera.target_changed",
            "tag.added",
            "tag.removed",
            "ui.focus_changed",
            "selection.changed",
            "selection.confirmed",
            "button.activated",
            "setting.changed",
        ):
            self.assertEqual(sum(r["event"] == name for r in game.trace), 1, name)

    def test_overlapping_collection_sets_do_not_unlock_the_larger_set_early(self) -> None:
        doc = empty_rules()
        rooms = {"room": {"objects": [{"id": x, "kind": "pickup"} for x in ("a", "b", "c")]}}
        doc["rules"] = [
            rule("one", "collection.completed", [], sources=["room/a"]),
            rule("all", "collection.completed", []),
        ]
        game = RuleRuntime(doc, rooms)
        game.enter_room("room")
        first = game.emit("pickup.collected", source="a")
        self.assertEqual([r["ruleId"] for r in first if r.get("matched")], ["one"])
        self.assertFalse(game.emit("pickup.collected", source="a"))
        game.emit("pickup.collected", source="b")
        last = game.emit("pickup.collected", source="c")
        self.assertEqual([r["ruleId"] for r in last if r.get("matched")], ["all"])

    def test_scenario_diagnostics_and_run_reject_bad_steps_and_empty_assertions(self) -> None:
        doc = empty_rules()
        rooms: dict[str, Any] = {"room": {"objects": []}}
        case = {
            "id": "capture",
            "name": "Capture",
            "room": "room",
            "given": {"doors": {"room/gone": 5}},
            "when": [{"event": "button.activated", "ticks": 4}, {"event": "save.completed"}],
            "then": [],
            "doubles": {"custom.missing": {}},
        }
        issues = diagnose_scenarios(doc, [case, case], rooms)
        paths = {i["path"] for i in issues}
        for path in (
            "scenarios[0].given.doors.room/gone",
            "scenarios[0].doubles.custom.missing",
            "scenarios[0].when[0]",
            "scenarios[0].when[1].event",
            "scenarios[0].then",
            "scenarios[1].id",
        ):
            self.assertIn(path, paths)
        self.assertFalse(
            run_scenario(doc, {"id": "a", "name": "A", "room": "room", "when": [], "then": []}, rooms)[
                "passed"
            ]
        )

    def test_every_contract_routes_one_matching_event_and_rejects_wrong_source(self) -> None:
        inventory = catalog("bellhop", persistence="checkpoint")
        capabilities = sorted({row["capability"] for row in inventory if not row["core"]})
        self.assertGreater(len(inventory), 250)
        self.assertEqual(len(inventory), len({e["id"] for e in inventory}))
        native_room_producers = {"Pushable props", "Room objects", "Room perception", "Traversal zones"}
        self.assertTrue(all(row["core"] == row["available"] or
                            row["available"] and row["producer"] in native_room_producers for row in inventory))
        self.assertFalse(next(r for r in catalog("depot") if r["id"] == "jump.launched")["available"])
        doc = empty_rules()
        doc["capabilities"] = capabilities
        doc["persistence"] = "checkpoint"
        doc["rules"] = [rule(row["id"], row["id"], [], source="dispatch/target") for row in inventory]
        game = RuleRuntime(doc, starter="bellhop")
        for row in inventory:
            with self.subTest(event=row["id"]):
                self.assertTrue(row["description"] and row["negative"] and row["producer"])
                sample = row["example"]
                hit = game.emit(row["id"], room="dispatch", source="target", data=sample["data"])
                miss = game.emit(row["id"], room="sorting", source="target", data=sample["data"])
                self.assertTrue(any(r.get("matched") for r in hit), hit)
                self.assertFalse(any(r.get("matched") for r in miss), miss)
                if row["required"]:
                    with self.assertRaisesRegex(ValueError, "Missing event field"):
                        game.emit(row["id"], data={})

    def test_registry_handles_custom_event_action_and_unavailable_project(self) -> None:
        doc = empty_rules()
        doc["hooks"] = [
            {"id": "custom.delivery", "kind": "event", "payload": {"weight": "number"}},
            {"id": "custom.ship", "kind": "action", "payload": {"dock": "string"}},
        ]
        doc["rules"] = [
            rule(
                "ship",
                "custom.delivery",
                [{"type": "custom.call", "target": "custom.ship", "data": {"dock": "a"}}],
            )
        ]
        game = RuleRuntime(doc)
        with self.assertRaisesRegex(ValueError, "Invalid event field"):
            game.emit("custom.delivery", data={"weight": "heavy"})
        with self.assertRaisesRegex(ValueError, "no registered handler"):
            game.emit("custom.delivery", data={"weight": 2})
        calls: list[dict[str, Any]] = []
        game.register_action("custom.ship", calls.append)
        game.emit("custom.delivery", data={"weight": 2})
        self.assertEqual(calls, [{"dock": "a"}])
        with self.assertRaisesRegex(ValueError, "no enabled producer"):
            game.emit("attack.hit")
        with self.assertRaisesRegex(ValueError, "no enabled producer"):
            game.emit("jump.launched")

    def test_distinct_room_qualified_gate_persists_then_resets(self) -> None:
        keys = ["dispatch/a", "dispatch/b", "dispatch/c"]
        frag = instantiate_template(
            "collectible-gate", {"pickups": keys, "door": "dispatch/d", "hint": "Three samples"}, "vault"
        )
        doc = {**empty_rules(), **{k: v for k, v in frag.items() if k != "scenarios"}}
        game = RuleRuntime(doc)
        game.enter_room("dispatch")
        for room, obj in [("dispatch", "a"), ("dispatch", "a"), ("sorting", "c"), ("dispatch", "b")]:
            game.emit("pickup.collected", room=room, source=obj)
        self.assertFalse(game.is_unlocked("dispatch", "d"))
        game.emit("interaction.denied", room="dispatch", source="d", data={"reason": "locked"})
        self.assertEqual(game.state["message"], "Three samples")
        result = game.emit("pickup.collected", room="dispatch", source="c")
        self.assertEqual(result[-1]["event"], "door.unlocked")
        self.assertEqual(result[-1]["origin"], "derived")
        self.assertTrue(game.is_unlocked("dispatch", "d"))
        game.enter_room("sorting")
        game.enter_room("dispatch")
        self.assertTrue(game.is_unlocked("dispatch", "d"))
        snapshot = game.snapshot()
        game.reset()
        self.assertFalse(game.is_unlocked("dispatch", "d"))
        game.restore(snapshot)
        self.assertFalse(game.trace)
        self.assertTrue(game.is_unlocked("dispatch", "d"))
        self.assertTrue(run_scenario(doc, frag["scenarios"][0])["passed"])

    def test_alias_migration_and_template_namespaces(self) -> None:
        first = instantiate_template("key-door", {"key": "room/old", "door": "room/vault"}, "first")
        second = instantiate_template("key-door", {"key": "room/new", "door": "room/door"}, "second")
        self.assertNotEqual(first["rules"][0]["id"], second["rules"][0]["id"])
        doc = empty_rules()
        doc["aliases"] = {"room/old": "room/intermediate", "room/intermediate": "room/new"}
        game = RuleRuntime(doc)
        game.restore({"collected": ["room/old", "room/new"], "enabled": {"room/old": False}})
        self.assertEqual(game.state["collected"], ["room/new"])
        self.assertFalse(game.is_enabled("room", "new"))
        doc["aliases"]["room/new"] = "room/old"
        self.assertTrue(any("cycle" in e["message"] for e in diagnose(doc)))

    def test_timer_and_inventory_actions_branches_thresholds_order_and_firing_policies(self) -> None:
        doc = empty_rules()
        doc["variables"] = [
            {"id": "count", "type": "int", "default": 0},
            {"id": "ready", "type": "bool", "default": False},
        ]
        doc["rules"] = [
            rule(
                "buy",
                "interaction.accepted",
                [
                    {"type": "variable.add", "target": "count", "value": 1},
                    {"type": "inventory.add", "target": "coins", "value": 1},
                    {"type": "timer.start", "target": "wait", "value": 2},
                ],
            ),
            rule(
                "threshold",
                "value.crossed",
                [{"type": "flag.set", "target": "ready"}],
                filters={"threshold": 2},
            ),
            rule("reward", "timer.expired", [{"type": "inventory.use", "target": "coins", "value": 4}]),
            {
                **rule("welcome", "room.entered", [{"type": "message.show", "value": "Here"}]),
                "policy": "visit",
            },
        ]
        game = RuleRuntime(doc)
        game.enter_room("a")
        self.assertEqual(game.state["message"], "Here")
        game.emit("interaction.accepted")
        game.emit("interaction.accepted")
        self.assertTrue(game.state["variables"]["ready"])
        game.advance()
        saved = game.snapshot()
        result = game.advance()
        self.assertIn("inventory.denied", [x["event"] for x in result])
        self.assertEqual(game.state["inventory"]["coins"], 2)
        game.restore(saved)
        self.assertIn("timer.expired", [x["event"] for x in game.advance()])

    def test_cycle_is_bounded_and_reports_rule_names(self) -> None:
        doc = empty_rules()
        doc["hooks"] = [{"id": "custom.ping", "kind": "event", "payload": {}}]
        doc["rules"] = [rule("bad-loop", "custom.ping", [{"type": "event.emit", "target": "custom.ping"}])]
        game = RuleRuntime(doc)
        with self.assertRaisesRegex(ValueError, "cycle.*bad-loop"):
            game.emit("custom.ping")
        self.assertEqual(game.emit("game.ready")[0]["event"], "game.ready")

    def test_all_builtin_template_scenarios_and_retargeted_assertion(self) -> None:
        bindings = dict(
            door="a/door",
            key="a/key",
            pickups=["a/p1", "a/p2"],
            hint="Find the key",
            switch="a/switch",
            hazard="a/hazard",
            ticks=4,
            **{"from": "a", "to": "b"},
        )
        for template in rule_templates():
            if not template.get("scenarios"):
                continue
            with self.subTest(template=template["id"]):
                fragment = instantiate_template(template, bindings, "copy")
                doc = empty_rules() | {k: v for k, v in fragment.items() if k != "scenarios"}
                for case in fragment["scenarios"]:
                    result = run_scenario(doc, case)
                    self.assertTrue(result["passed"], result)
                    failing = deepcopy(case)
                    failing["then"][0]["op"] = "ne"
                    self.assertFalse(run_scenario(doc, failing)["passed"])

    def test_mechanic_templates_execute_bound_events_and_economy_branches(self) -> None:
        rooms = {"a": {
            "objects": [
                {"id": key, "kind": kind}
                for key, kind in (
                    ("switch", "switch"), ("zone", "zone"), ("checkpoint", "checkpoint"),
                    ("pickup", "pickup"), ("second", "chime"),
                )
            ],
            "world2d": {"entities": [{"name": "lamp", "kind": "sprite"}]},
        }}
        bindings = dict(
            room="a", switch="a/switch", zone="a/zone", checkpoint="a/checkpoint",
            pickup="a/pickup", pickups=["a/pickup", "a/second"], visual="a/lamp",
            node="question", choice="yes", ticks=2,
        )

        def start(template: str, inventory: dict[str, int] | None = None) -> RuleRuntime:
            fragment = instantiate_template(template, bindings, "example")
            runtime = RuleRuntime(
                empty_rules() | {k: v for k, v in fragment.items() if k != "scenarios"},
                rooms, starter="sideview",
            )
            if inventory is not None:
                runtime.restore({"inventory": inventory})
            runtime.emit("game.ready", room="a")
            runtime.enter_room("a")
            return runtime

        for template, event, source, message in (
            ("press-to-interact", "interaction.accepted", "switch", "The switch clicks."),
            ("talk", "interaction.accepted", "switch", "The way ahead is clear."),
            ("enter-area", "zone.entered", "zone", "You’ve entered a new area."),
            ("checkpoint-feedback", "checkpoint.activated", "checkpoint", "Checkpoint reached."),
            ("restart-feedback", "run.restarted", "", "New run started."),
        ):
            with self.subTest(template=template):
                runtime = start(template)
                data = {"actor": "a/player"} if event == "zone.entered" else {}
                runtime.emit(event, source=source, data=data)
                self.assertEqual(runtime.state["message"], message)

        for template, item, amount in (("pickup-inventory", "supply", 1), ("pickup-currency", "coins", 5)):
            with self.subTest(template=template):
                runtime = start(template)
                runtime.emit("pickup.collected", source="second")
                self.assertEqual(runtime.state["inventory"], {})
                runtime.emit("pickup.collected", source="pickup")
                runtime.emit("pickup.collected", source="pickup")
                self.assertEqual(runtime.state["inventory"], {item: amount})

        for template, payment, cost, reward in (
            ("shop-purchase", "coins", 5, "supply"),
            ("item-trade", "parts", 2, "tool"),
        ):
            with self.subTest(template=template):
                runtime = start(template, {payment: cost})
                runtime.emit("interaction.accepted", source="switch")
                runtime.emit("interaction.accepted", source="switch")
                self.assertEqual(runtime.state["inventory"], {payment: 0, reward: 1})

        use_item = start("use-inventory-item", {"supply": 1})
        trace = use_item.emit("interaction.accepted", source="switch")
        self.assertIn("inventory.used", [row["event"] for row in trace])
        use_item.emit("interaction.accepted", source="switch")
        self.assertEqual(use_item.state["inventory"], {"supply": 0})
        self.assertEqual(use_item.state["message"], "You need an item to use here.")

        equipment = start("equipment-display", {"lantern": 1})
        self.assertFalse(equipment.state["visible"]["a/lamp"])
        equipment.emit("interaction.accepted", source="switch")
        self.assertTrue(equipment.state["visible"]["a/lamp"])
        equipment.emit("interaction.accepted", source="switch")
        self.assertFalse(equipment.state["visible"]["a/lamp"])

        for template, variable, value in (
            ("collectible-set", "complete", True), ("pickup-score", "score", 20),
            ("ability-unlock", "unlocked", True),
        ):
            with self.subTest(template=template):
                runtime = start(template)
                runtime.emit("pickup.collected", source="pickup")
                runtime.emit("pickup.collected", source="second")
                self.assertEqual(runtime.state["variables"]["example." + variable], value)

        dialogue = start("dialogue-choice")
        dialogue.emit("choice.selected", data={"node": "other", "id": "yes"})
        self.assertFalse(dialogue.state["variables"]["example.chosen"])
        dialogue.emit("choice.selected", data={"node": "question", "id": "yes"})
        self.assertTrue(dialogue.state["variables"]["example.chosen"])

        countdown = start("countdown")
        self.assertEqual(countdown.state["hud"]["timer:example.timer"]["label"], "Time")
        countdown.advance(1)
        self.assertFalse(countdown.state["variables"]["example.expired"])
        countdown.advance(1)
        self.assertTrue(countdown.state["variables"]["example.expired"])

        rounds = start("timed-rounds")
        self.assertEqual(rounds.state["hud"]["variable:example.round"]["label"], "Round")
        self.assertEqual(rounds.state["hud"]["timer:example.timer"]["label"], "Round time")
        rounds.advance(5)
        self.assertEqual(rounds.state["variables"]["example.round"], 3)
        self.assertEqual(rounds.state["objectives"]["example.objective"], "active")
        rounds.advance(4)
        self.assertEqual(rounds.state["objectives"]["example.objective"], "complete")
        self.assertEqual(rounds.state["variables"]["example.round"], 3)
        self.assertFalse(rounds.state["timers"])

        score = start("pickup-score")
        self.assertEqual(score.state["hud"]["variable:example.score"]["label"], "Score")
        score.reset()
        score.emit("run.restarted")
        self.assertEqual(score.state["hud"]["variable:example.score"]["label"], "Score")

        outcome = start("run-outcome")
        for event, result in (("run.won", "won"), ("run.lost", "lost"), ("run.restarted", "")):
            outcome.emit(event)
            self.assertEqual(outcome.state["variables"]["example.outcome"], result)

        for template, event, source, payload, expected in (
            ("run-win", "zone.entered", "zone", {"actor": "a/player"}, "run.win"),
            ("run-lose", "player.defeated", "", {}, "run.lose"),
            ("restart-run", "input.pressed", "", {"action": "restart"}, "run.restart"),
        ):
            with self.subTest(template=template):
                actions: list[dict[str, Any]] = []
                runtime = start(template)
                runtime.on_action = actions.append
                runtime.emit(event, source=source, data=payload)
                self.assertEqual([action["type"] for action in actions], [expected])

        for ability in ("sprint", "dodge"):
            with self.subTest(ability=ability):
                runtime = start(f"unlock-{ability}")
                self.assertFalse(runtime.state["abilities"][ability])
                runtime.emit("pickup.collected", source="second")
                self.assertFalse(runtime.state["abilities"][ability])
                runtime.emit("pickup.collected", source="pickup")
                self.assertTrue(runtime.state["abilities"][ability])

    def test_second_wave_recipes_exercise_failures_and_completions(self) -> None:
        rooms = {"route": {"objects": [
            {"id": key, "kind": kind} for key, kind in (
                ("one", "switch"), ("two", "switch"), ("three", "switch"), ("gate", "door"),
                ("parcel", "pickup"), ("extra", "pickup"), ("spare", "pickup"), ("finish", "zone"),
            )
        ]}}
        bindings = dict(
            first="route/one", second="route/two", third="route/three", door="route/gate",
            pickup="route/parcel", pickups=["route/parcel", "route/extra", "route/spare"], zone="route/finish",
            ticks=2,
        )

        def start(template: str) -> RuleRuntime:
            fragment = instantiate_template(template, bindings, "puzzle")
            runtime = RuleRuntime(
                empty_rules() | {k: v for k, v in fragment.items() if k != "scenarios"}, rooms, starter="depot",
            )
            runtime.emit("game.ready", room="route")
            runtime.emit("run.started", room="route")
            runtime.enter_room("route")
            return runtime

        ordered = start("ordered-switches")
        ordered.emit("interaction.accepted", source="two")
        self.assertEqual(ordered.state["variables"]["puzzle.sequence"], 0)
        self.assertFalse(ordered.is_unlocked("route", "gate"))
        for source in ("one", "two", "three"):
            ordered.emit("interaction.accepted", source=source)
        self.assertTrue(ordered.is_unlocked("route", "gate"))
        with self.assertRaisesRegex(ValueError, "different object"):
            instantiate_template("ordered-switches", {**bindings, "second": bindings["first"]}, "bad")

        simultaneous = start("simultaneous-switches")
        simultaneous.emit("switch.on", source="two")
        self.assertFalse(simultaneous.is_unlocked("route", "gate"))
        simultaneous.emit("switch.on", source="one")
        self.assertTrue(simultaneous.is_unlocked("route", "gate"))
        simultaneous.emit("switch.off", source="two")
        self.assertFalse(simultaneous.is_unlocked("route", "gate"))

        combo = start("combo-score")
        combo.emit("pickup.collected", source="parcel")
        combo.advance(1)
        combo.emit("pickup.collected", source="extra")
        self.assertEqual(combo.state["variables"], {"puzzle.score": 25, "puzzle.streak": 2})
        combo.advance(2)
        self.assertEqual(combo.state["variables"]["puzzle.streak"], 0)
        combo.emit("pickup.collected", source="spare")
        self.assertEqual(combo.state["variables"], {"puzzle.score": 35, "puzzle.streak": 1})

        journey = start("objective-chain")
        actor = {"actor": "route/player"}
        journey.emit("zone.entered", source="finish", data=actor)
        self.assertEqual(journey.state["objectives"], {"puzzle.collect": "active"})
        journey.emit("pickup.collected", source="parcel")
        self.assertEqual(journey.state["objectives"]["puzzle.deliver"], "active")
        journey.emit("zone.entered", source="finish", data=actor)
        self.assertEqual(journey.state["objectives"], {"puzzle.collect": "complete", "puzzle.deliver": "complete"})

        for picked, expected in ((False, "lost"), (True, "won")):
            with self.subTest(picked=picked):
                ending = start("branching-endings")
                if picked:
                    ending.emit("pickup.collected", source="parcel")
                ending.emit("zone.entered", source="finish", data=actor)
                self.assertEqual(ending.state["runResult"]["outcome"], expected)

    def test_validator_collects_multiple_clause_errors_and_keeps_disabled_drafts(self) -> None:
        doc = empty_rules()
        doc["rules"] = [
            rule("bad", "bad.event", [{"type": "door.unlock", "target": "r/missing"}]),
            {**rule("draft", "also.bad", []), "enabled": False},
        ]
        issues = diagnose(doc, {"r": {"objects": []}})
        self.assertGreaterEqual(sum(p["severity"] == "error" for p in issues), 2)
        self.assertTrue(any(p["ruleId"] == "draft" and p["severity"] == "warning" for p in issues))

    def test_fade_requires_a_sprite_and_finite_opacity_and_duration(self) -> None:
        doc = empty_rules()
        action = {"type": "sprite.fade", "target": "room/sign", "value": .65}
        rooms = {"room": {"world2d": {"entities": [{"name": "sign", "kind": "sprite"}, {"name": "rig", "kind": "rig"}]}}}
        doc["rules"] = [rule("fade", "room.entered", [action])]
        self.assertEqual(diagnose(doc, rooms), [])
        for change, field in (({"target": "room/rig"}, ".target"), ({"value": 1.1}, ".value"),
                              ({"value": float("nan")}, ".value"), ({"data": []}, ".data"),
                              ({"data": {"seconds": -1}}, ".data.seconds"),
                              ({"data": {"seconds": float("inf")}}, ".data.seconds"),
                              ({"data": {"abovePlayer": 1}}, ".data.abovePlayer")):
            with self.subTest(change=change):
                doc["rules"][0]["then"] = [{**action, **change}]
                self.assertTrue(any(d["path"].endswith(field) for d in diagnose(doc, rooms)))

    def test_live_controls_contacts_swept_zone_and_fast_animation_match_edges(self) -> None:
        game = RuleRuntime(empty_rules())
        game.enter_room("room")
        source = RuleSources(game)
        controls = Controls()
        InputFrame(held=frozenset({Key.E})).apply(controls)
        source.input(controls, {"use": (Key.E,)})
        controls._finish_frame()
        InputFrame().apply(controls)
        source.input(controls, {"use": (Key.E,)})
        source.zone("beam", "player", Vec2(0, 3), Vec2(20, 3), (8, 2, 1, 3))
        source.zone("beam", "player", Vec2(0, 10), Vec2(20, 10), (8, 2, 1, 3))
        source.zone("beam", "player", Vec2(0, 3), Vec2(8.5, 3), (8, 2, 1, 3))
        source.zone("beam", "player", Vec2(8.5, 3), Vec2(8.5, 4), (8, 2, 1, 3))
        source.zone("beam", "player", Vec2(8.5, 4), Vec2(20, 4), (8, 2, 1, 3))
        region = AtlasRegion(0, 0, 4, 4)
        sprite = Sprite(
            "a.png",
            clips={"walk": SpriteClip([SpriteFrame(region, 0.1, "left"), SpriteFrame(region, 0.1, "right")])},
        )
        source.bind_sprite("player", sprite)
        sprite.play("walk")
        sprite._advance(0.45)
        sprite.pause()
        sprite.resume()
        names = [r["event"] for r in game.trace]
        for name in ("input.pressed", "input.released", "zone.crossed", "zone.entered", "zone.exited"):
            self.assertEqual(names.count(name), 1, name)
        self.assertEqual(names.count("clip.looped"), 2)
        self.assertEqual(
            [r["data"]["marker"] for r in game.trace if r["event"] == "marker.reached"],
            ["left", "right", "left", "right", "left"],
        )
        layer = TileLayer(TileSet("a.png", 4, 4, [Tile(region)]), [[0, 0]])
        source.bind_tile("floor", layer)
        layer.set_cell(0, 0, 1)
        layer.set_cell(0, 0, 1)
        self.assertEqual([r["event"] for r in game.trace].count("tile.replaced"), 1)

    def test_time_and_native_world_observation(self) -> None:
        doc = empty_rules()
        doc["rules"] = [
            rule("beat", "interval.elapsed", [{"type": "message.show", "value": "Beat"}], ticks=3)
        ]
        game = RuleRuntime(doc)
        game.enter_room("r")
        source = RuleSources(game)
        game.advance(2)
        self.assertEqual(game.state["message"], "")
        game.advance()
        self.assertEqual(game.state["message"], "Beat")
        source.objects({"p": True})
        source.objects({"p": True, "crate": True})
        source.objects({"p": False})
        source.proximity("p", "crate", 100.0, 5.0)
        source.proximity("p", "crate", 4.0, 5.0)
        source.proximity("p", "crate", 2.0, 5.0)
        source.focus_target("p", "door")
        source.focus_target("p", "door")
        source.focus_target("p", "")
        source.spatial("p", Vec2(), (128, 128), Vec2(16, 16))
        source.spatial("p", Vec2(-2, 0), (128, 128), Vec2(16, 16))
        source.menu("pause", True)
        source.menu("pause", True)
        source.menu("pause", False)
        for name in (
            "object.spawned",
            "object.despawned",
            "object.hidden",
            "proximity.entered",
            "target.gained",
            "target.lost",
            "map.exited",
            "tile.entered",
            "menu.opened",
            "menu.closed",
        ):
            self.assertEqual(sum(r["event"] == name for r in game.trace), 1, name)
        world = CollisionWorld2D()
        scene = Scene(collision2d=world)
        actor = scene.add_collider(scene.add(Transform2D()), Box2D(2, 2))
        scene.add_collider(scene.add(Transform2D(position=Vec2(3, 0)), name="wall"), Box2D(2, 5))
        body = TopDownController2D(world, actor)
        source.motion("p", body)
        body.move(Vec2(60, 0), 0.05)
        source.motion("p", body)
        body.move(Vec2(-60, 0), 0.05)
        source.motion("p", body)
        events = [r["event"] for r in game.trace]
        self.assertIn("contact.began", events)
        self.assertIn("contact.ended", events)


if __name__ == "__main__":
    unittest.main()
