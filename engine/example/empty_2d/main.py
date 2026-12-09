"""Run the rooms, artwork, motion and events authored in this 2D project."""

from argparse import ArgumentParser
from pathlib import Path

import engine
from engine.input import Controls
from engine.rule_play import StarterRulePlay
from engine.starters import RoomSession, StarterProject


ROOT = Path(__file__).resolve().parent


class RoomGame:
    def __init__(self, root=ROOT, *, level_id=None, save_directory=None, audio=None, resume=True):
        self.project = StarterProject.load(root)
        self.session = RoomSession(self.project)
        self.rules = StarterRulePlay(self.session, root=root, starter=self.project.starter,
                                     audio=audio, save_directory=save_directory, resume=resume and level_id is None)
        self.controls = Controls()
        self.rules.configure_controls(self.controls)
        room, point = self.rules.saved_start or (level_id or self.project.start_level, None)
        self.manager = engine.SceneManager(self.open_room(room, point))

    def open_room(self, room_id, arrival=None, arrival_id=""):
        level, self.room = self.project.open(room_id)
        self.scene = scene = level.scene
        self.controller = None
        self.player = None
        colliders = {}
        for area in self.room.matching("solid"):
            wall = scene.add(engine.Transform2D(position=area.position + area.size * .5))
            colliders[scene.add_collider(wall, engine.Box2D(area.size.x, area.size.y), layer=2, mask=1)] = area.id
        entity = next((entity for entity, motion in scene.actor_motion.items() if motion.input == "player"), None)
        if entity is not None:
            actor = scene.get(entity)
            self.player = actor if isinstance(actor, (engine.Sprite, engine.CutoutRig)) else None
            self.rules.actor_id = entity.name or "player"
            physical = scene.character_collider(entity, engine.Box2D(16, 16), layer=1, mask=2)
            family = engine.TopDownController2D if self.rules.top_down else engine.PlatformerController2D
            self.controller = scene.character_motion(entity, family, physical,
                                                    settings=self.project.movement, mobility=self.project.mobility)
            # The normal scene tick drives all authored motion, including this actor.
            scene.independent_actors.add(entity)
            if arrival is not None or self.room.matching("spawn"):
                self.controller.teleport(arrival if arrival is not None else self.room.spawn)
        self.previous = self.catalog_position()
        self.rules.bind_world(self.room, scene)
        self.rules.open(self.room, scene, self.player, controller=self.controller, colliders=colliders, arrival=arrival_id)
        scene.on_update = self.update
        return level

    def update(self, seconds):
        try:
            self.rules.begin(self.controls, self.scene, self.room, seconds=seconds)
            if self.controls.action_pressed("quit"):
                engine.request_quit()
                return
            if self.rules.restart_requested(self.controls):
                self.rules.restart()
                self.manager.switch_to(self.open_room(self.project.start_level))
                return
            if self.rules.present_run_result(self.scene) or self.controller is None:
                return
            point = self.controller.position
            if self.player is not None:
                self.rules.observe(self.room, self.scene, self.controller, self.previous, engine.Vec2(8, 8),
                                   facing="left" if self.player.flip_x else "right", seconds=seconds)
                self.rules.animate(self.controller.velocity, grounded=getattr(self.controller, "grounded", True))
            self.previous = point
            door = self.rules.interaction(self.room, point, engine.Vec2(16, 16), self.controls.action_pressed("interact"))
            if door is not None:
                room, dest = self.session.destination(door)
                self.manager.switch_to(self.open_room(room, dest, door.target_arrival))
        finally:
            if self.rules.debug:
                self.rules.debug.tick_finished()

    def catalog_position(self):
        return self.controller.position if self.controller is not None else None

    def catalog_level(self):
        return self.room.id

    def catalog_arrive(self, level, arrival):
        if level and level != self.room.id:
            self.manager.switch_to(self.open_room(level, arrival))
        elif arrival is not None and self.controller is not None:
            self.controller.teleport(arrival)
            self.previous = arrival


def open_catalog_scene(row, state, store):
    return RoomGame(level_id=row.get("level"), save_directory=store, resume=False)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--level")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--mute", action="store_true")
    parser.add_argument("--new-game", action="store_true")
    args = parser.parse_args()
    audio = None if args.mute else engine.Audio()
    game = RoomGame(level_id=args.level, resume=not args.new_game, audio=audio)
    frames = 0

    def smoke(_seconds):
        nonlocal frames
        frames += 1
        if frames >= 6:
            engine.request_quit()

    engine.run(game.project.title, scene=game.manager, controls=game.controls, asset_dir=ROOT,
               simulation=game.rules.simulation, fixed_step=engine.FixedStep(hz=64), audio=audio,
               on_frame=game.rules.run_frame(smoke if args.smoke else None, controls=game.controls))


if __name__ == "__main__":
    main()
