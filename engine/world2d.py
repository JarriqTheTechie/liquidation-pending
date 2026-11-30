"""World-space graphics in logical pixels, with positive X right and positive Y down."""

from dataclasses import dataclass, field
from collections.abc import Callable, Mapping, Sequence
from math import cos, isfinite, radians, sin
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from .assets import TextureData
from .vector import VectorArtwork
from .geometry import Color, WHITE
from .input import PointerPosition, Viewport
from .mesh_builder import AtlasRegion

if TYPE_CHECKING:
    from .animation2d import AnimationController2D
    from .tiles import TileLayer


type ArtProfile = Literal["pixel-art", "hand-painted", "vector"]
type SpriteSampling = Literal["inherit", "nearest", "linear"]


def art_profile(value: object) -> ArtProfile:
    if value not in ("pixel-art", "hand-painted", "vector"):
        raise ValueError(f"Unknown 2D art profile {value!r}")
    return value


def sprite_sampling(value: object) -> SpriteSampling:
    if value not in ("inherit", "nearest", "linear"):
        raise ValueError(f"Unknown 2D sampling mode {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class Vec2:
    x: float = 0
    y: float = 0

    def __post_init__(self) -> None:
        if not (isfinite(self.x) and isfinite(self.y)):
            raise ValueError("2D coordinates must be finite")

    def __add__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x - other.x, self.y - other.y)

    def scaled(self, factor: float) -> "Vec2":
        return Vec2(self.x * factor, self.y * factor)

    def __mul__(self, factor: float) -> "Vec2":
        return self.scaled(factor)


type Affine2D = tuple[float, float, float, float, float, float]


@dataclass(slots=True, eq=False, kw_only=True)
class Transform2D:
    """A live local scale, clockwise rotation and translation relative to a parent."""

    position: Vec2 = Vec2()
    rotation_degrees: float = 0
    scale: Vec2 = Vec2(1, 1)
    parent: "Transform2D | None" = None

    def world_matrix(self) -> Affine2D:
        a, b, c, d, x, y = 1., 0., 0., 1., 0., 0.
        node: Transform2D | None = self
        visited: set[Transform2D] = set()
        while node is not None:
            if node in visited:
                raise ValueError("Transform2D parent cycle")
            visited.add(node)
            if not isfinite(node.rotation_degrees) or not (node.scale.x and node.scale.y):
                raise ValueError("Transform2D requires finite rotation and nonzero scale")
            angle = radians(node.rotation_degrees)
            co, si = cos(angle), sin(angle)
            p, q = co * node.scale.x, si * node.scale.x
            r, s = -si * node.scale.y, co * node.scale.y
            a, b, c, d, x, y = (p*a + r*b, q*a + s*b, p*c + r*d, q*c + s*d,
                                p*x + r*y + node.position.x, q*x + s*y + node.position.y)
            node = node.parent
        return a, b, c, d, x, y

    def transform_point(self, point: Vec2) -> Vec2:
        a, b, c, d, x, y = self.world_matrix()
        return Vec2(a * point.x + c * point.y + x, b * point.x + d * point.y + y)

    def inverse_transform_point(self, point: Vec2) -> Vec2:
        a, b, c, d, x, y = self.world_matrix()
        dx, dy = point.x - x, point.y - y
        det = a*d - b*c
        if not det:
            raise ValueError("Transform2D is singular")
        return Vec2((d*dx - c*dy) / det, (a*dy - b*dx) / det)


@dataclass(slots=True, kw_only=True)
class Camera2D:
    """Position is the top-left world point. Zoom 1 shows one world pixel per window pixel."""

    position: Vec2 = Vec2()
    zoom: float = 1.

    def __post_init__(self) -> None:
        self._check_zoom()

    def _check_zoom(self) -> None:
        if not (isfinite(self.zoom) and self.zoom > 0):
            raise ValueError("Camera2D zoom must be finite and positive")

    def world_to_screen(self, point: Vec2, viewport: Viewport) -> PointerPosition:
        """Return logical window coordinates, independent of the display pixel density."""
        self._check_zoom()
        return PointerPosition(x=(point.x - self.position.x) * self.zoom,
                               y=(point.y - self.position.y) * self.zoom)

    def screen_to_world(self, point: PointerPosition, viewport: Viewport) -> Vec2:
        self._check_zoom()
        return Vec2(point.x / self.zoom + self.position.x, point.y / self.zoom + self.position.y)


