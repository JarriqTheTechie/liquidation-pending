from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from math import inf, nan
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.collision import Bounds, CollisionWorld, Wall
from engine.example.click_to_move import COURSE, DOOR, DOOR_SIZE, WALKER
from engine.geometry import MeshData, Position, Transform, Vertex, WHITE
from engine.validate_scene import main as validate


def box(x: float, y: float, z: float, width: float, height: float, depth: float) -> Wall:
    return Wall(center=Position(x=x,y=y,z=z), bounds=Bounds(width=width,height=height,depth=depth))


def body(world: CollisionWorld, feet: Position, profile: engine.NavigationProfile) -> engine.CharacterController:
    return engine.CharacterController(world, position=feet + Position(y=profile.bounds.height/2), bounds=profile.bounds,
                                      max_slope_degrees=profile.max_slope_degrees, max_step_height=profile.max_step_height)


class StepTests(TestCase):
    def test_inclusive_curb_and_stair_limit_then_oversize_ledge(self) -> None:
        world = CollisionWorld([box(0,-.5,0,12,1,2)])
        for i, top in enumerate((.2,.4,.6,.81)):
            world.register(box(i+1,top/2,0,1,top,2))
        walker = body(world, Position(x=-1), WALKER)
        self.assertEqual(walker.max_step_height, .2)
        reached: set[int] = set()
        for _ in range(240):
            walker.step(1/64, planar_velocity=Position(x=2))
            reached.add(round(100*walker.feet_position.y))
        self.assertTrue({0,20,40,60} <= reached)
        self.assertAlmostEqual(walker.feet_position.y,.6,places=5)
        self.assertAlmostEqual(walker.feet_position.x,3.25,places=5)

    def test_clearance_no_headroom_no_step_and_default_unchanged(self) -> None:
        world = CollisionWorld([box(0,-.5,0,10,1,2), box(1,.1,0,1,.2,2)])
        roof = world.register(box(1,1.57,0,3,.1,2))
        for step in (.2,0.):
            profile = engine.NavigationProfile(name="test", bounds=WALKER.bounds,max_step_height=step)
            walker = body(world, Position(x=-1),profile)
            for _ in range(90):
                walker.step(1/60,planar_velocity=Position(x=2))
            self.assertAlmostEqual(walker.feet_position.x,.25,places=5)
            self.assertAlmostEqual(walker.feet_position.y,0,places=5)
            if step:
                world.remove(roof)
        for invalid in (-.1, nan, inf):
            with self.assertRaises(ValueError):
                engine.CharacterController(world,position=Position(),max_step_height=invalid)


