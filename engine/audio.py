"""WAV playback on independently mixed SDL streams sharing one session device."""

from __future__ import annotations

from array import array
from contextlib import ExitStack
import ctypes as c
from dataclasses import dataclass
from math import isfinite, sqrt
from pathlib import Path
import sys
from threading import Condition, Lock, Thread
from warnings import warn

from . import _handles as h, sdl
from .assets import AssetDirectory
from .geometry import Position, Transform


_DEFAULT_PLAYBACK_DEVICE = 0xFFFFFFFF


@dataclass(frozen=True, slots=True)
class _Clip:
    spec: sdl.AudioSpec
    data: bytes

    @property
    def low_water(self) -> int:
        # SDL_AudioFormat's low byte is the number of bits per sample.
        return int(self.spec.freq) * int(self.spec.channels) * (int(self.spec.format) & 0xFF) // 8 // 4


@dataclass(slots=True)
class _Voice:
    stream: h.AudioStream
    clip: _Clip
    repeat: bytes | None
    bus: AudioBus


class AudioBus:
    """Project-defined mix group. Both controls also apply to voices already playing."""

    def __init__(self, audio: Audio, name: str) -> None:
        self._audio = audio
        self._name = name
        self._volume = 1.0
        self._muted = False

    @property
    def name(self) -> str:
        return self._name

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        if not 0 <= value <= 1:
            raise ValueError("Bus volume must be between zero and one")
        with self._audio._changed:
            self._apply_gain(0.0 if self._muted else value)
            self._volume = value

    @property
    def muted(self) -> bool:
        return self._muted

    @muted.setter
    def muted(self, value: bool) -> None:
        with self._audio._changed:
            self._apply_gain(0.0 if value else self._volume)
            self._muted = value

    @property
    def _gain(self) -> float:
        return 0.0 if self._muted else self._volume

    def _apply_gain(self, gain: float) -> None:
        audio = self._audio
        api = audio._api
        if api is None or gain == self._gain:
            return
        streams = [v.stream for v in audio._voices.values() if v.bus is self]
        streams.extend(state.stream for voice, state in audio._spatial.items() if voice._bus is self)
        with ExitStack() as rollback:
            for stream in streams:
                api.SDL_SetAudioStreamGain(stream, gain)
                rollback.callback(api.SDL_SetAudioStreamGain, stream, self._gain)
            rollback.pop_all()


class SpatialVoice:
    """One positional playback. Volume is linear from zero to one."""

    def __init__(self, audio: Audio, source: Position | Transform, near: float, far: float, volume: float,
                 *, bus: str | AudioBus = "default") -> None:
        self._audio, self.source = audio, source
        self._bus = audio._resolve_bus(bus)
        self._near, self._far = near, far
        self._volume = volume
        self._gains = (0.0, 0.0)

    @property
    def playing(self) -> bool:
        with self._audio._changed:
            return self in self._audio._spatial

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        if not 0 <= value <= 1:
            raise ValueError("volume must be between zero and one")
        with self._audio._changed:
            self._volume = value

    def stop(self) -> None:
        with self._audio._changed:
            state = self._audio._spatial.pop(self, None)
            if state is not None and self._audio._api is not None:
                self._audio._api.SDL_DestroyAudioStream(state.stream)

    def _snapshot(self, listener: Position, right: Position) -> None:
        source = self.source.to_world(Position()) if isinstance(self.source, Transform) else self.source
        delta = source - listener
        distance = delta.length()
        if not isfinite(distance):
            raise ValueError("Audio positions must be finite")
        gain = min(1.0, max(0.0, (self._far-distance)/(self._far-self._near)))
        pan = min(1.0, max(-1.0, delta.dot(right)/distance)) if distance else 0.0
        self._gains = (gain*sqrt((1-pan)/2), gain*sqrt((1+pan)/2))


@dataclass(slots=True)
class _SpatialPlayback:
    stream: h.AudioStream
    samples: array[int]
    frequency: int
    loop: bool
    cursor: int = 0
    flushed: bool = False

    def block(self, voice: SpatialVoice, frames: int) -> bytes:
        left, right = (gain * voice.volume for gain in voice._gains)
        pcm = array("h")
        while frames and self.cursor < len(self.samples):
            end = min(len(self.samples), self.cursor + frames)
            for sample in self.samples[self.cursor:end]:
                pcm.extend((round(sample*left), round(sample*right)))
            frames -= end - self.cursor
            self.cursor = 0 if self.loop and end == len(self.samples) else end
        return pcm.tobytes()


