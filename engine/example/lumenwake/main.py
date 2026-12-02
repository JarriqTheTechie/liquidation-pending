"""Wake a dormant orbital conservatory in the original Lumenwake platforming adventure."""

from argparse import ArgumentParser
from itertools import repeat
import json
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import engine
from engine.input import Controls, Key
from engine.rule_play import StarterRulePlay
from engine.starters import RoomProgress, RoomSession

if TYPE_CHECKING or __package__:
    from .campaign import Campaign, ROOT
    from .game import Game
    from .presentation import View
else:
    from campaign import Campaign, ROOT
    from game import Game
    from presentation import View


AIR_BLOOM_ACTION = "custom.air-bloom"
AIR_BLOOM_DEFAULT_SPEED = 310.


class Lumenwake:
    def __init__(self, audio: engine.Audio | None = None, *, root: Path = ROOT, level_id: str | None = None,
                 save_directory: Path | None = None, resume: bool = True, camera_zoom: float = 1.) -> None:
        self.audio = audio
        self.camera_zoom = camera_zoom
        self.controls = Controls()
        self.campaign = Campaign.load(root)
        self.session = RoomSession(self.campaign)
        self.rules = StarterRulePlay(self.session, root=root, starter="bellhop", audio=audio,
                                     save_directory=save_directory, resume=resume and level_id is None)
        self.rules.configure_controls(self.controls)
        self._initial = level_id or self.campaign.start_level
        self._order = tuple(self.campaign.levels)
        self.deliveries: dict[str, tuple[int, int]] = {}
        self._air_bloom_request: tuple[float, int] | None = None
        self._air_bloom_uses = 0
        self.rules.bindings["air-bloom"] = self.controls.action_buttons("air-bloom")
        # Existing project copies can still have the original unlock-only rules.
        self._legacy_air_bloom = not any(
            hook["id"] == AIR_BLOOM_ACTION and hook["kind"] == "action"
            for hook in self.rules.document.get("hooks", ())
        )
        if not self._legacy_air_bloom:
            self.rules.runtime.register_action(AIR_BLOOM_ACTION, self._request_air_bloom)
        room, point = self.rules.saved_start or (self._initial, None)
        self.manager = engine.SceneManager(self._open(room, point))

    def _open(self, level_id: str, arrival: engine.Vec2 | None = None, arrival_id: str = "") -> engine.SceneFile:
        self._air_bloom_request = None
        self._air_bloom_uses = 0
        level, course = self.campaign.open(level_id)
        self.scene = level.scene
        self.game = Game(level.scene, course, self.campaign, enabled=self.rules.enabled)
        saved = self.session.progress.get(level_id)
        if saved is not None:
            self.game.collected.update(saved.collected)
            self.game.checkpoint = saved.checkpoint
            for index in saved.defeated:
                self.game.critters[index].defeated = True
        if arrival is not None:
            self.game.controller.teleport(arrival)
        if level_id == "lens" and self.rules.runtime.state["objectives"].get("wake-lens") == "complete":
            self.game.won = True
        self.view = View(level.scene, self.game, level.assets, zoom=self.camera_zoom, controls=self.controls)
        self.view.restore_mechanism(self.rules.runtime.state)
        self.view.has_next = self._order.index(level_id) + 1 < len(self._order)
        self.rules.bind_world(course, self.scene)
        self.rules.open(course, self.scene, self.game.player, arrival=arrival_id, colliders=self.game.colliders,
                        controller=self.game.controller)
        if self.rules.active:
            for lift in self.game.lifts:
                self.rules.sources.bind_platform(lift.placement.id, lift.motion)
        self.scene.on_update = self.update
        self.view.status(self.rules.runtime.state)
        return level

    def _store_progress(self) -> None:
        g = self.game
        self.session.progress[g.course.id] = RoomProgress(set(g.collected),
            {i for i, critter in enumerate(g.critters) if critter.defeated}, g.checkpoint)

    def _travel(self, level_id: str, arrival: engine.Vec2 | None = None, arrival_id: str = "") -> None:
        self._store_progress()
        self.manager.switch_to(self._open(level_id, arrival, arrival_id))
        self.rules.checkpoint(self.game.controller.position)

    def sound(self, name: str) -> None:
        if self.rules.active:
            self.rules.sound(f"sound/{name}.wav")
        elif self.audio is not None:
            self.audio.play(f"sound/{name}.wav", channel=name)

    def _request_air_bloom(self, data: dict[str, object]) -> None:
        speed, uses = data.get("upwardSpeed"), data.get("usesPerAirborne")
        if type(speed) in (int, float) and isfinite(speed) and speed > 0 and type(uses) is int and uses > 0:
            # Apply after movement resolves this tick's grounding, win, and death.
            self._air_bloom_request = (speed, uses)

    def _apply_air_bloom(self, *, respawned: bool) -> bool:
        request, self._air_bloom_request = self._air_bloom_request, None
        g = self.game
        if respawned:
            self._air_bloom_uses = 0
        if request is None or respawned or g.won or g.grounded:
            return False
        speed, uses = request
        if self._air_bloom_uses >= uses:
            return False
        g.controller.launch(engine.Vec2(g.controller.velocity.x, -speed))
        self._air_bloom_uses += 1
        self.view.bloom(g.controller.position)
        self.rules.emit("jump.launched", "courier", reason="air-bloom")
        self.sound("bloom")
        return True

    def update(self, seconds: float) -> None:
        try:
            self._tick(seconds)
        finally:
            if self.rules.debug:
                self.rules.debug.tick_finished()

    def _tick(self, seconds: float) -> None:
        g, controls = self.game, self.controls
        self.rules.begin(controls, self.scene, g.course, seconds=seconds)
        if controls.action_pressed("quit"):
            self._air_bloom_request = None
            engine.request_quit()
            return
        restart = controls.action_pressed("restart")
        if self.rules.restart_requested(controls) or restart:
            self.deliveries.clear()
            self.rules.restart()
            self.manager.switch_to(self._open(self._initial))
            return
        if self.rules.present_run_result(self.scene):
            self._air_bloom_request = None
            return
        if self.rules.turn_input(controls, g.controller.position):
            return
        before = g.collected.copy()
        old_deaths, last_checkpoint, was_done = g.deaths, g.checkpoint, g.won
        old_position = g.controller.position
        defeated = {i for i, critter in enumerate(g.critters) if critter.defeated}
        was_grounded = g.grounded
        if was_grounded:
            self._air_bloom_uses = 0
        left = controls.action_held("move.left")
        right = controls.action_held("move.right")
        horizontal = int(right) - int(left) if right or left else controls.left_stick.x
        g.update(seconds, horizontal=horizontal, jump_pressed=controls.action_pressed("jump"),
                 jump_held=controls.action_held("jump"), restart_pressed=restart,
                 sprint=controls.action_held("sprint") and self.rules.allow_sprint(seconds),
                 dodge_pressed=controls.action_pressed("dodge"))
        if (self._legacy_air_bloom and controls.action_pressed("air-bloom")
                and self.rules.runtime.state["variables"].get("air-bloom")):
            self._air_bloom_request = (AIR_BLOOM_DEFAULT_SPEED, 1)
        bloom = self._apply_air_bloom(respawned=g.deaths != old_deaths)
        door = self.session.door_at(g.course.id, g.controller.position, engine.Vec2(18, 32))
        self.view.near_door = door is not None
        stomps = [i for i, critter in enumerate(g.critters) if critter.defeated and i not in defeated]
        launched = g.controller.jumped and not restart and not g.won and g.deaths == old_deaths
        self.rules.animate(g.velocity, grounded=g.grounded, landed=g.grounded and not was_grounded,
                           jumped=launched or bool(stomps), air_bloom=bloom, respawned=g.deaths != old_deaths)
        if not restart and old_deaths == g.deaths:
            self.rules.observe(g.course, self.scene, g.controller, old_position, engine.Vec2(9, 16),
                facing="left" if g.player.flip_x else "right", colliders=g.colliders, jumped=launched,
                bounced=bool(stomps), seconds=seconds)
        for i in stomps:
            self.rules.emit("enemy.defeated", g.course.matching("beetle")[i].id, actor="courier")
        if g.deaths != old_deaths:
            if g.last_hazard:
                self.rules.emit("hazard.triggered", g.last_hazard, actor="courier")
            self.rules.emit("player.defeated", "courier", reason="hazard" if g.last_hazard else "fall")
            self.rules.emit("object.teleported", "courier", x=g.controller.position.x, y=g.controller.position.y)
            self.rules.emit("player.respawned", "courier")
            self.sound("respawn")
            self.view.message("Returned to the memory well" if g.checkpoint >= 0 else "Seedkeeper restored")
        else:
            if launched:
                self.sound("jump")
            for i in sorted(g.collected - before):
                self.rules.emit("pickup.collected", g.pickup_objects[i].id, actor="courier")
                total = sum(len(s.collected) for key, s in self.session.progress.items() if key != g.course.id)
                score = total + len(before) + 1
                self.rules.emit("score.changed", g.pickup_objects[i].id, previous=score-1, value=score)
                before.add(i)
                self.view.burst(g.chimes[i])
                self.sound("pickup")
            if g.checkpoint > last_checkpoint:
                self.view.burst(g.checkpoints[g.checkpoint] - engine.Vec2(0, 32))
                self.view.message("Memory well attuned. Progress saved.")
                self.sound("checkpoint")
                self.rules.emit("checkpoint.activated", g.flag_objects[g.checkpoint].id)
                self._store_progress()
                self.rules.checkpoint(g.checkpoints[g.checkpoint] - engine.Vec2(0, 16))
            if g.won and not was_done:
                self.rules.emit("goal.reached", g.course.matching("goal")[0].id)
                if not self.view.has_next:
                    self.rules.emit("run.won")
                self.deliveries[g.course.id] = len(g.collected), len(g.chimes)
                previous = {key: state for key, state in self.session.progress.items() if key != g.course.id}
                self.view.campaign_score = (
                    len(g.collected) + sum(len(state.collected) for state in previous.values()),
                    len(g.chimes) + sum(len(self.session.courses[key].matching("chime")) for key in previous))
                self.view.burst(g.course.goal - engine.Vec2(0, 64))
                self._store_progress()
                self.rules.checkpoint(g.controller.position)

        if not (restart or g.won or g.deaths != old_deaths):
            selected = self.rules.interaction(g.course, g.controller.position, engine.Vec2(18, 32),
                                              controls.action_pressed("interact"))
            if selected:
                self._travel(*self.session.destination(selected), selected.target_arrival)
                return
        if self.rules.notice:
            self.view.message(self.rules.notice)
        self.view.refresh(seconds, snap=restart or old_deaths != g.deaths)
        self.view.status(self.rules.runtime.state)
        if self.rules.active:
            for key, sprite in self.rules.sprites.items():
                if not self.rules.visible(key):
                    sprite.visible = False


