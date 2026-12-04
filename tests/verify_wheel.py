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
        required = {"engine/py.typed", "engine/control_art/default.svg", "engine/.native/SDL3.dll", "engine/.native/lp_collision_v3.dll",
                    "engine/.native/LICENSE.txt", "engine/.native/lp_vector_v1.dll", "engine/shaders/vertex.dxil", "engine/shaders/fragment.dxil",
                    "engine/shaders/vertex.spv", "engine/shaders/fragment.spv", "engine/shaders/edge_smoothing.material.json"}
        assert required.issubset(archive.namelist()), required.difference(archive.namelist())
        assert not any(name.startswith(("engine/example/", "proj/")) for name in archive.namelist())
        patterns = ("engine/*.py", "engine/control_art/*.svg", "engine/native/*.py", "engine/native/*.c", "engine/native/*.h",
                    "engine/native/vector_vendor/**/*", "engine/shaders/*.dxil", "engine/shaders/*.spv", "engine/shaders/*.metal",
                    "engine/shaders/edge_smoothing.material.json")
        expected = {p.relative_to(source).as_posix(): p for pattern in patterns for p in source.glob(pattern) if p.is_file()}
        native_files = {"engine/.native/SDL3.dll", "engine/.native/lp_collision_v3.dll", "engine/.native/lp_vector_v1.dll", "engine/.native/LICENSE.txt"}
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
        subprocess.run([python, "-I", "-c", RULE_PROJECT], cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", CUTOUT_PROJECT, source / "engine/example/bellhop/art/courier.png"],
                       cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", VECTOR_PROJECT], cwd=project, timeout=30, check=True)
        subprocess.run([python, "-I", "-c", DEFAULT_WINDOW], cwd=project, timeout=30, check=True)
        main.write_text(MESH_PROJECT, encoding="utf-8")
        subprocess.run([python, "-I", main], cwd=project, timeout=30, check=True)
        course = Path(__file__).resolve().parents[1] / "engine/example/levels/arrival.json"
        workshop = source / "engine/example/scrolling_room/main.py"
        subprocess.run([python, "-I", workshop, "--smoke"], cwd=project, timeout=30, check=True)
        depot = source / "engine/example/depot/main.py"
        subprocess.run([python, "-I", depot, "--level", "sorting", "--smoke"], cwd=project, timeout=30, check=True)
        tower = source / "engine/example/bellhop/levels/tower.json"
        subprocess.run([python, "-I", "-c", TILE_PROJECT, tower], cwd=project, timeout=30, check=True)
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


VECTOR_PROJECT = """
import json
from pathlib import Path
import engine
from engine.project import discover
root = Path.cwd()
Path("jewel.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="14" height="12" viewBox="0 0 14 12"><path id="gem" fill="#34bd77" d="M1 5 Q7 -3 13 5 L7 11 Z"/></svg>')
level = engine.SceneFile(scene=engine.Scene(art_profile="vector"), assets=engine.AssetDirectory(root))
level.scene.add(engine.Sprite("jewel.svg", size=engine.Vec2(45,38)), name="jewel")
engine.save_scene("vector.json", level)
restored=engine.load_scene("vector.json")
assert restored.scene.art_profile=="vector"
manifest=discover([root/"vector.json"], project=root)
assert manifest.complete and {f.path.name for f in manifest.files}=={"jewel.svg","vector.json"}
count=0
def frame(_):
    global count
    count+=1
    if count>=3: engine.request_quit()
engine.run("Installed SVG smoke", scene=engine.SceneManager(restored), asset_dir=root, window_size=(160,100), on_frame=frame)
assert count>=3
"""


CUTOUT_PROJECT = """
import json
import shutil
import sys
from pathlib import Path
import engine
from engine.project import discover

root = Path.cwd()
shutil.copyfile(sys.argv[1], "part.png")
Path("rig.json").write_text(json.dumps({"version": 1, "bones": [{"id": "hinge"}],
    "parts": [{"id": "lever", "bone": "hinge", "texture": "part.png"}],
    "clips": {"open": {"duration": 1, "loop": False, "tracks": {"hinge": [
        {"time": 0}, {"time": 1, "rotation_degrees": 60}]}}}}))
level = engine.SceneFile(scene=engine.Scene(art_profile="hand-painted"), assets=engine.AssetDirectory(root))
lever = engine.CutoutRig(level.assets, "rig.json", sampling="linear", initial_clip="open")
Path("lever-controller.json").write_text(json.dumps({"version":1,"initial":"ready","inputs":{},"events":["use"],
    "states":{"ready":"open","activated":"open"},"transitions":[{"id":"pull","from":"ready","to":"activated","event":"use","restart":True}]}))
engine.AnimationController2D.load(level.assets, "lever-controller.json", lever)
level.scene.add(lever, name="lever")
engine.save_scene("room.json", level)
loaded = engine.load_scene("room.json", required_clips=[("lever", "open")]).scene
rig = loaded.get(loaded.entity("lever"))
assert loaded.art_profile == "hand-painted" and isinstance(rig, engine.CutoutRig)
assert rig.animation_controller.step(events=["use"])["id"] == "pull"
rig.seek(.5)
assert rig.bones["hinge"].rotation_degrees == 30
assert {f.path.name for f in discover([root / "room.json"], project=root).files} == {
    "room.json", "rig.json", "part.png", "lever-controller.json"}
"""


RULE_PROJECT = """
from engine.rule_catalog import catalog
from engine.rules import empty_rules, instantiate_template, run_scenario

events = catalog("bellhop")
assert len(events) >= 300 and any(e["id"] == "jump.launched" and e["available"] for e in events)
rooms = {"hall":{"objects":[{"id":"gem","kind":"pickup"},{"id":"out","kind":"door"}]}}
fragment = instantiate_template("key-door", {"key":"hall/gem","door":"hall/out"}, "vault")
document = empty_rules()
document.update((k,fragment[k]) for k in ("rules","groups","variables","initial"))
assert run_scenario(document, fragment["scenarios"][0], rooms)["passed"]
"""


TILE_PROJECT = """
from pathlib import Path
import sys
import engine
from engine.project import discover

source = Path(sys.argv[1])
level = engine.load_scene(source, required_clips=[("courier", "walk")])
assert discover([source]).complete
scene = level.scene
tile_layers = [item for item in scene.objects if isinstance(item, engine.TileLayer)]
assert tile_layers and scene.collision2d is not None
assert any(c.one_way for c in scene.collision2d.colliders)
actor = scene.get(scene.entity("courier"))
assert isinstance(actor, engine.Sprite)
actor.play("walk")
engine.run_headless(scene=level, ticks=8)
assert actor.playing and actor.frame_index > 0
layer = tile_layers[0]
original = layer.cell(0, 0)
layer.set_cell(0, 0, 1 if original == 0 else 0)
target = Path("roundtrip.json")
engine.save_scene(target, level)
copy = engine.load_scene(target)
roundtrip = next(item for item in copy.scene.objects if isinstance(item, engine.TileLayer))
assert roundtrip.cell(0, 0) == layer.cell(0, 0)

world = engine.CollisionWorld2D()
test_scene = engine.Scene(collision2d=world)
platform_pose = engine.Transform2D(position=engine.Vec2(0, 22))
platform = test_scene.add_collider(test_scene.add(platform_pose), engine.Box2D(100, 4), one_way=True)
body = test_scene.add_collider(test_scene.add(engine.Transform2D(position=engine.Vec2(0, 12))), engine.Box2D(12, 16))
control = engine.PlatformerController2D(world, body, settings=engine.PlatformerSettings2D(jump=400))
assert control.support is platform
platform_pose.position = engine.Vec2(4, 22)
assert control.step(1/64).travel.x == 4
jump = control.step(1/64, jump_pressed=True, jump_held=True)
assert jump.velocity.y < -380 and jump.support is None
"""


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
