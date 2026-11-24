"""Named audio channels use sample data and operate independently of the render loop."""

from concurrent.futures import ThreadPoolExecutor
import ctypes as c
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _handles as h, sdl
from engine.assets import AssetDirectory
from engine.audio import Audio


class AudioChannelTests(TestCase):
    def test_close_waits_for_play_while_existing_loop_keeps_refilling(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        pcm = c.create_string_buffer(b"abcd")
        music, cue = h.AudioStream(1), h.AudioStream(2)
        api.SDL_OpenAudioDeviceStream.side_effect = [music, cue]
        decoding, allow_decode, refilled, closing = Event(), Event(), Event(), Event()

        def decode(path: bytes, spec: sdl.AudioSpec, samples: c.c_void_p, length: c.c_uint32) -> bool:
            if path.endswith(b"cue.wav"):
                decoding.set()
                if not allow_decode.wait(5):
                    raise TimeoutError("Test did not release the WAV decoder")
            spec.format, spec.freq, spec.channels = 8, 48000, 1
            samples.value, length.value = c.addressof(pcm), 4
            return True

        def put(stream: h.AudioStream, data: c.c_void_p, size: int) -> bool:
            if stream is music and decoding.is_set():
                refilled.set()
            return True

        def close() -> None:
            closing.set()
            audio._close()

        api.SDL_LoadWAV.side_effect = decode
        api.SDL_PutAudioStreamData.side_effect = put
        api.SDL_GetAudioStreamQueued.return_value = 0
        api.SDL_GetAudioStreamAvailable.return_value = 0
        audio = Audio()
        audio._open(AssetDirectory("."))
        self.addCleanup(audio._close)
        with patch.object(sdl, "load", return_value=api), ThreadPoolExecutor(2) as executor:
            audio.play("music.wav", loop=True, channel="music")
            play = executor.submit(audio.play, "cue.wav", channel="cue")
            try:
                self.assertTrue(decoding.wait(2))
                shutdown = executor.submit(close)
                self.assertTrue(closing.wait(2))
                self.assertTrue(refilled.wait(2))
                self.assertFalse(shutdown.done())
            finally:
                allow_decode.set()
            play.result(timeout=2)
            shutdown.result(timeout=2)
            with self.assertRaises(RuntimeError):
                audio.play("cue.wav")
        self.assertEqual(api.SDL_DestroyAudioStream.call_count, 2)
        api.SDL_DestroyAudioStream.assert_any_call(music)
        api.SDL_DestroyAudioStream.assert_any_call(cue)
        self.assertEqual(api.SDL_free.call_count, 2)

    def test_loop_cache_and_one_shot_cleanup_without_render_ticks(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        pcm = c.create_string_buffer(b"abcd")
        music, cue = h.AudioStream(1), h.AudioStream(2)
        api.SDL_OpenAudioDeviceStream.side_effect = [music, cue]
        refilled, completed = Event(), Event()
        blocks: list[bytes] = []

        def decode(path: bytes, spec: sdl.AudioSpec, samples: c.c_void_p, length: c.c_uint32) -> bool:
            spec.format, spec.freq, spec.channels = 8, 48000, 1
            samples.value, length.value = c.addressof(pcm), 4
            return True

        def put(stream: h.AudioStream, data: c.c_void_p, size: int) -> bool:
            if stream is music:
                blocks.append(c.string_at(data, size))
                if len(blocks) == 2:
                    refilled.set()
            return True

        def destroy(stream: h.AudioStream) -> None:
            if stream is cue:
                completed.set()

        api.SDL_LoadWAV.side_effect = decode
        api.SDL_PutAudioStreamData.side_effect = put
        api.SDL_GetAudioStreamQueued.return_value = 0
        api.SDL_GetAudioStreamAvailable.return_value = 0
        api.SDL_DestroyAudioStream.side_effect = destroy
        audio = Audio()
        audio._open(AssetDirectory("."))
        self.addCleanup(audio._close)
        with patch.object(sdl, "load", return_value=api):
            audio.play("clip.wav", loop=True, channel="ambience")
            audio.play("clip.wav", channel="cue")
            self.assertTrue(refilled.wait(2))
            self.assertTrue(completed.wait(2))
            self.assertEqual(blocks[0], b"abcd" * 3000)
            self.assertEqual(blocks[1], blocks[0])
            api.SDL_LoadWAV.assert_called_once()
            api.SDL_FlushAudioStream.assert_called_once_with(cue)
            audio.stop()
            api.SDL_DestroyAudioStream.assert_called_once_with(cue)
            audio.stop(channel="ambience")
            api.SDL_DestroyAudioStream.assert_called_with(music)
            audio._close()
            self.assertEqual(api.SDL_DestroyAudioStream.call_count, 2)
