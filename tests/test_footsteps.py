from contextlib import ExitStack
from dataclasses import dataclass, replace
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import engine
from engine import sdl
from engine.animation import AnimationEvent, AnimationPlayer, TransformClip, TransformKey
from engine.example.footstep_workshop import FootstepCourse
from engine.geometry import Position, Transform
from engine.input import Key


ASSETS = Path(__file__).resolve().parents[1] / "engine/example/assets"


class ClipEventTests(TestCase):
    def test_wrap_reverse_and_endpoints_in_playback_order(self) -> None:
        keys = [TransformKey(seconds=0), TransformKey(seconds=1)]
        left, right = AnimationEvent("left", .25), AnimationEvent("right", .75)
        player = AnimationPlayer(TransformClip(keys, events=[right, left]), Transform(), loop=True)
        player.seek(.5)
        player.play()
        player.update(.75)
        self.assertEqual(player.events, (right, left))
        player.update(.25)
        self.assertEqual(player.events, ())
        player.reverse()
        player.update(2)
        self.assertEqual(player.events, (left, right, left, right))
        player.pause()
        player.update(1)
        self.assertEqual(player.events, ())

        start, end = AnimationEvent("start", 0), AnimationEvent("end", 1)
        boundary = AnimationPlayer(TransformClip(keys, events=[start, end]), Transform(), loop=True)
        boundary.play()
        boundary.update(1)
        self.assertEqual(boundary.events, (end, start))
        boundary.reverse()
        boundary.update(1)
        self.assertEqual(boundary.events, (start, end))
        boundary.seek(.8)
        self.assertEqual(boundary.events, ())
        boundary.loop = False
        boundary.update(2)
        self.assertEqual(boundary.events, (start,))
        self.assertFalse(boundary.playing)
        with self.assertRaises(ValueError):
            TransformClip(keys, events=[AnimationEvent("late", 1.01)])

    def test_fractional_duration_uses_the_playback_clock_at_a_seam(self) -> None:
        end = AnimationEvent("end", .1)
        clip = TransformClip([TransformKey(seconds=0), TransformKey(seconds=.1)], events=[end])
        player = AnimationPlayer(clip, Transform(), loop=True)
        player.play()
        player.update(1)
        first = player.events
        player.update(.001)
        self.assertEqual(first + player.events, (end,) * 10)

    def test_imported_markers_belong_to_placement_and_destination_clip(self) -> None:
        assets = engine.AssetDirectory(ASSETS)
        model = engine.Model("walker.glb")
        scene = engine.Scene([model, model])
        first, second = (scene.model(entity, assets) for entity in scene.entities)
        left, right = AnimationEvent("left", .25), AnimationEvent("right", .75)
        player = first.play("Walk", loop=True)
        first.set_clip_events("Walk", [left, right])
        with self.assertRaises(ValueError):
            first.set_clip_events("Walk", [AnimationEvent("outside", 1.5)])
        other = second.play("Walk", loop=True)
        player.seek(.5)
        scene._advance_animations(.75)
        self.assertEqual(player.events, (right, left))
        self.assertEqual(other.events, ())
        first.crossfade("Idle", seconds=.5, loop=True)
        scene._advance_animations(.5)
        self.assertEqual(player.events, ())
        first.crossfade("Walk", seconds=.5, loop=True)
        scene._advance_animations(.25)
        self.assertEqual(player.events, (left,))


@dataclass
class MovingCharacter:
    relative_planar_speed: float


class LocomotionTests(TestCase):
    def test_project_clip_names_thresholds_and_continuous_playback(self) -> None:
        assets = engine.AssetDirectory(ASSETS)
        source = assets._model("walker.glb")
        clips = tuple(replace(source.clips[1], name=name) for name in ("Rest", "Stroll", "Sprint"))
        actor = engine.ModelInstance(engine.Model("walker.glb"), source.layout, clips)
        mapping = engine.Locomotion(idle="Rest", walk="Stroll", run="Sprint", walk_speed=.1, run_speed=4)
        motion = MovingCharacter(0)
        for speed, name in ((0, "Rest"), (.1, "Stroll"), (3.9, "Stroll"), (4, "Sprint"), (0, "Rest")):
            motion.relative_planar_speed = speed
            mapping.update(actor, motion)
            player = actor.playback
            assert player is not None
            self.assertEqual(player.name, name)
            self.assertTrue(player.loop)
            player.update(.125)
            self.assertEqual(player.time, .25 if speed == 3.9 else .125)