MAX_LIGHTS_2D = 8


@dataclass(frozen=True, slots=True)
class PointLight2D:
    """Soft radial light in world coordinates. Color is scaled by intensity."""

    position: Vec2
    radius: float
    color: Color = WHITE
    intensity: float = 1.

    def __post_init__(self) -> None:
        if not (isfinite(self.radius) and self.radius > 0):
            raise ValueError("2D light radius must be finite and positive")
        if not (0 <= self.intensity <= 1 and all(0 <= channel <= 1 for channel in self.color)):
            raise ValueError("2D light color and intensity must be between zero and one")


@dataclass(frozen=True, slots=True)
class Lighting2D:
    """Ambient illumination and local lights for the world sprite layer."""

    ambient: Color = WHITE
    lights: tuple[PointLight2D, ...] = ()

    def __post_init__(self) -> None:
        if not all(0 <= channel <= 1 for channel in self.ambient):
            raise ValueError("2D ambient color must be between zero and one")
        if len(self.lights) > MAX_LIGHTS_2D:
            raise ValueError(f"A 2D scene can use up to {MAX_LIGHTS_2D} lights")


@dataclass(frozen=True, slots=True)
class SpriteFrame:
    region: AtlasRegion
    seconds: float
    marker: str = ""

    def __post_init__(self) -> None:
        if not isfinite(self.seconds) or self.seconds <= 0:
            raise ValueError("Sprite frame duration must be finite and positive")


@dataclass(frozen=True, slots=True)
class SpriteClip:
    frames: Sequence[SpriteFrame]
    loop: bool = True
    duration: float = field(init=False)

    def __post_init__(self) -> None:
        frames = tuple(self.frames)
        duration = sum(frame.seconds for frame in frames)
        if not frames or not isfinite(duration):
            raise ValueError("Sprite clips require frames with a finite total duration")
        object.__setattr__(self, "frames", frames)
        object.__setattr__(self, "duration", duration)


