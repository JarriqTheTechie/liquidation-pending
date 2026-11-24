"""Drive the workshop inspector through pointer picks, gizmo drags, typed edits and playback."""

import ctypes as c
from itertools import count
from math import sqrt
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import engine
from engine import _gpu_types as t, sdl
from engine.collision import BoxCollider
from engine.example import click_to_move
from engine.example.inspector_workshop import InspectorWorkshop
from engine.geometry import Position
from engine.input import Button, Controls, InputFrame, Key, MouseButton, PointerPosition, Viewport
from engine.raycast import Ray
from engine.scene import _GeometryScene
from tests.gpu_readback import pixels


START = Position(x=-1, y=.4, z=sqrt(3)-1)
AXIS = Position(x=.5, z=-sqrt(3)/2)
SPARE = Position(x=3, y=.4, z=1)
TICKS = 535


def check_pose(level: engine.SceneFile, name: str, expected: Position) -> None:
    instance = level.instance(name)
    shape = level.part_collider(name, "body").collider
    assert isinstance(shape, BoxCollider)
    for actual in (instance.transform.position, level.model(name).part("Crate").to_world(Position()),
                   shape.transform.to_world(shape.center)):
        assert (actual-expected).length() < 2e-5, (name, actual, expected)


class Scenario:
    def __init__(self, workshop: InspectorWorkshop) -> None:
        self.workshop = workshop
        self.tick = 0
        self.first_crossed = False
        self.high_point = 0.
        self.first_click: PointerPosition | None = None

    def frame(self, tick: int, view: Viewport) -> InputFrame:
        down: set[Button] = set()
        point: Position | None = None
        if tick in (0,176,220):
            down.add(Key.I)
        if tick in (2,222):
            point = Position(x=4, z=-1)
            down.add(MouseButton.LEFT)
        if tick in (178,206):
            point = START + (AXIS if tick == 206 else Position()) + Position(y=.4)
            down.add(MouseButton.LEFT)
        if tick in (180,181,182):
            point = START + AXIS.scaled(1.1 if tick == 180 else 2.1)
            if tick != 182:
                down.add(MouseButton.LEFT)
        if tick in (184,188,197,186,199):
            down.update((Key.LEFT_CTRL, Key.Y if tick in (186,199) else Key.Z))
        keys = {190:Key.G, 192:Key.DIGIT_1, 193:Key.PERIOD, 194:Key.DIGIT_0, 195:Key.ENTER,
                201:Key.S, 203:Key.L, 208:Key.G, 209:Key.DIGIT_1, 210:Key.ENTER,
                214:Key.S, 216:Key.B, 218:Key.L}
        if tick in keys:
            down.add(keys[tick])
        pointer = self.workshop.level.camera.project(point, view) if point is not None else None
        if tick == 2:
            self.first_click = pointer
        if tick == 222:
            assert pointer is not None and pointer == self.first_click
        edges = None
        if Key.LEFT_CTRL in down:
            letter = Key.Z if Key.Z in down else Key.Y
            edges = ((Key.LEFT_CTRL, frozenset[Button]()), (letter, frozenset[Button]({Key.LEFT_CTRL})))
        return InputFrame(viewport=view, held=frozenset(down), pointer=pointer, focused=True, presses=edges)

    def observe(self, seconds: float) -> None:
        # The runtime calls this immediately before the scene's next interactive update.
        tick = self.tick-1
        workshop = self.workshop
        if tick >= 0:
            check_pose(workshop.level, "Spare crate", SPARE)
        play = workshop.play
        if play is not None:
            feet = play.body.feet_position
            if tick < 175 and abs(feet.x) < .25 and abs(feet.z+1) < .2:
                self.first_crossed = True
            if tick > 222:
                self.high_point = max(self.high_point, feet.y)
            if tick in (175,TICKS-1):
                assert play.agent.status == engine.NavigationStatus.ARRIVED, (tick,play.agent.status,feet)
                assert (feet - Position(x=4,z=-1)).length() < .085
            if tick in (2,222):
                path = play.agent.path
                assert path and (max(p.y for p in path.points) > .95) == (tick == 222)
        if tick in (178,206):
            selected = workshop.editor.selected
            assert selected is not None and selected.name == "Door crate", (tick, selected)
            assert workshop.editor.hit and workshop.editor.hit.collider_name == "body"
        steps = {182:1, 184:0, 186:1, 188:0, 195:1, 197:0, 199:1, 203:1, 210:2, 218:2}
        if tick in steps:
            check_pose(workshop.level,"Door crate",START + AXIS.scaled(steps[tick]))
        if tick in (201,214):
            saved = engine.load_scene(workshop.save_path)
            check_pose(saved,"Door crate",START + AXIS.scaled(1 if tick == 201 else 2))
            check_pose(saved,"Spare crate",SPARE)
            assert len(saved.scene.entities) == 11
        if tick in (216,218):
            hit = workshop.level.pick(Ray(origin=Position(x=-2,y=.4,z=-1), direction=Position(x=1)))
            assert hit and hit.entity and hit.entity.name == "Door crate"
            path = workshop.mesh.find_path("Start","Exit")
            assert path and max(p.y for p in path.points) > .95
        self.tick += 1
        if self.tick == TICKS + 1:
            assert self.first_crossed and self.high_point > .95, (self.first_crossed,self.high_point)
            engine.request_quit()