class BusTests(TestCase):
    def test_live_and_future_streams_retain_independent_gains(self) -> None:
        audio = engine.Audio()
        effects = audio.bus("Effects")
        self.assertIs(effects, audio.bus("Effects"))
        with self.assertRaises(ValueError):
            effects.volume = float("nan")
        with ExitStack() as session:
            session.enter_context(patch.dict(os.environ, SDL_AUDIO_DRIVER="dummy"))
            api = sdl.load()
            api.SDL_Init(sdl.INIT_AUDIO)
            session.callback(api.SDL_Quit)
            audio._open(engine.AssetDirectory(ASSETS))
            session.callback(audio._close)
            audio.bus("Music").volume = .5
            audio.play("footsteps/music.wav", channel="music", loop=True, bus="Music")
            first = audio.play_at("footsteps/wood.wav", Position(), loop=True, bus=effects)
            second = audio.play_at("footsteps/metal.wav", Position(), loop=True, bus="Effects")
            effects.volume = .25
            third = audio.play_at("footsteps/wood.wav", Position(), loop=True, bus=effects)

            def check(gain: float) -> None:
                with audio._changed:
                    for voice in (first, second, third):
                        self.assertEqual(api.SDL_GetAudioStreamGain(audio._spatial[voice].stream), gain)
                    self.assertEqual(api.SDL_GetAudioStreamGain(audio._voices["music"].stream), .5)

            check(.25)
            effects.muted = True
            check(0)
            effects.volume = .125
            check(0)
            # A channel created on an already muted bus starts muted.
            audio.play("footsteps/wood.wav", channel="flat", loop=True, bus=effects)
            self.assertEqual(api.SDL_GetAudioStreamGain(audio._voices["flat"].stream), 0)
            effects.muted = False
            check(.125)
            self.assertEqual(api.SDL_GetAudioStreamGain(audio._voices["flat"].stream), .125)


class FootstepWorkshopTests(TestCase):
    def test_contact_at_each_footfall_wall_stop_and_platform_idle(self) -> None:
        course = FootstepCourse()
        frames: list[tuple[str | None, Position, str]] = []
        played: list[tuple[str | Path, str | None, engine.AudioBus, bool]] = []

        def footfall(filename: str | Path, source: Position, *, bus: engine.AudioBus) -> None:
            played.append((filename, course.character.ground_surface, bus, bus.muted))

        def inputs(tick: int) -> engine.InputFrame:
            if tick == 120:
                return engine.InputFrame(held=frozenset((Key.D, Key.E)))
            return engine.InputFrame(held=frozenset((Key.D,)) if tick < 300 else frozenset())

        def tick(seconds: float) -> None:
            before = len(played)
            course.update(seconds)
            player = course.actor.playback
            assert player is not None
            frames.append((course.character.ground_surface, course.character.position, player.name))
            self.assertEqual(len(played) - before, len(player.events))
            for _, surface, _, _ in played[before:]:
                self.assertEqual(surface, course.character.ground_surface)

        course.level.scene.on_update = tick
        with patch.object(course.audio, "play") as music, patch.object(course.audio, "play_at", side_effect=footfall):
            engine.run_headless(scene=course.level, ticks=360, controls=course.actions.controls, inputs=inputs,
                                fixed_step=engine.FixedStep(hz=60))
        music.assert_called_once_with("footsteps/music.wav", channel="score", bus="Music", loop=True)
        self.assertFalse(course.audio.bus("Music").muted)
        surfaces = [surface for _, surface, _, _ in played]
        crossing = surfaces.index("metal")
        self.assertGreater(crossing, 0)
        self.assertEqual(surfaces[:crossing], ["wood"] * crossing)
        self.assertEqual(surfaces[crossing:], ["metal"] * (len(surfaces) - crossing))
        for filename, surface, bus, _ in played:
            self.assertEqual(filename, f"footsteps/{surface}.wav")
            self.assertIs(bus, course.effects)
        self.assertTrue(played[-1][3])
        self.assertEqual(frames[290][2], "Idle")  # D is still held against the end wall.
        self.assertTrue(all(name == "Idle" and surface == "metal" for surface, _, name in frames[300:]))
        self.assertGreater(abs(frames[359][1].z - frames[300][1].z), .1)