class Audio:
    def __init__(self) -> None:
        self._assets: AssetDirectory | None = None
        self._api: sdl.SDL | None = None
        self._device = 0
        self.listener: Transform | None = None
        self._camera = Transform()
        self._spatial: dict[SpatialVoice, _SpatialPlayback] = {}
        self._mono: dict[Path, array[int]] = {}
        self._clips: dict[Path, _Clip] = {}
        self._voices: dict[str, _Voice] = {}
        self._buses: dict[str, AudioBus] = {}
        # Serialize playback requests and session teardown while the worker can
        # keep feeding existing streams during another clip's file I/O.
        self._session = Lock()
        self._changed = Condition()
        self._closing = False
        self._worker: Thread | None = None

    def bus(self, name: str) -> AudioBus:
        """Get or create a persistent, case-sensitive bus, even before opening audio."""
        if not name.strip():
            raise ValueError("Audio bus name must not be empty")
        with self._changed:
            if name not in self._buses:
                self._buses[name] = AudioBus(self, name)
            return self._buses[name]

    def _resolve_bus(self, bus: str | AudioBus) -> AudioBus:
        if isinstance(bus, str):
            return self.bus(bus)
        if bus._audio is not self or self.bus(bus.name) is not bus:
            raise ValueError("Pass a bus obtained from this Audio instance")
        return bus

    def _open(self, assets: AssetDirectory, *, unavailable: RuntimeError | None = None) -> None:
        with self._session:
            if self._assets is not None:
                raise RuntimeError("Audio is already attached to a window")
            if unavailable is None:
                api = sdl.load()
                try:
                    device = api.SDL_OpenAudioDevice(_DEFAULT_PLAYBACK_DEVICE, None)
                except RuntimeError as error:
                    unavailable = error
                else:
                    self._api, self._device = api, device
            if unavailable is not None:
                warn(f"Audio playback unavailable for this session: {unavailable}", RuntimeWarning, stacklevel=2)
            self._assets = assets
            self._closing = False

    def _decode(self, api: sdl.SDL, path: Path) -> _Clip:
        if path not in self._clips:
            spec, samples, length = sdl.AudioSpec(), c.c_void_p(), c.c_uint32()
            api.SDL_LoadWAV(str(path).encode("utf-8"), spec, samples, length)
            try:
                if length.value > 2**31 - 1:
                    raise ValueError("Sound exceeds SDL's single submission size")
                self._clips[path] = _Clip(spec, c.string_at(samples, length.value))
            finally:
                api.SDL_free(samples)
        return self._clips[path]

    def _snapshot(self) -> None:
        matrix = (self.listener or self._camera).matrix()
        origin = Position(x=matrix[12], y=matrix[13], z=matrix[14])
        right = Position(x=matrix[0], y=matrix[1], z=matrix[2])
        right = right.scaled(1/right.length())
        with self._changed:
            for voice in self._spatial:
                voice._snapshot(origin, right)

    def play_at(self, filename: str | Path, source: Position | Transform, *, min_distance: float = 1,
                max_distance: float = 20, volume: float = 1, loop: bool = False,
                bus: str | AudioBus = "default") -> SpatialVoice:
        if not (0 <= min_distance < max_distance and isfinite(max_distance) and 0 <= volume <= 1):
            raise ValueError("Expected finite ordered distances and volume between zero and one")
        with self._session:
            if self._assets is None:
                raise RuntimeError("Pass this Audio instance to engine.run() before playing sounds")
            path = self._assets._path(filename)
            voice = SpatialVoice(self, source, min_distance, max_distance, volume, bus=bus)
            api = self._api
            if api is None:
                return voice
            clip = self._decode(api, path)
            format_id = 0x8010 if sys.byteorder == "little" else 0x9010
            if path not in self._mono:
                data, size = c.c_void_p(), c.c_int()
                api.SDL_ConvertAudioSamples(clip.spec, c.cast(c.c_char_p(clip.data), c.c_void_p), len(clip.data),
                                            sdl.AudioSpec(format_id, 1, clip.spec.freq), data, size)
                try:
                    self._mono[path] = array("h", c.string_at(data, size.value))
                finally:
                    api.SDL_free(data)
            if not self._mono[path]:
                raise ValueError("Cannot spatialize an empty sound")
            with self._changed, ExitStack() as pending:
                stereo = sdl.AudioSpec(format_id, 2, clip.spec.freq)
                stream = api.SDL_CreateAudioStream(stereo, stereo)
                pending.callback(api.SDL_DestroyAudioStream, stream)
                api.SDL_SetAudioStreamGain(stream, voice._bus._gain)
                state = _SpatialPlayback(stream, self._mono[path], clip.spec.freq, loop)
                self._spatial[voice] = state
                pending.callback(self._spatial.pop, voice)
                self._snapshot()
                self._feed(api, voice, state)
                api.SDL_BindAudioStream(self._device, stream)
                self._start_worker(api)
                pending.pop_all()
            return voice

    def _start_worker(self, api: sdl.SDL) -> None:
        if self._worker is None:
            worker = Thread(target=self._service, args=(api,), name="engine-audio", daemon=True)
            worker.start()
            self._worker = worker
        self._changed.notify()

    def _feed(self, api: sdl.SDL, voice: SpatialVoice, state: _SpatialPlayback) -> bool:
        queued = api.SDL_GetAudioStreamQueued(state.stream)
        if queued < 0:
            raise RuntimeError(api.SDL_GetError().decode(errors="replace"))
        if state.flushed:
            remaining = api.SDL_GetAudioStreamAvailable(state.stream)
            if remaining < 0:
                raise RuntimeError(api.SDL_GetError().decode(errors="replace"))
            return bool(queued or remaining)
        frames = max(1, state.frequency // 12 - queued // 4)
        if queued < state.frequency // 6:
            block = state.block(voice, frames)
            api.SDL_PutAudioStreamData(state.stream, c.cast(c.c_char_p(block), c.c_void_p), len(block))
            if state.cursor == len(state.samples):
                api.SDL_FlushAudioStream(state.stream)
                state.flushed = True
        return True

    def play(self, filename: str | Path, *, loop: bool = False, channel: str = "default",
             bus: str | AudioBus = "default") -> None:
        """Start a WAV, replacing this channel only after successful submission."""
        with self._session:
            if self._assets is None:
                raise RuntimeError("Pass this Audio instance to engine.run() before playing sounds")
            mix = self._resolve_bus(bus)
            path = self._assets._path(filename)
            api = self._api
            if api is None:
                return
            clip = self._decode(api, path)
            block = clip.data
            if loop:
                if not block:
                    raise ValueError("Cannot loop an empty sound")
                # Concatenate whole short clips so even a one-sample loop plays continuously.
                copies = max(1, (clip.low_water + len(block) - 1) // len(block))
                block *= copies
            with self._changed, ExitStack() as pending:
                stream = api.SDL_CreateAudioStream(clip.spec, clip.spec)
                pending.callback(api.SDL_DestroyAudioStream, stream)
                api.SDL_SetAudioStreamGain(stream, mix._gain)
                api.SDL_PutAudioStreamData(stream, c.cast(c.c_char_p(block), c.c_void_p), len(block))
                if not loop:
                    api.SDL_FlushAudioStream(stream)
                api.SDL_BindAudioStream(self._device, stream)
                self._start_worker(api)
                old = self._voices.get(channel)
                self._voices[channel] = _Voice(stream, clip, block if loop else None, mix)
                self._changed.notify()
                pending.pop_all()
                if old is not None:
                    api.SDL_DestroyAudioStream(old.stream)

    def _service(self, api: sdl.SDL) -> None:
        with self._changed:
            while True:
                self._changed.wait_for(lambda: self._closing or bool(self._voices or self._spatial))
                if self._closing:
                    return
                # Buffer enough whole samples to tolerate scheduling jitter. An idle
                # session sleeps until its next play or close.
                self._changed.wait(timeout=0.025)
                if self._closing:
                    return
                for handle, state in tuple(self._spatial.items()):
                    try:
                        if self._feed(api, handle, state):
                            continue
                    except RuntimeError as error:
                        warn(f"Spatial voice: {error}", RuntimeWarning)
                    handle.stop()
                for name, voice in tuple(self._voices.items()):
                    try:
                        queued = api.SDL_GetAudioStreamQueued(voice.stream)
                        if queued < 0:
                            raise RuntimeError(api.SDL_GetError().decode(errors="replace"))
                        if voice.repeat is not None:
                            if queued <= voice.clip.low_water:
                                api.SDL_PutAudioStreamData(voice.stream, c.cast(c.c_char_p(voice.repeat), c.c_void_p),
                                                           len(voice.repeat))
                            continue
                        if queued:
                            continue
                        available = api.SDL_GetAudioStreamAvailable(voice.stream)
                        if available < 0:
                            raise RuntimeError(api.SDL_GetError().decode(errors="replace"))
                        if available:
                            continue
                    except RuntimeError as error:
                        warn(f"Audio channel {name!r}: {error}", RuntimeWarning)
                    api.SDL_DestroyAudioStream(voice.stream)
                    del self._voices[name]

    def stop(self, *, channel: str = "default") -> None:
        with self._changed:
            voice = self._voices.pop(channel, None)
            if voice is not None and self._api is not None:
                self._api.SDL_DestroyAudioStream(voice.stream)

    def _close(self) -> None:
        with self._session:
            with self._changed:
                self._closing = True
                self._changed.notify()
            if self._worker is not None:
                self._worker.join()
                self._worker = None
            for name in tuple(self._voices):
                self.stop(channel=name)
            for handle in tuple(self._spatial):
                handle.stop()
            if self._api is not None:
                self._api.SDL_CloseAudioDevice(self._device)
                self._device = 0
            self._mono.clear()
            self._clips.clear()
            self._assets = self._api = None