def replay_headless(path: Path) -> None:
    workshop = InspectorWorkshop(path)
    scenario = Scenario(workshop)
    engine.run_headless(scene=workshop.manager, controls=workshop.controls, fixed_step=engine.FixedStep(hz=64),
                        inputs=lambda tick: scenario.frame(tick, Viewport()), on_update=scenario.observe, ticks=TICKS+1)
    assert scenario.tick == TICKS+1


def replay_window(path: Path, driver: str) -> None:
    # Start the user-facing --inspect command and push actual SDL events through the runtime poll loop.
    scenario: Scenario | None = None
    highlighted = 0
    api = sdl.load()
    push = c.CDLL(str(Path(sdl.__file__).parent/".native"/"SDL3.dll")).SDL_PushEvent
    push.argtypes, push.restype = [c.POINTER(sdl.Event)], c.c_bool
    poll = api.SDL_PollEvent
    last_tick = -1
    held: frozenset[Button] = frozenset()
    pointer = PointerPosition(x=0,y=0)

    def send(event: sdl.Event) -> None:
        assert push(c.byref(event)), api.SDL_GetError()

    def button_event(button: Button, down: bool) -> None:
        e = sdl.Event()
        if isinstance(button, Key):
            e.type = sdl.EVENT_KEY_DOWN if down else sdl.EVENT_KEY_UP
            e.keyboard.scancode, e.keyboard.down = button.value, down
        elif isinstance(button, MouseButton):
            e.type = sdl.EVENT_MOUSE_BUTTON_DOWN if down else sdl.EVENT_MOUSE_BUTTON_UP
            e.mouse_button.button, e.mouse_button.down = button.value, down
            e.mouse_button.x, e.mouse_button.y = pointer.x, pointer.y
        else:
            raise AssertionError(button)
        send(e)

    def poll_input(event: sdl.Event) -> bool:
        nonlocal last_tick, held, pointer
        assert scenario is not None
        if last_tick != scenario.tick:
            last_tick = scenario.tick
            frame = scenario.frame(last_tick,scenario.workshop.controls.viewport)
            if last_tick == 0:
                e = sdl.Event()
                e.type = sdl.EVENT_WINDOW_FOCUS_GAINED
                send(e)
            if frame.pointer is not None:
                pointer = frame.pointer
                e = sdl.Event()
                e.type = sdl.EVENT_MOUSE_MOTION
                e.motion.x, e.motion.y = pointer.x, pointer.y
                send(e)
            for button in held - frame.held:
                button_event(button, False)
            for button in sorted(frame.held-held, key=lambda b: b != Key.LEFT_CTRL):
                button_event(button, True)
            held = frame.held
        return poll(event)

    prepare = _GeometryScene.depth_target

    def capture(renderer: _GeometryScene, width: int, height: int) -> t.DepthStencilTargetInfo:
        nonlocal highlighted
        assert scenario is not None
        assert renderer.api.SDL_GetGPUDeviceDriver(renderer.device).decode() == driver
        depth = prepare(renderer, width, height)
        if scenario.tick == 179 and not highlighted:
            assert any(isinstance(label, engine.Text) and "Door crate / body" in label.text
                       for label in renderer.labels.values())
            visible, stride = pixels(renderer, width, height, depth)
            with patch.object(scenario.workshop.debug, "enabled", False):
                plain, _ = pixels(renderer, width, height, depth)
            highlighted = sum(visible[offset] != plain[offset] for row in range(height)
                              for offset in range(4*row*stride+1, 4*(row*stride+width), 4))
            assert highlighted > 30, (driver, highlighted)
        return depth

    run = engine.run

    def launch(title: str, *, scene: engine.SceneManager, controls: Controls,
               debug: engine.CollisionDebug, fixed_step: engine.FixedStep) -> None:
        nonlocal scenario
        workshop = getattr(scene.current.on_update, "__self__", None)
        assert isinstance(workshop, InspectorWorkshop) and workshop.save_path == path
        scenario = Scenario(workshop)
        run(title, scene=scene, controls=controls, debug=debug, fixed_step=fixed_step, on_update=scenario.observe)

    with (patch.dict(os.environ,SDL_GPU_DRIVER=driver), patch.object(api,"SDL_PollEvent",poll_input),
          patch("engine._runtime.perf_counter",side_effect=count(0.,1/64)), patch.object(_GeometryScene,"depth_target",capture),
          patch.object(engine,"run",launch), patch.object(sys,"argv",["click_to_move","--inspect","--save",str(path)])):
        click_to_move.main()
    assert highlighted and scenario is not None and scenario.tick == TICKS+1


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        replay_headless(root/"headless.json")
        print("Headless inspector replay passed",flush=True)
        for backend in ("direct3d12","vulkan"):
            replay_window(root/f"{backend}.json",backend)
            print(f"{backend} passed the SDL pointer and keyboard inspector replay",flush=True)
