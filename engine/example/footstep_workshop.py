"""Walk across wood and a moving metal deck with A/D. Press E to mute or unmute footsteps."""

from enum import Enum, auto
from math import sin
from pathlib import Path

import engine
from engine.collision import Bounds, BoxCollider, CollisionWorld
from engine.geometry import Color, MeshData, Position, Scale, Transform
from engine.input import ActionMap, GamepadButton, Key
from engine.scene import SceneObject


class Action(Enum):
    LEFT = auto()
    RIGHT = auto()
    MUTE = auto()


class FootstepCourse:
    def __init__(self) -> None:
        self.actions = ActionMap({Action.LEFT: (Key.A, Key.LEFT), Action.RIGHT: (Key.D, Key.RIGHT),
                                  Action.MUTE: (Key.E, GamepadButton.SOUTH)})
        self.audio = engine.Audio()
        self.effects = self.audio.bus("Effects")
        self.audio.bus("Music").volume = .45
        self.elapsed = 0.0
        self.platform = Transform(position=Position(x=2.5, y=-.15))
        self.pose = Transform()
        scene = engine.Scene(on_enter=self.enter, on_update=self.update)
        world = CollisionWorld()
        cube = MeshData.cube()
        floor = Bounds(width=5, height=.3, depth=3)
        wall = Bounds(width=.3, height=1, depth=3)

        def box(pose: Transform, bounds: Bounds, color: Color, *, surface: str | None = None) -> None:
            scene.add(SceneObject(mesh=cube, position=Position(), transform=pose, tint=color,
                                  scale=Scale(x=bounds.width, y=bounds.height, z=bounds.depth)))
            world.register(BoxCollider(transform=pose, bounds=bounds, surface=surface))

        box(Transform(position=Position(x=-2.5, y=-.15)), floor, Color(.58, .31, .14), surface="wood")
        box(self.platform, floor, Color(.47, .63, .72), surface="metal")
        for x in (-5, 5):
            box(Transform(position=Position(x=x, y=.5)), wall, Color(.27, .29, .32))

        self.character = engine.CharacterController(world, position=Position(x=-2.5, y=.9))
        self.pose.position = self.character.feet_position
        scene.add(engine.Model("walker.glb", transform=self.pose), name="walker")
        scene.add(engine.Text("A / D WALK     E MUTE EFFECTS", inset_x=12, inset_y=12))
        self.level = engine.SceneFile(scene=scene, assets=engine.AssetDirectory(Path(__file__).parent / "assets"),
                                      collision=world, camera=engine.Camera(position=Position(y=3.1, z=-7),
                                      pitch_degrees=-18, projection=engine.Orthographic(view_height=7)))
        self.actor = self.level.model("walker")
        self.actor.set_clip_events("Walk", (engine.AnimationEvent("left", .25), engine.AnimationEvent("right", .75)))
        # This course has one walking pace on both decks.
        self.locomotion = engine.Locomotion(idle="Idle", walk="Walk", run="Walk")
        self.locomotion.update(self.actor, self.character)

    def enter(self) -> None:
        self.audio.play("footsteps/music.wav", channel="score", bus="Music", loop=True)

    def update(self, seconds: float) -> None:
        self.elapsed += seconds
        self.platform.position = Position(x=2.5, y=-.15, z=.35*sin(self.elapsed))
        direction = int(self.actions.held(Action.RIGHT)) - int(self.actions.held(Action.LEFT))
        self.character.step(seconds, planar_velocity=Position(x=2*direction))
        self.pose.position = self.character.feet_position
        if self.actions.pressed(Action.MUTE):
            self.effects.muted = not self.effects.muted
        self.locomotion.update(self.actor, self.character)
        playback = self.actor.playback
        surface = self.character.ground_surface
        if playback is not None and surface in ("wood", "metal"):
            for event in playback.events:
                if event.name in ("left", "right"):
                    self.audio.play_at(f"footsteps/{surface}.wav", self.pose.position, bus=self.effects)


if __name__ == "__main__":
    course = FootstepCourse()
    engine.run("Footstep workshop", scene=course.level, controls=course.actions.controls,
               audio=course.audio, fixed_step=engine.FixedStep())
