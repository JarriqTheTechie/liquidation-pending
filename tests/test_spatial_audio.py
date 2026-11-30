from array import array
from contextlib import ExitStack
import os
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

import engine
from engine import sdl

from engine import Audio, SpatialVoice, _handles
from engine.audio import _SpatialPlayback
from engine.geometry import Position, Transform


class SpatialTests(TestCase):
    def test_attached_voice_rebinds_and_releases_without_stopping_another_cue(self) -> None:
        examples = Path(__file__).resolve().parents[1] / "engine/example"
        with TemporaryDirectory() as temporary, ExitStack() as session:
            root = Path(temporary)
            copytree(examples / "levels/gates", root / "gates")
            copyfile(examples / "levels/gates.json", root / "level.json")
            copyfile(examples / "assets/selection.wav", root / "gates/sound.wav")
            level = engine.load_scene(root / "level.json")
            audio = Audio()
            session.enter_context(patch.dict(os.environ, SDL_AUDIO_DRIVER="dummy"))
            api = sdl.load()
            api.SDL_Init(sdl.INIT_AUDIO)
            session.callback(api.SDL_Quit)
            device = session.enter_context(patch.object(api, "SDL_OpenAudioDevice", wraps=api.SDL_OpenAudioDevice))
            bind = session.enter_context(patch.object(api, "SDL_BindAudioStream", wraps=api.SDL_BindAudioStream))
            audio._open(level.assets)
            session.callback(audio._close)
            owned = level.attach_voice("left_gate", "Bar", audio, "sound.wav", loop=True)
            separate = audio.play_at("sound.wav", Position(), loop=True)
            cue = audio.play_at("sound.wav", Position())
            audio.play("sound.wav", channel="menu")
            device.assert_called_once()
            self.assertEqual(bind.call_count, 4)
            self.assertEqual(len({invocation.args[0] for invocation in bind.call_args_list}), 1)
            with patch.object(api, "SDL_BindAudioStream", side_effect=RuntimeError("bind failed")):
                with self.assertRaisesRegex(RuntimeError, "bind failed"):
                    audio.play_at("sound.wav", Position())
            self.assertTrue(owned.playing and separate.playing)
            level.assets.reload("barrier.glb")
            self.assertIs(owned.source, level.model("left_gate").part("Bar"))
            level.scene.remove(level.scene.entity("left_gate"))
            self.assertFalse(owned.playing)
            self.assertTrue(separate.playing)
            until = monotonic() + 5
            while cue.playing and monotonic() < until:
                sleep(.01)
            self.assertFalse(cue.playing)

    def test_stereo_samples_follow_distance_pan_rotation_and_volume(self) -> None:
        audio = Audio()
        pose = Transform(position=Position(x=1))
        voice = SpatialVoice(audio, pose, 1, 5, 1)
        playback = _SpatialPlayback(_handles.AudioStream(), array("h", [10000]), 8000, True)
        audio._spatial[voice] = playback

        def stereo() -> list[int]:
            audio._snapshot()
            return list(array("h", playback.block(voice, 1)))

        self.assertEqual(stereo(), [0, 10000])
        pose.position = Position(x=-3)
        self.assertEqual(stereo(), [5000, 0])
        audio.listener = Transform(rotation_y_degrees=180)
        self.assertEqual(stereo(), [0, 5000])
        voice.volume = 0.4
        self.assertEqual(stereo(), [0, 2000])
        pose.position = Position(z=10)
        self.assertEqual(stereo(), [0, 0])
        pose.position = Position()
        self.assertEqual(stereo(), [2828, 2828])
        voice.stop()
        self.assertFalse(voice.playing)
