"""Illustrated characters, the crystal caster, and faceted energy projectiles."""

from dataclasses import dataclass, field
from math import atan2, degrees, sin

from engine.assets import AssetDirectory
from engine.geometry import WHITE, Color, MeshData, Position, Transform, Vertex
from engine.scene import SceneObject

from .gameplay import ENEMY_BODY, Game


def _energy_mesh(radius: float) -> MeshData:
    """A bright equator and long colored tips keep pulses readable in motion."""
    pink = Color(1, 0.13, 0.55)
    vertices = [Vertex(x=x * radius, y=y * radius, z=z * radius, color=color)
                for x, y, z, color in ((0, 1.5, 0, pink), (0, -1.5, 0, pink),
                                       (1, 0, 0, WHITE), (0, 0, 1, WHITE),
                                       (-1, 0, 0, WHITE), (0, 0, -1, WHITE))]
    indices: list[int] = []
    for i in range(4):
        a, b = 2 + i, 2 + (i + 1) % 4
        indices.extend((0, a, b, 1, b, a))
    return MeshData(vertices, indices)


@dataclass
class _SentinelPoses:
    body: Transform = field(default_factory=Transform)
    charge: Transform = field(default_factory=Transform)
    hurt: Transform = field(default_factory=Transform)
    energy: Transform = field(default_factory=Transform)


class Actors:
    def __init__(self, assets: AssetDirectory, game: Game) -> None:
        self.objects: list[SceneObject] = []
        self._sentinels = [_SentinelPoses() for _ in game.enemies]
        art = assets.texture("sentinel.png")
        charge = assets.texture("sentinel-charge.png")
        height = ENEMY_BODY.height
        body = MeshData.panel(width=height * art.width / art.height, height=height)
        crystal = _energy_mesh(0.16)
        for poses in self._sentinels:
            for pose, texture, tint in ((poses.body, art, WHITE), (poses.charge, charge, WHITE),
                                        (poses.hurt, art, Color(1, 0.27, 0.42))):
                self.objects.append(SceneObject(mesh=body, position=Position(y=height / 2),
                                                texture=texture, transform=pose, tint=tint))
            self.objects.append(SceneObject(mesh=crystal, position=Position(), transform=poses.energy))
        self._grip = Transform()
        self._view = Transform()
        caster = assets.texture("caster.png")
        self.objects.append(SceneObject(mesh=MeshData.panel(width=0.096, height=0.096 * caster.height / caster.width),
                                        position=Position(), texture=caster, transform=self._grip))
        self._time = 0.0

    def update(self, game: Game, seconds: float, *, ready: bool, walking: bool) -> None:
        self._time += min(seconds, 0.1)
        for poses, enemy in zip(self._sentinels, game.enemies, strict=True):
            yaw = degrees(atan2(enemy.position.x - game.position.x, enemy.position.z - game.position.z))
            for pose in (poses.body, poses.hurt, poses.charge):
                pose.position = enemy.position
                pose.rotation_y_degrees = yaw
            poses.body.visible = enemy.health > 0 and enemy.hurt_time == 0 and enemy.charge_time == 0
            poses.charge.visible = enemy.health > 0 and enemy.hurt_time == 0 and enemy.charge_time > 0
            poses.hurt.visible = enemy.health > 0 and enemy.hurt_time > 0
            poses.energy.visible = enemy.pulse is not None
            if enemy.pulse is not None:
                poses.energy.position = enemy.pulse
            poses.energy.rotation_y_degrees = self._time * 210

        self._grip.visible = game.state == "playing" and not ready
        self._view.position = game.position
        self._view.rotation_y_degrees = game.yaw_degrees
        recoil = (game.recoil_time / 0.14) ** 2
        bob = 0.0011 * sin(self._time * 12) if walking else 0.0
        self._grip.position = self._view.to_world(Position(x=0.078 + 0.003 * recoil,
                                                          y=-0.040 + 0.005 * recoil + bob, z=0.144))
        self._grip.rotation_y_degrees = game.yaw_degrees
