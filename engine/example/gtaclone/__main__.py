"""Launch Port Calder with python -m engine.example.gtaclone."""
import argparse
from math import exp
from pathlib import Path

from .city import ROADS, SOLIDS, SPAWN, TRAFFIC_ROUTES, WALK_ROUTES, place_city
from .driving import distance
from .engine_bridge import CustomInput, CustomPhysics, CustomScene, CustomUI
from .gameplay import Commands, Game, PlayerMode
from .presentation import StreetView

ASSETS = Path(__file__).with_name("assets")
START_YAW, START_PITCH = 12., -2.


class Sandbox:
    def __init__(self, assets: Path = ASSETS) -> None:
        self.physics = CustomPhysics(SOLIDS)
        self.scene = CustomScene(assets)
        self.inputs = CustomInput()
        self.ui = CustomUI(self.scene, ROADS)
        self.game = Game(self.physics, spawn=SPAWN, traffic_routes=TRAFFIC_ROUTES, walk_routes=WALK_ROUTES)
        place_city(self.scene)
        self.view = StreetView(self.scene)
        self.yaw, self.pitch = START_YAW, START_PITCH
        self.free_look = 0.
        self.paused = False
        self.block_mouse = True
        self.captured = False
        self.scene.follow(SPAWN, self.yaw, self.pitch, self.physics)

    def update(self, seconds: float) -> None:
        keys, game = self.inputs, self.game
        if not keys.focused or keys.pressed("escape"):
            self.paused = True
        elif self.paused and (keys.pressed("enter") or keys.pressed("mouse1")):
            self.paused = False
            self.block_mouse = True
        if keys.captured and not self.captured:
            self.block_mouse = True
        self.captured = keys.captured
        mouse_shot = keys.captured and not self.block_mouse and (keys.held("mouse1") or keys.pressed("mouse1"))
        if not keys.held("mouse1"):
            self.block_mouse = False
        p = game.player
        if (game.dead or self.paused) and keys.pressed("r"):
            game.reset()
            p = game.player
            self.yaw, self.pitch = START_YAW, START_PITCH
            self.paused = False
        speed = abs(p.vehicle.speed) if p.vehicle else 0.
        if not self.paused and not game.dead:
            turn = keys.mouse_dx * .16 + (keys.held("right") - keys.held("left")) * 118 * seconds
            tilt = -keys.mouse_dy * .13 + (keys.held("up") - keys.held("down")) * 72 * seconds
            self.yaw = (self.yaw + turn) % 360
            self.pitch = min(28., max(-55., self.pitch + tilt))
            self.free_look = 1.5 if turn or tilt else max(0, self.free_look - seconds)
            if p.vehicle and (speed > 1 or p.mode == PlayerMode.ENTER) and not self.free_look:
                delta = (p.vehicle.yaw - self.yaw + 180) % 360 - 180
                self.yaw += delta * (1 - exp(-3.7 * seconds))
            old_health, old_wanted, old_cash = p.health, game.wanted, game.cash
            old_ammo, old_mode, old_attack = p.ammo, p.mode, p.attack_time
            weapon = "fists" if keys.pressed("1") else "pistol" if keys.pressed("2") else None
            cmds = Commands(forward=keys.held("w") - keys.held("s"),
                            sideways=keys.held("d") - keys.held("a"), camera_yaw=self.yaw,
                            sprint=keys.held("shift"), jump=keys.pressed("space"), handbrake=keys.held("space"),
                            interact=keys.pressed("e"), fire=mouse_shot or keys.held("f") or keys.pressed("f"),
                            melee=keys.pressed("q"), switch_weapon=keys.pressed("tab"), weapon=weapon,
                            reload=keys.pressed("r"), aim_origin=self.scene.camera_position,
                            aim_direction=self.scene.camera_direction)
            game.update(seconds, cmds)
            if game.cash > old_cash:
                self.scene.sound("reward")
            elif game.wanted > old_wanted:
                self.scene.sound("siren")
            elif p.ammo < old_ammo:
                self.scene.sound("pulse")
            elif p.health < old_health or (p.weapon == "fists" and p.attack_time > old_attack):
                self.scene.sound("thud")
            elif p.mode == PlayerMode.DRIVE and old_mode == PlayerMode.ENTER:
                self.scene.sound("ignition")
        self.scene.follow(p.position, self.yaw, self.pitch, self.physics, vehicle=p.vehicle is not None)
        self.view.update(game, 0 if self.paused else seconds, self.scene.camera_position,
                         aiming=self.inputs.held("mouse2"))
        self._hud()

    def _hud(self) -> None:
        game, p = self.game, self.game.player
        markers = [(car.position, "police" if car.driver == "police" else "car")
                   for car in game.vehicles if car is not p.vehicle]
        markers.extend((person.position, "police" if person.kind == "officer" else "ped")
                       for person in game.pedestrians if person.health > 0)
        markers.append((game.destination, "target"))
        status = game.message
        if game.dead:
            prompt, status = "R  /  Restart", "OUT OF ACTION"
        elif self.paused:
            prompt, status = "Enter to resume   R to restart", "PAUSED"
        elif p.mode == PlayerMode.DRIVE and p.vehicle:
            prompt = f"{abs(p.vehicle.speed) * 3.6:.0f} km/h   |   Car {p.vehicle.health:.0f}%   |   Space  handbrake   E  exit"
            if not status:
                status = f"COURIER  /  {distance(p.position, game.destination):.0f} m"
        elif game.nearby_vehicle is not None:
            prompt = "E  /  Enter vehicle"
        elif p.reload_time > 0:
            prompt = "Reloading"
        else:
            prompt = "WASD  move   Shift  sprint   Space  jump   Tab  weapon"
        self.ui.update(health=round(p.health), cash=game.cash, weapon=p.weapon, wanted=game.wanted,
                       position=p.position, yaw=p.yaw, markers=markers, ammo=p.ammo,
                       status=status, prompt=prompt, aiming=self.inputs.held("mouse2") and p.vehicle is None)


def main(*, fullscreen: bool = False, mute: bool = False) -> None:
    sandbox = Sandbox()
    sandbox.scene.run(sandbox.inputs, sandbox.ui, sandbox.update, fullscreen=fullscreen, mute=mute)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fullscreen", action="store_true", help="Fill the desktop")
    parser.add_argument("--mute", action="store_true", help="Disable sound")
    args = parser.parse_args()
    main(fullscreen=args.fullscreen, mute=args.mute)
