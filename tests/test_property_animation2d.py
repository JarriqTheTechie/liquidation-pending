import unittest
import engine
from engine.assets import TextureData
from engine.property_animation2d import PropertyAnimation2D


class TimelineTests(unittest.TestCase):
    def test_actor_material_and_camera_sample_the_same_clock(self):
        scene=engine.Scene()
        sprite=engine.Sprite(TextureData(width=1,height=1,rgba=b"\xff"*4))
        scene.add(sprite,name="actor")
        def track(target,prop,start,end,mode="linear"):
            return {"target":target,"property":prop,"interpolation":mode,
                    "keys":[{"time":0,"value":start},{"time":2,"value":end}]}
        scene.property_animation=PropertyAnimation2D({"duration":2,"loop":False,"tracks":[
            track("actor","position.x",0,100),track("actor","parameter.0",0,1),
            track("@camera","zoom",1,3),track("actor","opacity",1,.5,"step")]})
        scene._advance_animations(.5)
        self.assertEqual((sprite.transform.position.x,sprite.animated_parameters[0],scene.camera2d.zoom,sprite.opacity),
                         (25,.25,1.5,1))
        scene._advance_animations(3)
        self.assertEqual(sprite.opacity,.5)