@dataclass(slots=True, eq=False)
class Sprite:
    """A world-space texture placement. Pivot is a fraction of the displayed rectangle."""

    texture: str | Path | TextureData | VectorArtwork
    transform: Transform2D = field(default_factory=Transform2D, kw_only=True)
    region: AtlasRegion | None = field(default=None, kw_only=True)
    size: Vec2 | None = field(default=None, kw_only=True)
    pivot: Vec2 = field(default=Vec2(.5, .5), kw_only=True)
    flip_x: bool = field(default=False, kw_only=True)
    flip_y: bool = field(default=False, kw_only=True)
    tint: Color = field(default=WHITE, kw_only=True)
    opacity: float = field(default=1., kw_only=True)
    visible: bool = field(default=True, kw_only=True)
    layer: int = field(default=0, kw_only=True)
    render_offset: Vec2 = field(default=Vec2(), kw_only=True)
    sampling: SpriteSampling = field(default="inherit", kw_only=True)
    clips: Mapping[str, SpriteClip] = field(default_factory=dict, kw_only=True)
    initial_clip: str | None = field(default=None, kw_only=True)
    clip_name: str | None = field(init=False, default=None)
    frame_index: int = field(init=False, default=0)
    playing: bool = field(init=False, default=False)
    _time: float = field(init=False, default=0.)
    _rest_region: AtlasRegion | None = field(init=False, default=None)
    _presentation: Affine2D | None = field(init=False, default=None, repr=False)
    on_clip_event: Callable[[str, str, int, str], None] | None = field(default=None, kw_only=True, repr=False)
    animation_controller: "AnimationController2D | None" = field(init=False, default=None, repr=False)

    def __post_init__(self) -> None:
        self._validate()
        if any(not name.strip() for name in self.clips):
            raise ValueError("Sprite clip names must be nonempty")
        self.clips = MappingProxyType(dict(self.clips))
        if self.initial_clip is not None:
            self.play(self.initial_clip)

    def play(self, name: str, *, restart: bool = False) -> None:
        """Start a named clip. Re-selecting it preserves its playback position."""
        if name not in self.clips:
            raise ValueError(f"Unknown sprite clip {name!r}")
        if name == self.clip_name and not restart:
            return
        if self.clip_name is None:
            self._rest_region = self.region
        elif self.playing:
            self._notify("clip.interrupted")
        self.clip_name, self._time, self.frame_index, self.playing = name, 0., 0, True
        self.region = self.clips[name].frames[0].region
        self._notify("clip.started")
        self._frame_reached()

    def show_frame(self, name: str, index: int) -> None:
        """Hold a frame sampled by an external timeline without firing playback markers."""
        if name not in self.clips or not 0 <= index < len(self.clips[name].frames):
            raise ValueError(f"Unknown sprite frame {name!r}/{index}")
        if self.clip_name is None:
            self._rest_region = self.region
        if self.clip_name != name or self.frame_index != index or self.playing:
            clip = self.clips[name]
            self.clip_name, self.frame_index, self.playing = name, index, False
            self.region = clip.frames[index].region
            self._time = sum(frame.seconds for frame in clip.frames[:index])

    def _notify(self, event: str, marker: str = "") -> None:
        if self.on_clip_event is not None and self.clip_name is not None:
            self.on_clip_event(event,self.clip_name,self.frame_index,marker)

    def _frame_reached(self) -> None:
        if self.on_clip_event is not None and self.clip_name is not None:
            self._notify("frame.reached")
            marker = self.clips[self.clip_name].frames[self.frame_index].marker
            if marker:
                self._notify("marker.reached",marker)

    def pause(self) -> None:
        if self.playing:
            self.playing = False
            self._notify("clip.paused")

    @property
    def clip_finished(self) -> bool:
        if self.clip_name is None or self.playing:
            return False
        clip = self.clips[self.clip_name]
        return not clip.loop and self._time >= clip.duration

    def resume(self) -> None:
        if not self.playing and self.clip_name is not None and self._time < self.clips[self.clip_name].duration:
            self.playing = True
            self._notify("clip.resumed")

    def _advance(self, seconds: float) -> None:
        if not self.playing or self.clip_name is None:
            return
        clip = self.clips[self.clip_name]
        if self.on_clip_event is not None:
            name = self.clip_name
            while seconds > 0 and self.playing and self.clip_name == name:
                boundary = sum(f.seconds for f in clip.frames[:self.frame_index+1])
                remaining = max(0.,boundary-self._time)
                if self._time + seconds < boundary:
                    self._time += seconds
                    break
                seconds = max(0., seconds - remaining)
                self._time = boundary
                if self.frame_index+1 < len(clip.frames):
                    self.frame_index += 1
                elif clip.loop:
                    self.frame_index = 0
                    self._time = 0.
                    self._notify("clip.looped")
                else:
                    self.playing = False
                    self._notify("clip.finished")
                    break
                self.region = clip.frames[self.frame_index].region
                self._frame_reached()
            return
        self._time += seconds
        if clip.loop:
            self._time %= clip.duration
        elif self._time >= clip.duration:
            self.playing = False
            self._time = clip.duration
        end = 0.
        for index, frame in enumerate(clip.frames):
            end += frame.seconds
            if self._time < end or index == len(clip.frames) - 1:
                self.frame_index, self.region = index, frame.region
                break

    def _validate(self) -> None:
        sprite_sampling(self.sampling)
        if self.size is not None and (self.size.x <= 0 or self.size.y <= 0):
            raise ValueError("Sprite size must be positive")
        if not (0 <= self.pivot.x <= 1 and 0 <= self.pivot.y <= 1):
            raise ValueError("Sprite pivot must be inside its normalized rectangle")
        if not (0 <= self.opacity <= 1 and all(0 <= channel <= 1 for channel in self.tint)):
            raise ValueError("Sprite opacity and tint must be between 0 and 1")
        if type(self.layer) is not int:
            raise ValueError("Sprite layer must be an integer")


@dataclass(frozen=True, slots=True)
class _ResolvedSprite:
    sprite: "Sprite | TileLayer"
    pixels: TextureData | VectorArtwork
    source: str | Path | TextureData | VectorArtwork = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "source", self.sprite.texture)