class BakeTests(TestCase):
    def test_exact_world_destination_doorway_and_disconnected_floor(self) -> None:
        level = engine.load_scene(COURSE)
        mesh = level.bake_navigation(WALKER,layers=1)
        self.assertEqual(level.navigation.connections, ())
        self.assertTrue(list(mesh.surfaces()))
        walker = body(level.collision, level.marker("Start").position,WALKER)
        agent = engine.NavigationAgent(walker,mesh)
        goal = Position(x=4.12,z=-.83)
        self.assertEqual(agent.move_to(goal),engine.NavigationStatus.MOVING)
        assert agent.path
        self.assertEqual(agent.path.points[-1],goal)
        crossings = []
        for _ in range(300):
            agent.step(1/60)
            if abs(walker.feet_position.x) < .25:
                crossings.append(walker.feet_position.z)
        self.assertTrue(crossings and all(-1.6 < z < -.4 for z in crossings))
        self.assertEqual(agent.status,engine.NavigationStatus.ARRIVED)
        self.assertLess((walker.feet_position-goal).length(),.081)
        self.assertEqual(agent.move_to(walker.feet_position), engine.NavigationStatus.ARRIVED)
        self.assertEqual(agent.move_to("Island"),engine.NavigationStatus.UNREACHABLE)
        self.assertIsNone(mesh.find_path("Start",Position(x=100)))
        mesh.add_link("outer",center=DOOR,bounds=DOOR_SIZE,enabled=False)
        mesh.add_link("inner",center=DOOR,bounds=DOOR_SIZE,enabled=False)
        mesh.set_link_enabled("outer",True)
        path = mesh.find_path("Start","Exit")
        assert path
        self.assertGreater(max(p.y for p in path.points),.95)
        mesh.set_link_enabled("inner",True)
        reopened = mesh.find_path("Start","Exit")
        assert reopened
        self.assertLess(max(p.y for p in reopened.points),.01)
        debug = engine.CollisionDebug(level.collision,layers=0)
        debug.navigation(mesh,origin="Start")
        self.assertEqual(len({line.color for line in debug.lines()}),2)

    def test_mesh_ramp_when_stairs_exceed_step_limit(self) -> None:
        world = CollisionWorld([box(-2.5,-.25,0,3,.5,4), box(2.5,.05,0,3,1.1,4)])
        # At z=-1 the direct bridge has two .3 m risers. At z=1 it slopes continuously.
        world.register(box(-.5,.15,-1,1,.3,1.25))
        world.register(box(.5,.3,-1,1,.6,1.25))
        vertices = [Vertex(x=x,y=y,z=z,color=WHITE) for x,y in ((-1.25,0.),(1.25,.6)) for z in (.4,1.6)]
        world.register_mesh(MeshData(vertices,[0,1,2,2,1,3]))
        start, goal = Position(x=-2,z=-1), Position(x=2,y=.6,z=-1)
        for step, use_ramp in ((.2, True),(.3,False)):
            profile = engine.NavigationProfile(name="walker",bounds=WALKER.bounds,max_step_height=step)
            mesh = engine.NavigationMesh(world,profile,cell_size=.25)
            agent = engine.NavigationAgent(body(world,start,profile),mesh)
            self.assertEqual(agent.move_to(goal),engine.NavigationStatus.MOVING)
            assert agent.path
            self.assertEqual(any(p.z >= .4 for p in agent.path.points),use_ramp)
            for _ in range(300):
                agent.step(1/60)
            self.assertEqual(agent.status,engine.NavigationStatus.ARRIVED)
        level_only = engine.NavigationProfile(name="flat",bounds=WALKER.bounds,max_slope_degrees=0)
        self.assertIsNone(engine.NavigationMesh(world,level_only,cell_size=.25).find_path(start,goal))

    def test_stacked_floors_triggers_layer_mask_and_headroom(self) -> None:
        world = CollisionWorld([box(0,-.25,0,5,.5,2), box(0,2.75,0,5,.5,2)])
        world.add_trigger("zone",box(0,.8,0,.25,1.6,2))
        world.register(box(0,1.5,0,.3,.6,2),layer=2)
        goal = Position(x=2)
        self.assertIsNone(engine.NavigationMesh(world,WALKER).find_path(Position(x=-2),goal))
        mesh = engine.NavigationMesh(world,WALKER,layers=1)
        self.assertIsNotNone(mesh.find_path(Position(x=-2),goal))
        self.assertIsNone(mesh.find_path(Position(x=-2),Position(x=2,y=3)))

    def test_validator_checks_named_profile_and_both_markers(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder)/"narrow.json"
            world = CollisionWorld([box(0,-.25,0,3,.5,5), box(-1,.9,0,1.3,1.8,.5),
                                    box(1,.9,0,1.3,1.8,.5)])
            level = engine.SceneFile(scene=engine.Scene(),assets=engine.AssetDirectory(Path(folder)),collision=world,
                                     markers={"Lobby":Transform(position=Position(z=-2)),
                                              "Exit":Transform(position=Position(z=2))})
            engine.save_scene(path,level)
            for name, width, expected in (("scout",".5",0),("hauler","1",1)):
                out = StringIO()
                with redirect_stderr(out), redirect_stdout(out):
                    status = validate([str(path),"--profile",name,width,"1.4",".5","45",".2",
                                       "--require-route",name,"Lobby","Exit"])
                self.assertEqual(status,expected)
                if expected:
                    for term in (name,"Lobby","Exit","unreachable"):
                        self.assertIn(term,out.getvalue())

    def test_click_to_move_headless_replay(self) -> None:
        from tests.verify_click_to_move import check, replay
        check(replay(None))