def recorded_inputs(path: Path) -> list[engine.InputFrame]:
    data = json.loads(path.read_bytes())
    if data.get("version") != 1 or data.get("hz") != 64:
        raise ValueError("Expected a version 1 Lumenwake recording at 64 Hz")
    frames: list[engine.InputFrame] = []
    for step in data["frames"]:
        count = step["ticks"]
        if type(count) is not int or count < 1 or count + len(frames) > 200_000:
            raise ValueError("Invalid replay duration")
        frame = engine.InputFrame(held=frozenset(Key[key] for key in step["keys"]))
        frames.extend(repeat(frame,count))
    if not frames:
        raise ValueError("The recording contains no input frames")
    return frames


def replay(game: Lumenwake, path: Path) -> None:
    frames = recorded_inputs(path)
    engine.run_headless(scene=game.manager, controls=game.controls, ticks=len(frames), inputs=lambda t: frames[t])


def main() -> None:
    parser = ArgumentParser(description="Explore the Lumenwake conservatory.")
    parser.add_argument("--level", metavar="ID", help="start at this campaign level")
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--mute", action="store_true", help="disable game audio")
    parser.add_argument("--new-game", action="store_true", help="start a fresh run")
    parser.add_argument("--capture", type=Path, help="write a rendered game frame to this PNG")
    parser.add_argument("--frames", type=int, default=45, help="number of rendered frames before capture")
    parser.add_argument("--shot", choices=("intake", "bloom", "observatory"), help="compose a room screenshot")
    parser.add_argument("--replay", type=Path, help="play a recorded input route before rendering")
    parser.add_argument("--motion", type=Path, help="capture a 16 fps animated PNG from live replay gameplay")
    parser.add_argument("--capture-zoom", type=float, default=1., help="world camera magnification for a capture")
    parser.add_argument("--segment", action="append", default=[], metavar="START:END",
                        help="include these replay ticks in the motion capture; repeat to join several excerpts")
    args = parser.parse_args()
    if args.shot and not args.capture:
        parser.error("--shot requires --capture")
    if args.frames < 1:
        parser.error("--frames must be positive")
    if not isfinite(args.capture_zoom) or not 0 < args.capture_zoom <= 16:
        parser.error("--capture-zoom must be greater than zero and at most 16")
    if args.capture_zoom != 1 and not (args.capture or args.motion):
        parser.error("--capture-zoom requires --capture or --motion")
    if args.motion and (not args.replay or args.shot or args.capture or args.new_game or args.level):
        parser.error("--motion requires --replay and starts from the recording's first room")
    if args.segment and not args.motion:
        parser.error("--segment requires --motion")
    location = {"intake":"intake", "bloom":"arboretum", "observatory":"lens"}.get(args.shot, args.level)
    audio = None if args.mute else engine.Audio()
    temporary = TemporaryDirectory() if args.capture or args.replay else None
    try:
        garden = Lumenwake(audio, level_id=location, resume=not args.new_game and not temporary, camera_zoom=args.capture_zoom,
                           save_directory=Path(temporary.name) if temporary else None)
        if args.replay and not args.motion:
            replay(garden,args.replay)
        if args.shot:
            shot = {"intake": engine.Vec2(78, 240), "bloom": engine.Vec2(364, 245),
                    "observatory": engine.Vec2(674, 199)}[args.shot]
            garden.game.controller.teleport(shot)
            garden.view.refresh(0., snap=True)
            garden.view.status(garden.rules.runtime.state)
            if args.shot == "bloom":
                garden.rules.animate(engine.Vec2(0., -AIR_BLOOM_DEFAULT_SPEED), grounded=False, air_bloom=True)
                garden.view.bloom(shot)
                garden.scene._advance_animations(.16)
                garden.view.refresh(.16)
            # The chosen live scene and camera remain stable for render readback.
            garden.rules.simulation.pause()
        if args.new_game:
            garden.rules.restart()
            garden.manager.switch_to(garden._open(garden._initial))
    except ValueError as error:
        parser.error(str(error))
    frames = 0

    def frame(seconds: float) -> None:
        nonlocal frames
        frames += 1
        if args.shot:
            garden.view.refresh(0., snap=args.shot != "bloom")
            garden.view.status(garden.rules.runtime.state)
        if args.smoke and not args.capture and frames == 6:
            engine.request_quit()

    from contextlib import nullcontext
    if TYPE_CHECKING or __package__:
        from .capture import capture_frame, capture_motion
    else:
        from capture import capture_frame, capture_motion
    motion_inputs = recorded_inputs(args.replay) if args.motion else []
    capture = (capture_motion(args.motion, motion_inputs, args.segment, garden.controls) if args.motion else
               capture_frame(args.capture, args.frames) if args.capture else nullcontext())
    with capture:
        engine.run(garden.campaign.title, scene=garden.manager, controls=Controls() if args.motion else garden.controls, audio=audio,
               asset_dir=Path(__file__).resolve().parent, fixed_step=engine.FixedStep(hz=64),
               window_size=(640,360) if args.motion else (1024,576), simulation=garden.rules.simulation,
               on_frame=None if args.motion else garden.rules.run_frame(frame, controls=garden.controls))
        if args.motion and (not args.segment or int(args.segment[-1].split(":")[1]) == len(motion_inputs)-1):
            expected = json.loads(args.replay.read_bytes()).get("expected", {})
            current = {"won":garden.game.won, "collected":len(garden.rules.runtime.state["collected"])}
            if any(current[key] != expected[key] for key in current.keys() & expected.keys()):
                raise ValueError(f"Motion replay ended with {current}, expected {expected}")
    if temporary:
        temporary.cleanup()


if __name__ == "__main__":
    main()
