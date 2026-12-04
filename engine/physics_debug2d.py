"""Live Studio playtest overlay for one actor's shapes, contact normals and trigger overlaps."""

from math import atan2, cos, degrees, hypot, pi, sin
from .assets import TextureData
from .collision2d import Box2D, Capsule2D, Circle2D, collider_bounds
from .geometry import Color
from .ui import Label, ScreenLayout
from .world2d import Sprite, Vec2

_PIXEL = TextureData(width=1, height=1, rgba=bytes((255, 255, 255, 255)))


class ContactInspector:
    def __init__(self, scene, name):
        self.scene, self.name = scene, name
        self.lines = []
        self.count = 0
        self.label = Label("", layout=ScreenLayout(inset_x=8, inset_y=8, height=11, reference_height=360))
        scene.add(self.label)

    def _line(self, a, b, color):
        d = b - a
        length = hypot(d.x, d.y)
        if not length:
            return
        if self.count == len(self.lines):
            line = Sprite(_PIXEL, layer=1000000)
            self.scene.add(line)
            self.lines.append(line)
        line = self.lines[self.count]
        self.count += 1
        line.visible = True
        line.tint = color
        line.size = Vec2(length, 1.3)
        line.transform.position = (a + b) * 0.5
        line.transform.rotation_degrees = degrees(atan2(d.y, d.x))

    def _outline(self, c, color):
        s = c.shape
        if isinstance(s, Box2D):
            x, y = s.width / 2, s.height / 2
            points = (Vec2(-x, -y), Vec2(x, -y), Vec2(x, y), Vec2(-x, y))
        elif isinstance(s, (Circle2D, Capsule2D)):
            tip = s.height / 2 - s.radius if isinstance(s, Capsule2D) else 0.0
            points = tuple(
                Vec2(cos(step * pi / 16) * s.radius, sin(step * pi / 16) * s.radius + offset)
                for first, offset in ((0, tip), (16, -tip))
                for step in range(first, first + 17)
            )
        else:
            points = s.points
        pts = [c.transform.transform_point(p) for p in points]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            self._line(a, b, color)

    def draw(self):
        world = self.scene.collision2d
        selected = [c for c in world.colliders if c.entity.name == self.name]
        self.count = 0
        details = []
        for c in selected:
            self._outline(c, Color(0.3, 0.95, 1))
            for other, n in world.debug_contacts.get(c, ()):
                self._outline(other, Color(1, 0.7, 0.2))
                low, high = collider_bounds(c)
                center = (low + high) * 0.5
                self._line(center, center + n * 22, Color(1, 0.3, 0.25))
                details.append(f"{other.entity.name or 'shape'} ({n.x:.2f}, {n.y:.2f})")
            for other in world.overlap(c):
                if other.sensor or c.sensor:
                    self._outline(other, Color(0.4, 1, 0.4))
                    details.append(f"Trigger {other.entity.name or 'shape'}")
        for line in self.lines[self.count :]:
            line.visible = False
        if selected:
            layers = ", ".join(f"{c.layer}/{c.mask}" for c in selected)
            contact = ", ".join(dict.fromkeys(details)) or "No contacts"
            self.label.text = f"{self.name}   Layer/mask {layers}   {contact}"
        else:
            self.label.text = f"{self.name}   No active collider in this room"
