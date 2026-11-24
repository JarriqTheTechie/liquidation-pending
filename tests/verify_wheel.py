"""Windows x64 acceptance test. Pass the wheel path on the command line."""

from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import venv
from zipfile import ZipFile


def verify(wheel: Path) -> None:
    source = Path(__file__).resolve().parents[1]
    with ZipFile(wheel) as archive:
        required = {"engine/py.typed", "engine/.native/SDL3.dll", "engine/.native/lp_collision_v3.dll",
                    "engine/.native/LICENSE.txt", "engine/shaders/vertex.dxil", "engine/shaders/fragment.dxil",
                    "engine/shaders/vertex.spv", "engine/shaders/fragment.spv"}
        assert required.issubset(archive.namelist()), required.difference(archive.namelist())
        assert not any(name.startswith(("engine/example/", "proj/")) for name in archive.namelist())
        patterns = ("engine/*.py", "engine/native/*.py", "engine/native/*.c", "engine/native/*.h",
                    "engine/shaders/*.dxil", "engine/shaders/*.spv", "engine/shaders/*.metal")
        expected = {p.relative_to(source).as_posix(): p for pattern in patterns for p in source.glob(pattern)}
        native_files = {"engine/.native/SDL3.dll", "engine/.native/lp_collision_v3.dll", "engine/.native/LICENSE.txt"}
        runtime = {name for name in archive.namelist() if name.startswith("engine/")}
        allowed = expected.keys() | native_files | {"engine/py.typed"}
        assert runtime == allowed, runtime.symmetric_difference(allowed)
        for name, path in expected.items():
            assert archive.read(name) == path.read_bytes(), f"Packaged file is stale: {name}"

    with TemporaryDirectory() as tmp:
        project = Path(tmp)
        venv.EnvBuilder(with_pip=True).create(project / "venv")
        python = project / "venv/Scripts/python.exe"
        subprocess.run([python, "-I", "-m", "pip", "install", "--disable-pip-version-check",
                        "--no-index", "--no-deps", wheel], cwd=project, check=True)
        main = project / "main.py"
        main.write_text("import engine\nengine.run()\n", encoding="utf-8")
        subprocess.run([python, "-I", "-c", DEFAULT_WINDOW], cwd=project, timeout=30, check=True)
        main.write_text(MESH_PROJECT, encoding="utf-8")
        subprocess.run([python, "-I", main], cwd=project, timeout=30, check=True)
        course = Path(__file__).resolve().parents[1] / "engine/example/levels/arrival.json"
        subprocess.run([python, "-I", "-m", "engine.validate_scene", course, "--require-entity", "exit_gate",
                        "--require-marker", "checkpoint"], cwd=project, timeout=30, check=True)
        gates = course.with_name("gates.json")
        subprocess.run([python, "-I", "-c", NAVIGATION_PROJECT, course.with_name("navigation.json")],
                       cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", BAKED_NAVIGATION_PROJECT, course.with_name("click_to_move.json")],
                       cwd=project, timeout=90, check=True)
        subprocess.run([python, "-I", "-m", "engine.validate_scene", gates, "--require-part", "left_gate", "Hinge",
                        "--require-clip", "left_gate", "Open"],
                       cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", MODEL_PROJECT, gates], cwd=project, timeout=30, check=True)
        walker = source / "engine/example/assets/walker.glb"
        subprocess.run([python, "-I", "-c", SKIN_PROJECT, walker], cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", FEATURES_PROJECT], cwd=project, timeout=30, check=True,
                       env={**os.environ, "SDL_AUDIO_DRIVER": "dummy"})


BAKED_NAVIGATION_PROJECT = """
import sys
import engine
from engine.collision import Bounds
from engine.geometry import Position

level = engine.load_scene(sys.argv[1])
profile = engine.NavigationProfile(name="Walker", bounds=Bounds(width=.5, height=1.4, depth=.5),
                                   max_step_height=.2)
mesh = level.bake_navigation(profile)
assert mesh.find_path("Start", "Exit") is not None
assert mesh.find_path("Start", "Island") is None
spawn = level.marker("Start").to_world(Position())
controller = engine.CharacterController(level.collision, position=spawn + Position(y=profile.bounds.height / 2),
                                       bounds=profile.bounds, max_step_height=profile.max_step_height)
agent = engine.NavigationAgent(controller, mesh)
assert agent.move_to("Exit") == engine.NavigationStatus.MOVING
engine.run_headless(scene=level, ticks=400, on_update=lambda seconds: agent.step(seconds))
assert agent.status == engine.NavigationStatus.ARRIVED, (agent.status, controller.feet_position)
assert agent.move_to("Island") == engine.NavigationStatus.UNREACHABLE
print("Installed navigation bake found the doorway and rejected the disconnected platform.")
"""


NAVIGATION_PROJECT = """
import sys
import engine
from engine.collision import Bounds, Wall
from engine.geometry import Position
level = engine.load_scene(sys.argv[1])
level.collision.register(Wall(center=Position(y=-.5), bounds=Bounds(width=20,height=1,depth=12)))
body = engine.CharacterController(level.collision, position=Position(x=-5,y=.9,z=-1))
agent = engine.NavigationAgent(body, level.navigation)
assert agent.move_to(Position(x=4,z=-1)) == engine.NavigationStatus.MOVING
engine.run_headless(scene=level, ticks=80, fixed_step=engine.FixedStep(hz=64), on_update=lambda dt: agent.step(dt))
assert -3 < body.position.x < 0
level.navigation.set_enabled("Junction","Exit",False)
agent.step(1/64)
assert "Crest" in agent.path.waypoints
level.navigation.set_enabled("Junction","Ramp entry",False)
stopped = agent.step(1/64)
assert agent.status == engine.NavigationStatus.UNREACHABLE and agent.step(1/64) == stopped
print("Installed navigation replanned the walking route and stopped at a disconnected destination.")
"""


SKIN_PROJECT = """
from pathlib import Path
import sys
import engine
from engine.geometry import Position
path = Path(sys.argv[1])
level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory(path.parent))
for name, x in (("left",-1),("right",1)):
    level.scene.add(engine.Model(path.name, position=Position(x=x,z=4)), name=name)
    level.model(name).play("Idle", loop=True)
player = level.model("left").crossfade("Walk", seconds=.25, loop=True)
engine.run_headless(scene=level,ticks=16,fixed_step=engine.FixedStep(hz=64))
assert abs(level.model("left").part("LeftArm").roll_degrees) > 40
assert level.model("right").part("LeftArm").roll_degrees == 0
frames = 0
def tick(seconds):
    global frames
    frames += 1
    if frames == 3: engine.request_quit()
engine.run(scene=level,light=engine.DirectionalLight(shadows=engine.ShadowSettings(resolution=64)),on_update=tick)
assert frames == 3
"""


FEATURES_PROJECT = """
from contextlib import ExitStack
from enum import Enum, auto
from threading import Event
from unittest.mock import patch
import wave

import engine
from engine import sdl
from engine.assets import TextureData
from engine.geometry import Color, MeshData, Position, Vertex
from engine.input import ActionMap, Controls, Key
from engine.scene import SceneObject

controls = Controls(mouse_look=True)
engine.InputFrame(mouse_delta_y=7, mouse_delta_x=-3).apply(controls)
snapshot = engine.InputFrame.capture(controls)
assert (snapshot.mouse_delta_x, snapshot.mouse_delta_y) == (-3, 7)

builder = engine.MeshBuilder()
builder.add_mesh(MeshData.cube())
cube, = builder.build()
lit = engine.Material(lit=True, alpha_cutoff=.35)
image = TextureData(width=2, height=1, rgba=bytes((255,0,0,0, 0,255,0,128)))
region = engine.AtlasRegion(1, 0, 1, 1)
layout = engine.ScreenLayout(width=12, height=12, anchor=engine.Anchor.CENTER)
mesh = MeshData.triangle(*[Vertex(x=x, y=y, color=Color(1,1,1)) for x,y in ((-.5,-.5),(.5,-.5),(0,.5))])
objects = [SceneObject(mesh=cube, position=Position(z=4), material=lit),
           SceneObject(mesh=cube, position=Position(x=12, z=4), material=lit),
           engine.Image(image, region=region, layout=layout), engine.FilledRect(layout=layout),
           engine.ScreenMesh(mesh, layout=layout)]
sun = engine.DirectionalLight(shadows=engine.ShadowSettings(resolution=64))

with wave.open("cue.wav", "wb") as sound:
    sound.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
    sound.writeframes(bytes([128])*160)
audio = engine.Audio()
class Action(Enum):
    JUMP = auto()
actions = ActionMap({Action.JUMP: (Key.SPACE,)})
settings = engine.PlayerSettings("settings.json")
effects = audio.bus("Effects")
actions.rebind(Action.JUMP, (Key.E,))
effects.volume = .375
settings.save(actions, {"Effects": effects})
actions.rebind(Action.JUMP, (Key.SPACE,))
effects.volume = 1
assert settings.restore(actions, {"Effects": effects})
assert effects.volume == .375 and actions.bindings[Action.JUMP] == (Key.E,)
api = sdl.load()
recorded = []
refilled = Event()
submissions = {}
begin_pass = api.SDL_BeginGPURenderPass
draw = api.SDL_DrawGPUIndexedPrimitives
put = api.SDL_PutAudioStreamData
def begin(*args):
    result = begin_pass(*args)
    recorded.append([])
    return result
def draw_mesh(render_pass, count, *args):
    recorded[-1].append(count)
    return draw(render_pass, count, *args)
def put_samples(stream, data, size):
    result = put(stream, data, size)
    key = stream.value
    submissions[key] = submissions.get(key, 0) + 1
    if submissions[key] >= 2:
        refilled.set()
    return result

frame = 0
def update(seconds):
    global frame
    frame += 1
    if frame == 1:
        audio.play("cue.wav", channel="ambience", loop=True, bus="Music")
        audio.play("cue.wav", channel="effect", bus=effects)
        audio.stop(channel="effect")
        assert refilled.wait(3), "The loop must refill while the render thread is idle"
        spatial = audio.play_at("cue.wav", Position(x=2), loop=True, bus=effects)
        assert spatial.playing
        spatial.stop()
        audio.stop(channel="ambience")
    if frame == 3:
        engine.request_quit()

with ExitStack() as patches:
    patches.enter_context(patch.object(api, "SDL_BeginGPURenderPass", begin))
    patches.enter_context(patch.object(api, "SDL_DrawGPUIndexedPrimitives", draw_mesh))
    patches.enter_context(patch.object(api, "SDL_PutAudioStreamData", put_samples))
    level = engine.SceneFile(scene=engine.Scene(objects), assets=engine.AssetDirectory("."), lights=[engine.SpotLight()])
    engine.run("Installed engine features", scene=level, light=sun, audio=audio, asset_dir=".",
               on_update=update)
assert len(submissions) >= 2, submissions
# Both cubes cast; only the on-screen one enters the three camera passes.
assert recorded == [[36,36]] + [[36,6,6,3]] * 3, recorded
print("Installed engine rendered cached shadows and overlays, culled a cube, replayed 2-axis input, and looped WAV audio.")
"""


MODEL_PROJECT = """
import sys
from unittest.mock import patch
import engine
from engine import sdl

level = engine.load_scene(sys.argv[1])
from engine.geometry import Position
from engine.raycast import Ray
ray = Ray(origin=Position(x=1.55, y=1.05, z=-2), direction=Position(z=1))
assert level.collision.raycast(ray).collider is level.part_collider("right_gate", "bar").collider
from engine.input import Controls
controls = Controls()
focus = level.track_focus(controls, max_distance=10)
level.camera.position = Position(x=1.55, y=1.05, z=-6)
assert level.pick_center().entity is level.scene.entity("right_gate")
assert level.pick(ray).registration is level.part_collider("right_gate", "bar")
player = level.model("left_gate").play("Open")
hinge = level.model("left_gate").part("Hinge")
right = level.model("right_gate").part("Hinge")
frames = 0

def update(seconds):
    global frames
    assert player.time > 0 and hinge.roll_degrees > 0
    assert focus.current.entity is level.scene.entity("right_gate")
    frames += 1
    if frames == 3:
        engine.request_quit()

api = sdl.load()
with patch.object(api, "SDL_DrawGPUIndexedPrimitives", wraps=api.SDL_DrawGPUIndexedPrimitives) as draws:
    engine.run("Installed multi-part model", scene=level, on_update=update,
               on_frame=lambda dt: engine.InputFrame(focused=True, active_device=engine.InputDevice.GAMEPAD).apply(controls))
assert draws.call_count == 18 and right.roll_degrees == 0
level.scene.remove(level.scene.entity("right_gate"))
assert level.collision.raycast(ray) is None
print("Installed model renderer played the left gate and removed the right gate's collider.")
"""


DEFAULT_WINDOW = """
import runpy
from unittest.mock import patch
import engine
from engine import sdl

api = sdl.load()
submit = api.SDL_SubmitGPUCommandBuffer
frames = 0

def finish_frame(command):
    global frames
    result = submit(command)
    frames += 1
    if frames == 3:
        engine.request_quit()
    return result

with patch.object(api, "SDL_SubmitGPUCommandBuffer", side_effect=finish_frame):
    runpy.run_path("main.py", run_name="__main__")
assert frames == 3
print("Two-line window submitted three frames and closed.")
"""


MESH_PROJECT = """
from pathlib import Path
import sys

import engine
from unittest.mock import patch
from engine import sdl
from engine.collision import Bounds, CollisionWorld, Wall
from engine.geometry import MeshData, Position
from engine.scene import SceneObject

assert Path(engine.__file__).resolve().is_relative_to(Path(sys.prefix))
box = Bounds(width=1, height=1, depth=1)
world = CollisionWorld([Wall(bounds=box, center=Position())])
assert world.would_collide(box, at=Position())
body = engine.CharacterController(world, position=Position(y=2), bounds=box)
for _ in range(64):
    body.step(1/64)
assert body.grounded and abs(body.position.y - 1) < 1e-6
assert body.step(1/64, jump=True).y > 1 and not body.grounded
events = []
zone = world.add_trigger("landing", Wall(center=body.position, bounds=box), on_enter=events.append)
body.step(1/64)
assert len(events) == 1 and events[0].trigger is zone
assert zone in world.overlap_all(box, at=body.position)
from engine.geometry import Transform
level = engine.SceneFile(scene=engine.Scene(), assets=engine.AssetDirectory("."), collision=world,
                         markers={"start": Transform(position=body.position)})
engine.save_scene("level.json", level)
loaded = engine.load_scene("level.json", required_markers=["start"])
assert loaded.marker("start").position == body.position
assert loaded.collision.trigger("landing").on_enter is None
engine.run_headless(scene=loaded, ticks=1)
from time import monotonic, sleep
placement = engine.RegionPlacement("platform", SceneObject(mesh=MeshData.cube(), position=Position()))
tile = engine.Region(name="yard", center=Position(), bounds=box, source=lambda: engine.RegionData((placement,)))
regions = engine.RegionStreamer(loaded, [tile], enter_distance=1, leave_distance=2)
deadline = monotonic() + 5
while not regions.loaded and monotonic() < deadline:
    regions.update(Position())
    sleep(.001)
assert loaded.scene.entity("yard/platform") in loaded.scene.entities
regions.update(Position(x=10))
assert not regions.loaded
regions.close()
frames = 0
def update(seconds):
    global frames
    frames += 1
    if frames == 3:
        engine.request_quit()
surface = world.register_mesh(MeshData.panel(width=1, height=1), transform=Transform(position=Position(z=4)))
assert world.sweep(box, at=Position(z=2), displacement=Position(z=50)).collider is surface.collider
cube = SceneObject(mesh=MeshData.cube(), position=Position(z=4))
api = sdl.load()
loaded.scene.add(cube)
with patch.object(api, "SDL_DrawGPUIndexedPrimitives", wraps=api.SDL_DrawGPUIndexedPrimitives) as draws:
    engine.run("Installed level", scene=loaded, on_update=update)
assert frames == draws.call_count == 3
print("Installed level rendered three mesh frames and passed overlap, trigger and marker checks.")
"""


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
