"""Run Bellhop on the Breeze from the checkout or its standalone project folder."""

from argparse import ArgumentParser
from pathlib import Path
from typing import TYPE_CHECKING

import engine
from engine.input import Controls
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


class Bellhop:
    def __init__(self, audio: engine.Audio | None = None, *, root: Path = ROOT, level_id: str | None = None,
                 save_directory: Path | None = None, resume: bool = True) -> None:
        self.audio = audio
        self.controls = Controls()
        self.campaign = Campaign.load(root)
        self.session = RoomSession(self.campaign)
        self.rules = StarterRulePlay(self.session, root=root, starter="bellhop", audio=audio,
                                     save_directory=save_directory, resume=resume and level_id is None)
        self.rules.configure_controls(self.controls)
        self._initial = level_id or self.campaign.start_level
        self._order = tuple(self.campaign.levels)
        self.deliveries: dict[str, tuple[int, int]] = {}
        self._arrival = 0.
        room, point = self.rules.saved_start or (self._initial, None)
        self.manager = engine.SceneManager(self._open(room, point))

    def _open(self, level_id: str, arrival: engine.Vec2 | None = None, arrival_id: str = "") -> engine.SceneFile:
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
        self.view = View(level.scene, self.game, level.assets, self.controls)
        self.view.has_next = self._order.index(level_id) + 1 < len(self._order)
        self.rules.bind_world(course, self.scene)
        self.rules.open(course, self.scene, self.game.player, arrival=arrival_id, colliders=self.game.colliders,
                        controller=self.game.controller)
        if self.rules.active:
            for lift in self.game.lifts:
                self.rules.sources.bind_platform(lift.placement.id, lift.motion)
        self.scene.on_update = self.update
        self._arrival = 0.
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
            engine.request_quit()
            return
        restart = controls.action_pressed("restart")
        if self.rules.restart_requested(controls) or (restart and (g.won or self.rules.active)):
            self.deliveries.clear()
            self.rules.restart()
            self.manager.switch_to(self._open(self._initial))
            return
        if self.rules.present_run_result(self.scene):
            return
        if self.rules.turn_input(controls, g.controller.position):
            return
        if g.won and self.view.has_next:
            self._arrival += seconds
            if self._arrival >= 1.:
                next_id = self._order[self._order.index(g.course.id) + 1]
                self._travel(next_id)
                return
        before = g.collected.copy()
        old_deaths, last_checkpoint, was_done = g.deaths, g.checkpoint, g.won
        old_position = g.controller.position
        defeated = {i for i, critter in enumerate(g.critters) if critter.defeated}
        was_grounded, was_falling = g.grounded, g.velocity.y >= 0
        left = controls.action_held("move.left")
        right = controls.action_held("move.right")
        horizontal = int(right) - int(left) if right or left else controls.left_stick.x
        g.update(seconds, horizontal=horizontal, jump_pressed=controls.action_pressed("jump"),
                 jump_held=controls.action_held("jump"), restart_pressed=restart,
                 sprint=controls.action_held("sprint") and self.rules.allow_sprint(seconds),
                 dodge_pressed=controls.action_pressed("dodge"))
        nearby = self.rules.interaction_target(g.course, g.controller.position, engine.Vec2(18, 32))
        self.view.near_door = nearby is not None and nearby.kind == "door"
        self.view.near_switch = nearby is not None and nearby.kind == "switch"
        stomps = [i for i, critter in enumerate(g.critters) if critter.defeated and i not in defeated]
        launched = g.controller.jumped and not restart and not g.won and g.deaths == old_deaths
        self.rules.animate(g.velocity, grounded=g.grounded, landed=g.grounded and not was_grounded,
                           jumped=launched or bool(stomps), respawned=restart or g.deaths != old_deaths)
        if not restart and old_deaths == g.deaths:
            self.rules.observe(g.course, self.scene, g.controller, old_position, engine.Vec2(9, 16),
                facing="left" if g.player.flip_x else "right", colliders=g.colliders, jumped=launched,
                bounced=bool(stomps), seconds=seconds)
        for i in stomps:
            self.rules.emit("enemy.defeated", g.course.matching("beetle")[i].id, actor="courier")
        if restart:
            self.deliveries.pop(g.course.id, None)
            self.view.notice_timer = 0.
            for spark in self.view.sparks:
                spark.life = 0.
                spark.sprite.visible = False
        elif g.deaths != old_deaths:
            if g.last_hazard:
                self.rules.emit("hazard.triggered", g.last_hazard, actor="courier")
            self.rules.emit("player.defeated", "courier", reason="hazard" if g.last_hazard else "fall")
            self.rules.emit("object.teleported", "courier", x=g.controller.position.x, y=g.controller.position.y)
            self.rules.emit("player.respawned", "courier")
            self.sound("respawn")
            self.view.message("Back at the flag" if g.checkpoint >= 0 else "Try that jump again")
        else:
            if was_falling and g.velocity.y < 0:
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
                self.view.message("Checkpoint!")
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
                self.sound("finish")
        if not (restart or g.won or g.deaths != old_deaths):
            selected = self.rules.interaction(g.course, g.controller.position, engine.Vec2(18, 32),
                                              controls.action_pressed("interact"))
            if selected:
                self._travel(*self.session.destination(selected), selected.target_arrival)
                return
        if self.rules.notice:
            self.view.message(self.rules.notice)
        self.view.refresh(seconds, snap=restart or old_deaths != g.deaths)
        if self.rules.active:
            for key, sprite in self.rules.sprites.items():
                if not self.rules.visible(key):
                    sprite.visible = False


def main() -> None:
    parser = ArgumentParser(description="Play a Bellhop delivery route.")
    parser.add_argument("--level", metavar="ID", help="start at this campaign level")
    parser.add_argument("--smoke", action="store_true", help="render six frames and exit")
    parser.add_argument("--mute", action="store_true", help="disable game audio")
    parser.add_argument("--new-game", action="store_true", help="start a fresh run")
    args = parser.parse_args()
    audio = None if args.mute else engine.Audio()
    try:
        bellhop = Bellhop(audio, level_id=args.level, resume=not args.new_game)
        if args.new_game:
            bellhop.rules.restart()
            bellhop.manager.switch_to(bellhop._open(bellhop._initial))
    except ValueError as error:
        parser.error(str(error))
    frames = 0

    def smoke(seconds: float) -> None:
        nonlocal frames
        frames += 1
        if frames == 6:
            engine.request_quit()

    engine.run(bellhop.campaign.title, scene=bellhop.manager, controls=bellhop.controls, audio=audio,
               asset_dir=Path(__file__).resolve().parent, fixed_step=engine.FixedStep(hz=64),
               window_size=(1024, 576), simulation=bellhop.rules.simulation,
               on_frame=bellhop.rules.run_frame(smoke if args.smoke else None, controls=bellhop.controls))


if __name__ == "__main__":
    main()
