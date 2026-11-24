"""Translate simulation state into city actors, animations and arcade effects."""
from math import atan2, cos, degrees, hypot, radians, sin

from .city import street_height
from .engine_bridge import EngineScene, ModelInstance, Transform, Vec3
from .gameplay import Game, PlayerMode


def _local(origin: Vec3, yaw: float, offset: Vec3) -> Vec3:
    angle = radians(yaw)
    return origin + Vec3(offset.x * cos(angle) + offset.z * sin(angle), offset.y,
                         offset.z * cos(angle) - offset.x * sin(angle))


class StreetView:
    def __init__(self, scene: EngineScene) -> None:
        self.scene = scene
        self.player = scene.model("player.glb")
        self.pistol = scene.model("pistol.glb")
        self.sky = scene.model("sky.glb")
        self._pools: dict[str, list[ModelInstance]] = {}
        self._used: dict[str, int] = {}
        self._clock = 0.0
        self._tracers: list[tuple[Transform, Transform]] = []
        for _ in range(6):
            beam, flash = Transform(visible=False), Transform(visible=False)
            scene.block(Vec3(.027, .027, 1), (1, .78, .34), beam)
            scene.block(Vec3(.17, .17, .17), (1, .92, .54), flash)
            self._tracers.append((beam, flash))
        self._marker: list[Transform] = []
        for _ in range(4):
            pose = Transform()
            scene.block(Vec3(2.5, .045, .10), (.97, .67, .26), pose)
            self._marker.append(pose)
        self._beacon = Transform()
        scene.block(Vec3(.41, .41, .41), (1, .73, .30), self._beacon)

    def _use(self, model: str) -> ModelInstance:
        count = self._used.get(model, 0)
        pool = self._pools.setdefault(model, [])
        if count == len(pool):
            pool.append(self.scene.model(model + ".glb"))
        self._used[model] = count + 1
        pool[count].transform.visible = True
        return pool[count]

    def _walk_cycle(self, model: ModelInstance, pos: Vec3, yaw: float, speed: float,
                    phase: float, *, down: bool = False, aim: bool = False, punch: bool = False) -> None:
        transform = model.transform
        transform.position = pos + Vec3(y=street_height(pos.x, pos.z) + (.23 if down else 0.))
        transform.yaw = yaw
        transform.roll = 87 if down else 0
        stride = 0. if down else min(abs(speed) / 5., 1.)
        swing = 39. * stride * sin(phase)
        torso = model.parts["torso"]
        bob = .022 * stride * abs(cos(phase))
        torso.position = Vec3(y=bob)
        torso.yaw = -4. * stride * cos(phase)
        torso.pitch = -5. * stride
        torso.roll = 1.8 * stride * sin(phase)
        head = model.parts["head"]
        head.position = Vec3(y=bob)
        head.yaw = 0. if down or aim else 3. * sin(phase * .16)
        model.parts["leg_l"].pitch = swing
        model.parts["leg_r"].pitch = -swing
        model.parts["arm_l"].pitch = 4. - .85 * swing
        model.parts["arm_r"].pitch = 83 if aim or punch else 6. + .85 * swing

    def update(self, game: Game, seconds: float, camera_position: Vec3, *, aiming: bool) -> None:
        self._clock += seconds
        self.sky.transform.position = Vec3(camera_position.x, 0, camera_position.z)
        p = game.player
        self._used.clear()
        for car in game.vehicles:
            model = self._use("car" if car.kind == "sedan" else car.kind)
            model.transform.position, model.transform.yaw = car.position, car.yaw
            for end in ("fl", "fr", "rl", "rr"):
                wheel = model.parts["wheel_" + end]
                wheel.pitch = -car.wheel_spin
                wheel.yaw = car.wheel_angle if end.startswith("f") else 0
            if car.kind == "cruiser":
                blink = int(self._clock * 7) % 2 == 0
                for key, on in (("beacon_l", blink), ("beacon_r", not blink)):
                    model.parts[key].visible = car.driver != "police" or on

        for ped in game.pedestrians:
            model = self._use(ped.kind)
            self._walk_cycle(model, ped.position, ped.yaw, ped.speed, self._clock * 8 + ped.id,
                             down=ped.health <= 0, aim=ped.kind == "officer" and ped.health > 0)
            if ped.kind == "officer" and ped.health > 0:
                gun = self._use("pistol")
                gun.transform.position = _local(model.transform.position, ped.yaw, Vec3(.249, 1.31, .47))
                gun.transform.yaw = ped.yaw

        for name, pool in self._pools.items():
            for instance in pool[self._used.get(name, 0):]:
                instance.transform.visible = False

        self.player.transform.visible = p.mode != PlayerMode.DRIVE
        armed = p.weapon == "pistol" and p.vehicle is None and not game.dead
        self._walk_cycle(self.player, p.position, p.yaw, p.speed, self._clock * 9,
                         down=game.dead, aim=armed and aiming, punch=p.attack_time > 0)
        self.pistol.transform.visible = armed
        arm = self.player.parts["arm_r"]
        if armed and not aiming and p.attack_time == 0:
            arm.pitch = 22 + .3 * arm.pitch
        angle = radians(arm.pitch)
        grip = Vec3(.292, 1.373 - .546 * cos(angle) + .050 * sin(angle), .546 * sin(angle) + .050 * cos(angle))
        self.pistol.transform.position = _local(self.player.transform.position, p.yaw, grip)
        self.pistol.transform.yaw = p.yaw
        self.pistol.transform.pitch = arm.pitch - 83

        for i, (beam, flash) in enumerate(self._tracers):
            beam.visible = flash.visible = i < len(game.shots)
            if beam.visible:
                shot = game.shots[i]
                delta = shot.end - shot.start
                beam.position = (shot.end + shot.start) * .5
                beam.yaw = degrees(atan2(delta.x, delta.z))
                beam.pitch = degrees(atan2(delta.y, hypot(delta.x, delta.z)))
                beam.scale = Vec3(1, 1, max(.015, delta.length()))
                flash.position = shot.start
                flash.roll = self._clock * 540
                flash.visible = shot.life > .065

        for i, pose in enumerate(self._marker):
            pose.yaw = i * 90
            pose.position = _local(game.destination, pose.yaw, Vec3(0, .09, 1.23))
        self._beacon.position = game.destination + Vec3(y=1.55 + .17 * sin(self._clock * 3))
        self._beacon.yaw, self._beacon.roll = self._clock * 70, 45
