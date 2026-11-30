from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import engine
from engine.input import Controls, GamepadButton, Key, Viewport
from engine.rule_play import StarterRulePlay, presentation_step
from engine.rules import RuleRuntime, empty_rules
from engine.starters import Course
from engine.story import Record, Story, StoryPlayer


def sheet() -> Record:
    rules = empty_rules()
    rules["persistence"] = "checkpoint"
    rules["variables"].append({"id": "waited", "type": "bool", "default": False})
    rules["rules"].append({
        "id": "remember-choice", "name": "Remember whether the courier waits",
        "when": {"event": "choice.selected", "filters": {"id": "stay"}},
        "then": [{"type": "flag.set", "target": "waited"}],
    })
    return rules


def document() -> Record:
    return {
        "version": 1,
        "rooms": {"platform": {"interactions": [{"id": "speak", "x": 40, "y": 20, "sequence": "arrival"}],
                               "lighting": {"lights": [{"id": "headlight", "x": 48, "y": 24, "radius": 30}]}}},
        "conversations": {"welcome": {"start": "opening", "nodes": {
            "opening": {"speaker": "Keeper", "text": "Wait for the ferry?", "choices": [
                {"id": "leave", "text": "I should go."},
                {"id": "stay", "text": "I'll wait.", "next": "thanks"},
            ]},
            "thanks": {"speaker": "Keeper", "text": "Somebody should be here.", "next": None},
        }}},
        "sequences": {"arrival": [{"kind": "dialogue", "target": "welcome"},
                                  {"kind": "light", "target": "headlight", "value": 0.6, "seconds": 1.0}]},
    }


class StoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rooms = {"platform": Course("platform", "Ferry platform", 120, 60, engine.Vec2(14, 15), ())}
        self.scenes: dict[str, Record] = {"platform": {"world2d": {"entities": []}}}

    def test_choice_rules_sequence_and_release(self) -> None:
        story = Story.read(document(), Path.cwd(), self.rooms, self.scenes, sheet())
        rules = Mock(spec=StarterRulePlay)
        rules.runtime = RuleRuntime(sheet(), self.scenes, starter="sideview")
        rules.runtime.enter_room("platform")
        rules.visible.return_value = True
        rules.emit.side_effect = lambda event, source, **data: rules.runtime.emit(event, source=source, data=data)
        dispatch, checkpoint = Mock(), Mock()
        player = StoryPlayer(story, rules, dispatch, checkpoint)
        player.open("platform", engine.Scene())
        controls = Controls()

        self.assertEqual(player.near(engine.Vec2(40, 20)), "speak")
        self.assertTrue(player.interact(engine.Vec2(40, 20)))
        self.assertEqual(player.input_context, "sequence")
        self.assertTrue(player.step(0.02, controls))
        self.assertEqual(player.input_context, "dialogue")
        self.assertFalse(player.interact(engine.Vec2(40, 20)))
        for button in (GamepadButton.DPAD_DOWN, GamepadButton.SOUTH, Key.ENTER):
            controls._press(button)
            self.assertTrue(player.step(0.02, controls))
            controls._release(button)
            controls._finish_frame()
        self.assertTrue(rules.runtime.state["variables"]["waited"])
        self.assertEqual(player.input_context, "sequence")
        checkpoint.assert_not_called()
        player.step(0.02, controls)
        dispatch.assert_called_once_with({"kind": "light", "target": "headlight", "value": 0.6, "seconds": 1.0})
        player.step(1.0, controls)
        dispatch.assert_called_with({"kind": "camera", "target": "", "release": True})
        checkpoint.assert_called_once()
        self.assertFalse(player.blocked)

    def test_narrow_dialogue_fits_and_can_be_dismissed(self) -> None:
        draft = document()
        location = draft["rooms"]["platform"]["interactions"][0]
        del location["sequence"]
        location["conversation"] = "welcome"
        draft["conversations"]["welcome"]["nodes"]["opening"]["text"] = "Are you waiting on the ferry? " * 20
        story = Story.read(draft, Path.cwd(), self.rooms, self.scenes, sheet())
        rules = Mock(spec=StarterRulePlay)
        rules.runtime = RuleRuntime(sheet(), self.scenes, starter="sideview")
        rules.visible.return_value = True
        checkpoint = Mock()
        player = StoryPlayer(story, rules, Mock(), checkpoint)
        scene = engine.Scene()
        scene.viewport = Viewport(window_size=(260, 170))
        player.open("platform", scene)
        player.interact(engine.Vec2(40, 20))
        for item in scene.objects:
            if isinstance(item, engine.Label) and item.layout.visible:
                x, y, w, h = item.rectangle(260, 170)
                self.assertGreaterEqual(min(x, y), 0)
                self.assertLessEqual(x + w, 260)
                self.assertLessEqual(y + h, 170)
        controls = Controls()
        controls._press(Key.ESCAPE)
        self.assertTrue(player.step(0.02, controls))
        self.assertFalse(player.blocked)
        checkpoint.assert_not_called()

    def test_rejects_stranded_branch_and_missing_light(self) -> None:
        draft = document()
        draft["conversations"]["welcome"]["nodes"]["thanks"]["next"] = "thanks"
        with self.assertRaisesRegex(ValueError, "thanks: this reachable branch cannot end"):
            Story.read(draft, Path.cwd(), self.rooms, self.scenes, sheet())

        draft = document()
        draft["sequences"]["arrival"][1]["target"] = "unknown"
        with self.assertRaisesRegex(ValueError, "platform/speak.*unknown light"):
            Story.read(draft, Path.cwd(), self.rooms, self.scenes, sheet())

    def test_checkpoints_include_presentation_state(self) -> None:
        session = Mock()
        session.courses = self.rooms
        session.progress = {}
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "game.json").write_text(json.dumps({"rules": "rules.json", "levels": []}), encoding="utf-8")
            (root / "rules.json").write_text(json.dumps(sheet()), encoding="utf-8")
            initial = StarterRulePlay(session, root=root, starter="sideview", save_directory=root)
            initial.room = "platform"
            initial.runtime.enter_room(initial.room)
            extra = {"platform": {"lights": {"headlight": 0.6}, "weather": {"density": 0.7}}}
            initial.checkpoint(engine.Vec2(40, 20), extra=extra)
            loaded = StarterRulePlay(session, root=root, starter="sideview", save_directory=root)
            self.assertEqual(loaded.saved_start, ("platform", engine.Vec2(40, 20)))
            self.assertEqual(loaded.saved_extra, extra)

    def test_presentation_action_preserves_room_and_duration(self) -> None:
        converted = presentation_step({"type": "light.set", "target": "platform/headlight", "value": .7, "ticks": 64})
        self.assertEqual(converted, {"kind": "light", "room": "platform", "target": "headlight", "value": .7,
                                     "seconds": 1.0})


if __name__ == "__main__":
    unittest.main()
