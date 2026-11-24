from enum import Enum, auto
from unittest import TestCase

import engine
from engine.animation import AnimationPlayer, TransformClip, TransformKey
from engine.geometry import Position, Scale, Transform
from engine.input import ActionMap, AxisBinding, GamepadButton, InputFrame, Key, Stick, StickSource


class Action(Enum):
    MOVE = auto()
    JUMP = auto()


class AnimationInputTests(TestCase):
    def test_partial_stick_diagonals_and_live_rebinding(self) -> None:
        actions = ActionMap({Action.JUMP: Key.SPACE}, axes={Action.MOVE: AxisBinding()})
        controls = actions.controls
        partial = Stick(0.18, -0.36)
        InputFrame(left_stick=partial).apply(controls)
        self.assertEqual(actions.axis(Action.MOVE), partial)
        InputFrame(held=frozenset({Key.W, Key.D}), left_stick=partial).apply(controls)
        diagonal = actions.axis(Action.MOVE)
        self.assertAlmostEqual(diagonal.x, 2 ** -0.5)
        self.assertAlmostEqual(diagonal.y, 2 ** -0.5)
        actions.rebind_axis(Action.MOVE, AxisBinding(left=Key.LEFT, right=Key.RIGHT, down=Key.DOWN, up=Key.UP,
                                                     stick=StickSource.RIGHT))
        InputFrame(held=frozenset({Key.W}), right_stick=partial).apply(controls)
        self.assertEqual(actions.axis(Action.MOVE), partial)
        InputFrame(held=frozenset({Key.LEFT})).apply(controls)
        self.assertEqual(actions.axis(Action.MOVE), Stick(x=-1))
        actions.rebind(Action.JUMP, GamepadButton.SOUTH)
        InputFrame(held=frozenset({GamepadButton.SOUTH})).apply(controls)
        self.assertTrue(actions.pressed(Action.JUMP))
        self.assertIs(controls, actions.keyboard)

    def test_clip_boundaries_controls_and_simulated_ticks(self) -> None:
        target = Transform()
        clip = TransformClip([TransformKey(seconds=0), TransformKey(seconds=0.5, position=Position(y=2)),
                              TransformKey(seconds=1, position=Position(y=6), rotation_y_degrees=360, scale=Scale(z=3))])
        player = AnimationPlayer(clip, target)
        player.play()
        player.update(0.75)
        self.assertEqual((target.position.y, target.rotation_y_degrees, target.scale.z), (4, 180, 2))
        player.pause()
        player.update(10)
        self.assertEqual(player.time, 0.75)
        player.reverse()
        player.update(0.25)
        self.assertEqual(target.position.y, 2)
        player.update(10)
        self.assertFalse(player.playing)
        self.assertEqual(player.time, 0)
        player.reverse()
        player.loop = True
        engine.run_headless(scene=engine.Scene(on_update=player.update), fixed_step=engine.FixedStep(hz=4), ticks=11)
        self.assertEqual(player.time, 0.75)
        player.reverse()
        player.update(3.25)
        self.assertEqual(player.time, 0.5)
        self.assertEqual(target.position.y, 2)
        player.loop = False
        player.reverse()
        player.update(10)
        self.assertFalse(player.playing)
        self.assertEqual(target.position.y, 6)
        with self.assertRaises(ValueError):
            player.update(float("nan"))
        with self.assertRaises(ValueError):
            TransformClip([TransformKey(seconds=0), TransformKey(seconds=1, scale=Scale(z=-1))])
        with self.assertRaises(ValueError):
            TransformClip([TransformKey(seconds=0), TransformKey(seconds=0)])
