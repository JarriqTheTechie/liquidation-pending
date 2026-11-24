"""Keyframed local transforms driven by simulation time."""

from abc import ABC, abstractmethod
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from math import acos, copysign, cos, hypot, isfinite, radians, sin
from typing import TYPE_CHECKING, Literal, Protocol

from .geometry import Position, Scale, Transform

if TYPE_CHECKING:
    from .scene import ModelInstance


@dataclass(frozen=True, slots=True)
class AnimationEvent:
    """A named marker at a clip-local time in seconds."""

    name: str
    seconds: float

    def __post_init__(self) -> None:
        if not self.name.strip() or not isfinite(self.seconds) or self.seconds < 0:
            raise ValueError("A clip event needs a name and a finite, nonnegative time")


def _ordered_events(events: Sequence[AnimationEvent], duration: float) -> tuple[AnimationEvent, ...]:
    markers = tuple(sorted(events, key=lambda marker: marker.seconds))
    if markers and markers[-1].seconds > duration:
        raise ValueError("Event time exceeds clip duration")
    return markers


class _MovingCharacter(Protocol):
    @property
    def relative_planar_speed(self) -> float: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Locomotion:
    """Select looping model clips using the controller's resolved speed in meters per second."""

    idle: str
    walk: str
    run: str
    walk_speed: float = 0.01
    run_speed: float = 3.0
    fade_seconds: float = 0.15

    def __post_init__(self) -> None:
        if not 0 < self.walk_speed < self.run_speed or not isfinite(self.run_speed):
            raise ValueError("Expected positive, increasing finite walk and run thresholds")
        if not isfinite(self.fade_seconds) or self.fade_seconds < 0:
            raise ValueError("Fade duration must be finite and nonnegative")

    def update(self, model: "ModelInstance", character: _MovingCharacter) -> None:
        """Call once after character.step(). The scene advances the selected clip."""
        speed = character.relative_planar_speed
        if speed >= self.run_speed:
            name = self.run
        elif speed >= self.walk_speed:
            name = self.walk
        else:
            name = self.idle
        if model.playback is None or model.playback.name != name:
            model.crossfade(name, seconds=self.fade_seconds, loop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class TransformKey:
    seconds: float
    position: Position = Position()
    rotation_y_degrees: float = 0
    pitch_degrees: float = 0
    roll_degrees: float = 0
    scale: Scale = Scale()

    def __post_init__(self) -> None:
        if self.seconds < 0 or not all(map(isfinite, (self.seconds, self.position.x, self.position.y, self.position.z,
                                                       self.rotation_y_degrees, self.pitch_degrees, self.roll_degrees))):
            raise ValueError("Expected a nonnegative key time and a finite transform")


@dataclass(frozen=True, slots=True, init=False)
class TransformClip:
    keys: tuple[TransformKey, ...]
    events: tuple[AnimationEvent, ...]
    _times: tuple[float, ...] = field(repr=False)

    def __init__(self, keys: Sequence[TransformKey], *, events: Sequence[AnimationEvent] = ()) -> None:
        frames = tuple(keys)
        if len(frames) < 2 or frames[0].seconds != 0:
            raise ValueError("A clip needs at least two keys and must start at zero seconds")
        for a, b in zip(frames, frames[1:]):
            if a.seconds >= b.seconds:
                raise ValueError("Key times must increase")
            if any((x < 0) != (y < 0) for x, y in ((a.scale.x, b.scale.x), (a.scale.y, b.scale.y),
                                                    (a.scale.z, b.scale.z))):
                raise ValueError("Animated scale cannot pass through zero")
        object.__setattr__(self, "keys", frames)
        object.__setattr__(self, "_times", tuple(key.seconds for key in frames))
        object.__setattr__(self, "events", _ordered_events(events, self.duration))

    @property
    def duration(self) -> float:
        return self._times[-1]

    def sample(self, seconds: float, target: Transform) -> None:
        if not 0 <= seconds <= self.duration:
            raise ValueError("Sample time must be within the clip")
        i = min(bisect_right(self._times, seconds), len(self.keys) - 1)
        a, b = self.keys[i - 1:i + 1]
        t = (seconds - a.seconds) / (b.seconds - a.seconds)

        def lerp(start: float, end: float) -> float:
            return start * (1 - t) + end * t

        target.position = Position(x=lerp(a.position.x, b.position.x), y=lerp(a.position.y, b.position.y),
                                   z=lerp(a.position.z, b.position.z))
        target.rotation_y_degrees = lerp(a.rotation_y_degrees, b.rotation_y_degrees)
        target.pitch_degrees = lerp(a.pitch_degrees, b.pitch_degrees)
        target.roll_degrees = lerp(a.roll_degrees, b.roll_degrees)
        target.scale = Scale(x=lerp(a.scale.x, b.scale.x), y=lerp(a.scale.y, b.scale.y), z=lerp(a.scale.z, b.scale.z))


type _Path = Literal["translation", "rotation", "scale"]
type _Values = tuple[float, ...]


def _rotation_between(a: _Values, b: _Values, fraction: float) -> _Values:
    dot = sum(x*y for x, y in zip(a, b, strict=True))
    if dot < 0:
        b = tuple(-v for v in b)
        dot = -dot
    left, right = 1 - fraction, fraction
    if dot < 0.9995:
        angle = acos(dot)
        left, right = sin(left * angle) / sin(angle), sin(right * angle) / sin(angle)
    result = tuple(left*x + right*y for x, y in zip(a, b, strict=True))
    length = hypot(*result)
    return tuple(v / length for v in result)


@dataclass(frozen=True, slots=True)
class _NodeTrack:
    node: int
    path: _Path
    interpolation: Literal["STEP", "LINEAR"]
    times: tuple[float, ...]
    values: tuple[_Values, ...]

    def sample(self, seconds: float, target: Transform) -> None:
        i = max(0, bisect_right(self.times, seconds) - 1)
        value = self.values[i]
        if self.interpolation == "LINEAR" and seconds > self.times[i] and i+1 < len(self.times):
            t = (seconds - self.times[i]) / (self.times[i+1] - self.times[i])
            end = self.values[i+1]
            if self.path == "rotation":
                value = _rotation_between(value, end, t)
            else:
                value = tuple(a*(1-t) + b*t for a, b in zip(value, end, strict=True))
        if self.path == "rotation":
            target._set_rotation_quaternion(*value)
        elif self.path == "translation":
            target.position = Position(x=value[0], y=value[1], z=value[2])
        else:
            target.scale = Scale(x=value[0], y=value[1], z=value[2])


@dataclass(frozen=True, slots=True)
class _ModelClip:
    name: str
    duration: float
    tracks: tuple[_NodeTrack, ...]
    events: tuple[AnimationEvent, ...] = ()


class _Playback(ABC):
    def __init__(self, *, loop: bool) -> None:
        self.loop = loop
        self._time = 0.0
        self._direction = 1
        self._playing = False
        self._crossed: tuple[AnimationEvent, ...] = ()

    @property
    @abstractmethod
    def _markers(self) -> tuple[AnimationEvent, ...]: ...

    @property
    def events(self) -> tuple[AnimationEvent, ...]:
        """Markers crossed by the latest update, in travel order. Seeking clears them."""
        return self._crossed

    @property
    @abstractmethod
    def duration(self) -> float: ...

    @abstractmethod
    def _sample(self, seconds: float) -> None: ...

    @property
    def time(self) -> float:
        return self._time

    @property
    def playing(self) -> bool:
        return self._playing

    def seek(self, seconds: float) -> None:
        if not 0 <= seconds <= self.duration:
            raise ValueError("Sample time must be within the clip")
        self._sample(seconds)
        self._time = seconds
        self._crossed = ()

    def play(self) -> None:
        if self._direction > 0 and self.time == self.duration:
            self.seek(0)
        elif self._direction < 0 and self.time == 0:
            self.seek(self.duration)
        else:
            self.seek(self.time)
        self._playing = self.duration > 0

    def pause(self) -> None:
        self._playing = False

    def reverse(self) -> None:
        self._direction *= -1
        self.play()

    def update(self, seconds: float) -> None:
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("Elapsed time must be finite and nonnegative")
        if not self._playing or seconds == 0:
            self._crossed = ()
            return
        start = self.time
        time = start + self._direction * seconds
        completed = 0.0
        if self.loop:
            # Use the same quotient and remainder for the marker intervals and pose.
            completed, time = divmod(time, self.duration)
        elif time <= 0 or time >= self.duration:
            time = min(self.duration, max(0.0, time))
            self.pause()
        self.seek(time)
        markers = self._markers
        if not markers:
            return
        cycles = int(completed)
        if self._direction > 0:
            if self.loop and start == self.duration:
                start, cycles = 0, cycles - 1
            if cycles:
                self._crossed = (tuple(m for m in markers if start < m.seconds) + markers * (cycles - 1)
                                 + tuple(m for m in markers if m.seconds <= time))
            else:
                self._crossed = tuple(m for m in markers if start < m.seconds <= time)
        else:
            backward = tuple(reversed(markers))
            # Crossing zero emits the outgoing start and the incoming end, in that order.
            if self.loop:
                cycles = -cycles + int(time == 0) - int(start == 0)
                start = start or self.duration
                time = time or self.duration
            if cycles:
                self._crossed = (tuple(m for m in backward if m.seconds < start) + backward * (cycles - 1)
                                 + tuple(m for m in backward if time <= m.seconds))
            else:
                self._crossed = tuple(m for m in backward if time <= m.seconds < start)


class AnimationPlayer(_Playback):
    """Playback state for one Python-authored transform clip."""

    def __init__(self, clip: TransformClip, target: Transform, *, loop: bool = False) -> None:
        self.clip = clip
        self.target = target
        super().__init__(loop=loop)

    @property
    def duration(self) -> float:
        return self.clip.duration

    @property
    def _markers(self) -> tuple[AnimationEvent, ...]:
        return self.clip.events

    def _sample(self, seconds: float) -> None:
        self.clip.sample(seconds, self.target)


def _pose_quaternion(pose: Transform) -> _Values:
    yaw, pitch, roll = (radians(x)/2 for x in (pose.rotation_y_degrees, -pose.pitch_degrees, pose.roll_degrees))
    cy, sy, cp, sp, cr, sr = cos(yaw), sin(yaw), cos(pitch), sin(pitch), cos(roll), sin(roll)
    return (cy*sp*cr+sy*cp*sr, sy*cp*cr-cy*sp*sr, cy*cp*sr-sy*sp*cr, cy*cp*cr+sy*sp*sr)


@dataclass(slots=True)
class _Fade:
    source: "ModelAnimationPlayer"
    destination: list[Transform]
    channels: set[tuple[int, _Path]]
    duration: float
    elapsed: float = 0.


class ModelAnimationPlayer(_Playback):
    """Control the current clip on one model placement. The scene advances it each tick."""

    def __init__(self, clip: _ModelClip, poses: Sequence[Transform], *, loop: bool = False) -> None:
        self._fade: _Fade | None = None
        self._clip = clip
        self._poses = poses
        super().__init__(loop=loop)

    @property
    def duration(self) -> float:
        return self._clip.duration

    @property
    def _markers(self) -> tuple[AnimationEvent, ...]:
        return self._clip.events

    @property
    def name(self) -> str:
        return self._clip.name

    def _sample(self, seconds: float) -> None:
        fade = self._fade
        targets = fade.destination if fade else self._poses
        for track in self._clip.tracks:
            track.sample(seconds, targets[track.node])
        if fade:
            t = min(1., fade.elapsed/fade.duration)
            for node, path in fade.channels:
                a, b, out = fade.source._poses[node], targets[node], self._poses[node]
                if path == "translation":
                    out.position = a.position.scaled(1-t) + b.position.scaled(t)
                elif path == "scale":
                    # A reflection switches handedness without passing through a singular transform.
                    def scale(start: float, end: float) -> float:
                        return copysign((1-t)*abs(start) + t*abs(end), start if t < .5 else end)
                    out.scale = Scale(x=scale(a.scale.x, b.scale.x), y=scale(a.scale.y, b.scale.y),
                                      z=scale(a.scale.z, b.scale.z))
                else:
                    out._set_rotation_quaternion(*_rotation_between(_pose_quaternion(a), _pose_quaternion(b), t))

    def update(self, seconds: float) -> None:
        fade = self._fade
        if fade and self.playing:
            fade.source.update(seconds)
            fade.elapsed = min(fade.duration, fade.elapsed + seconds)
            if self.duration:
                super().update(seconds)
            else:
                self._playing = False
            self._sample(self.time)
            if fade.elapsed >= fade.duration:
                self._fade = None
            else:
                self._playing = True
        else:
            super().update(seconds)

    def _crossfade(self, clip: _ModelClip, rest: Sequence[Transform], seconds: float, loop: bool) -> None:
        source = ModelAnimationPlayer(self._clip, [replace(pose) for pose in self._poses], loop=self.loop)
        source._time, source._direction = self.time, self._direction
        source._playing = self.playing and self._fade is None
        channels = {(track.node, track.path) for track in (*self._clip.tracks, *clip.tracks)}
        if self._fade:
            channels.update(self._fade.channels)
        self._select(clip, rest, loop)
        self._fade = _Fade(source, [replace(pose) for pose in rest], channels, seconds)
        self.play()
        self._playing = True

    def _select(self, clip: _ModelClip, rest: Sequence[Transform], loop: bool) -> None:
        channels = self._fade.channels if self._fade else {(t.node, t.path) for t in self._clip.tracks}
        self._fade = None
        for node, path in channels:
            pose, original = self._poses[node], rest[node]
            if path == "translation":
                pose.position = original.position
            elif path == "scale":
                pose.scale = original.scale
            else:
                pose.rotation_y_degrees = original.rotation_y_degrees
                pose.pitch_degrees = original.pitch_degrees
                pose.roll_degrees = original.roll_degrees
        self._clip = clip
        self._direction = 1
        self._time = 0.0
        self.loop = loop
