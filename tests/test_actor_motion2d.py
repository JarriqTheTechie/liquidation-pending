import unittest

import engine
from engine.actor_motion2d import ActorMotion2D, step_actors
from engine.input import Controls, Key, Stick
from engine.navigation2d import Navigation2D
from engine.assets import TextureData


class ActorMotionTests(unittest.TestCase):
    def test_authored_top_down_player_stick_matches_arrow_keys(self):
        def velocity(frame):
            scene = engine.Scene()
            player = scene.add(engine.Transform2D(), name="player")
            scene.actor_motion[player] = ActorMotion2D("top-down", speed=100)
            engine.run_headless(scene=scene, controls=Controls(), ticks=20, inputs=lambda _: frame)
            return scene.motion_bodies[player].velocity

        for key, x, y in ((Key.LEFT, -1, 0), (Key.RIGHT, 1, 0),
                          (Key.UP, 0, 1), (Key.DOWN, 0, -1)):
            with self.subTest(key=key):
                digital = velocity(engine.InputFrame(held=frozenset({key})))
                self.assertEqual(digital, engine.Vec2(100*x, -100*y))
                for strength in (1, .5):
                    analog = velocity(engine.InputFrame(left_stick=Stick(x*strength, y*strength)))
                    self.assertEqual(analog, digital*strength)

    def test_platform_agent_uses_a_ladder_between_authored_walkable_regions(self):
        def region(name,y):
            return {"id":name,"points":[{"x":-20,"y":y-8},{"x":20,"y":y-8},{"x":20,"y":y+8},{"x":-20,"y":y+8}]}
        scene=engine.Scene()
        scene.navigation2d=Navigation2D({"regions":[region("lower",60),region("upper",0)],"links":[
            {"start":{"x":0,"y":60},"end":{"x":0,"y":0},"kind":"ladder","bidirectional":True}]})
        pose=engine.Transform2D(position=engine.Vec2(0,60))
        climber=scene.add(engine.Sprite(TextureData(width=1,height=1,rgba=b"\xff"*4),transform=pose),name="climber")
        scene.add(engine.Transform2D(),name="exit")
        scene.actor_motion[climber]=ActorMotion2D("platformer","follow",60,"exit")
        for _ in range(55):step_actors(scene,1/60,None)
        self.assertAlmostEqual(pose.position.y,5,delta=2)

    def test_top_down_agent_routes_around_wall_beside_platformer(self):
        vec = engine.Vec2
        scene = engine.Scene()
        def actor(name, x, y):
            sprite = engine.Sprite(TextureData(width=1,height=1,rgba=b"\xff"*4),
                                   transform=engine.Transform2D(position=vec(x,y)))
            return scene.add(sprite,name=name)
        walker = actor("scout", 0, 0)
        jumper = actor("jumper", -80, 0)
        target = scene.add(engine.Transform2D(position=vec(128,0)),name="marker")
        wall = scene.add(engine.Transform2D(position=vec(64,0)))
        scene.add_collider(wall,engine.Box2D(28,60),layer=2,mask=1)
        scene.actor_motion[walker] = ActorMotion2D("top-down","follow",100,target.name,16)
        scene.actor_motion[jumper] = ActorMotion2D("platformer","idle")
        distance = []
        for _ in range(205):
            step_actors(scene,1/60,None)
            distance.append(abs(scene.motion_bodies[walker].position.y))
        self.assertGreater(max(distance), 36)
        self.assertAlmostEqual(scene.motion_bodies[walker].position.x,128,delta=3)
        self.assertGreater(scene.motion_bodies[jumper].position.y,100)

    def test_starter_can_claim_authored_player_without_an_extra_tick(self):
        scene = engine.Scene()
        entity = scene.add(engine.Transform2D(),name="player")
        collider = scene.character_collider(entity,engine.Box2D(8,8),layer=1,mask=2)
        scene.actor_motion[entity] = ActorMotion2D("top-down")
        body = scene.character_motion(entity,engine.PlatformerController2D,collider,settings=engine.PlatformerSettings2D())
        step_actors(scene,1/60,None)
        body.step(1/60,horizontal=1)
        self.assertFalse(scene.independent_actors)
        self.assertGreater(body.position.x,0)
        self.assertEqual(body.position.y,0)
