import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

import engine
from engine.example.depot.main import Depot, ROOT
from engine.input import Controls, Key
from engine.rules import empty_rules
from engine.turn_mechanics import RoomTurns, TurnSpec
from tests import test_room_perception as fixtures


def placement(kind: str, identity: str, x: int = 0, y: int = 0, w: int = 12, h: int = 12,
              **values: Any) -> dict[str, Any]:
    return dict(id=identity, kind=kind, x=x, y=y, width=w, height=h, **values)


def press(key: Key | None) -> Controls:
    controls = Controls()
    engine.InputFrame(held=frozenset((key,)) if key is not None else frozenset()).apply(controls)
    return controls


class TacticsTests(TestCase):
    def test_depot_board_captures_movement_and_commits_rule_event(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            copytree(ROOT, root)
            gamefile, roomfile = root / "game.json", root / "levels" / "dispatch.json"
            game = json.loads(gamefile.read_bytes())
            game.update(rules="rules.json", rulesAdapter=1)
            gamefile.write_text(json.dumps(game))
            room = json.loads(roomfile.read_bytes())
            room["mechanics"] = {"stages": [placement("tactics-board", "table", x=32, y=110, w=120, h=80)]}
            roomfile.write_text(json.dumps(room))
            rules = empty_rules()
            rules["persistence"] = "checkpoint"
            rules["variables"] = [{"id": "played", "type": "bool", "default": False}]
            rules["rules"] = [{"id": "played-turn", "name": "Played a turn", "when": {"event":"tactics.unit_committed"},
                               "then": [{"type":"flag.set","target":"played"}]}]
            (root / "rules.json").write_text(json.dumps(rules))
            run = Depot(root, save_directory=Path(tmp) / "saves")
            position = run.controller.position
            def frame(key: Key) -> None:
                engine.run_headless(scene=run.manager, controls=run.controls, ticks=1,
                                    inputs=lambda _: engine.InputFrame(held=frozenset((key,))))
            frame(Key.TAB)
            frame(Key.RIGHT)
            self.assertEqual(run.controller.position, position)
            assert run.rules.turns is not None
            self.assertEqual(run.rules.turns.points, 2)
            self.assertFalse(run.rules.runtime.state["variables"]["played"])
            run.rules.checkpoint(position)
            run = Depot(root, save_directory=Path(tmp) / "saves")
            assert run.rules.turns is not None
            self.assertFalse(run.rules.turns.open)
            self.assertEqual(run.rules.turns.points, 2)
            frame(Key.TAB)
            frame(Key.ENTER)
            self.assertTrue(run.rules.runtime.state["variables"]["played"])
            self.assertEqual(run.rules.turns.active.side, "red")
            frame(Key.TAB)
            frame(Key.RIGHT)
            self.assertGreater(run.controller.position.x, position.x)

    def test_initiative_terrain_costs_multi_action_undo_commit_and_restore(self) -> None:
        stages = [placement("tactics-board", "board", w=100, h=60, columns=5, rows=3, actionPoints=3),
                  placement("tactics-unit", "first", x=4, y=24, side="blue", initiative=12),
                  placement("tactics-unit", "second", x=44, y=24, side="red", initiative=7, health=1),
                  placement("movement-cost", "rough", x=20, y=20, w=20, h=20, cost=2),
                  placement("movement-cost", "water", x=0, y=0, w=20, h=20, cost=0)]
        spec = TurnSpec.read(stages)
        assert spec is not None
        log: list[tuple[str, str, dict[str, Any]]] = []
        def emit(name: str, source: str, **fields: Any) -> None:
            log.append((name, source, fields))
        board = RoomTurns(spec, engine.Scene(), emit)
        player = engine.Vec2(10, 10)
        self.assertFalse(board.step(press(Key.TAB), engine.Vec2(300, 0)))
        self.assertTrue(board.step(press(Key.TAB), player))
        self.assertEqual(board.active.id, "first")
        board.step(press(Key.UP), player)
        self.assertEqual(board.points, 3)
        board.step(press(Key.RIGHT), player)
        self.assertEqual((board.pieces["first"].cell, board.points), (6, 1))
        board.step(press(Key.SPACE), player)
        self.assertEqual((board.pieces["second"].hp, board.points), (0, 0))
        self.assertEqual([n for n, _, _ in log], ["tactics.round_started", "tactics.turn_started"])
        restored = RoomTurns(spec, engine.Scene(), emit, saved=board.snapshot())
        self.assertFalse(restored.open)
        self.assertEqual(restored.snapshot(), board.snapshot())
        restored.step(press(Key.TAB), player)
        restored.step(press(Key.BACKSPACE), player)
        self.assertEqual((restored.pieces["second"].hp, restored.points), (1, 1))
        restored.step(press(Key.ENTER), player)
        self.assertEqual((restored.active.id, restored.points), ("second", 3))
        self.assertEqual([d["points"] for n, _, d in log if n == "tactics.points_changed"], [1])
        restored.step(press(Key.BACKSPACE), player)
        self.assertEqual(restored.pieces["first"].cell, 6)
        restored.step(press(Key.ENTER), player)
        self.assertEqual((restored.active.id, restored.round), ("first", 2))
        restored.step(press(Key.SPACE), player)
        restored.step(press(Key.ENTER), player)
        self.assertTrue(restored.finished)
        self.assertIn("blue wins", restored.hud.text)
        self.assertTrue(all(source == "board" and set(data) == {"unit","side","round","points"} for _,source,data in log))

    def test_free_board_seeds_fair_units_and_limits_undo(self) -> None:
        spec = TurnSpec.read([placement("tactics-board", "board", w=160, h=90, undoLimit=1)])
        assert spec is not None
        b = RoomTurns(spec, engine.Scene(), lambda *a, **kw: None)
        for key in (Key.TAB, Key.RIGHT, Key.RIGHT, Key.BACKSPACE, Key.BACKSPACE):
            b.step(press(key), engine.Vec2(10, 10))
        self.assertEqual(b.pieces[b.active.id].cell, 1)
        self.assertEqual(len(b.pieces), 2)
        with self.assertRaisesRegex(ValueError, "walkable board cell"):
            TurnSpec.read([placement("tactics-board","b"), placement("tactics-unit","out",x=999)])

    def test_telegraph_windup_parry_active_recovery_and_miss(self) -> None:
        room, body, log = fixtures.RoomPerceptionTests().room({
            "stages":[placement("guard","block"),placement("attack-telegraph","timing",windup=.3,active=.15,recovery=.4)],
            "enemies":[{"id":"opponent","behavior":"guard","x":125,"y":100,"speed":0,"damage":2}]})
        enemy = room.enemies[0]
        tick = fixtures.RoomPerceptionTests().tick
        tick(room, body, .2)
        assert enemy.warning is not None
        self.assertTrue(enemy.warning.visible)
        self.assertEqual(room.health, 5)
        tick(room, body, .08, keys=(Key.L,))
        tick(room, body, .05, keys=(Key.L,))
        self.assertEqual(room.health, 5)
        self.assertEqual(room.guard_strength, 3)
        self.assertEqual([n for n,_,_ in log if n.startswith("damage.")], ["damage.parried"])
        tick(room, body, .14)
        self.assertFalse(enemy.warning.visible)
        tick(room, body, .4)
        tick(room, body, .1)
        body.teleport(engine.Vec2(300,100))
        tick(room, body, .8)
        self.assertEqual([n for n,_,_ in log if n.startswith("attack.")],
                         ["attack.started","attack.hit","attack.recovered","attack.started","attack.missed","attack.recovered"])

    def test_guard_break_allows_overflow_then_recovers(self) -> None:
        room, body, events = fixtures.RoomPerceptionTests().room({"stages":[
            placement("guard","defense",reduction=.5), placement("timed-parry","parry",parryWindow=0),
            placement("guard-break","stagger",guardCapacity=1.5,breakDuration=.4)],
            "enemies":[{"id":"opponent","behavior":"guard","x":105,"y":100,"speed":0,"damage":2}]})
        tick = fixtures.RoomPerceptionTests().tick
        tick(room, body, .02, keys=(Key.L,))
        self.assertEqual((room.guard_strength,room.health), (.5,4))
        tick(room, body, .76, keys=(Key.L,))
        self.assertEqual((room.guard_strength,room.health), (0,2.5))
        self.assertIn("guard.broken", [n for n,_,_ in events])
        body.teleport(engine.Vec2(300,100))
        tick(room, body, .5)
        self.assertEqual(room.guard_strength,1.5)

    def test_one_tick_can_cross_all_attack_phases_without_extending_parry_window(self) -> None:
        room, body, events = fixtures.RoomPerceptionTests().room({"stages":[
            placement("guard","defense"), placement("timed-parry","parry",parryWindow=.01),
            placement("attack-telegraph","timing",windup=.02,active=.005,recovery=0)],
            "enemies":[{"id":"opponent","behavior":"guard","x":105,"y":100,"speed":0,"damage":1}]})
        fixtures.RoomPerceptionTests().tick(room, body, .03, keys=(Key.L,))
        self.assertEqual([n for n, _, _ in events if n.startswith(("damage.", "attack."))],
                         ["attack.started", "attack.hit", "damage.blocked", "attack.recovered"])
