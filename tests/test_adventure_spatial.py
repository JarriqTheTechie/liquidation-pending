import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase

import engine
from engine.adventure_assets import inspect_adventure
from engine.adventure_view import AdventureView
from engine.project import project_manifest
from engine.scene_catalog import CatalogGame
from tests.test_asset_reload import png


class AdventureSpatialTests(TestCase):
    def test_fixed_preview_uses_navigation_and_samples_live_drawables_lights_and_camera(self):
        root=Path(__file__).parents[1]/"engine/example/adventure"
        data=json.loads((root/"campaign.json").read_bytes())
        config=json.loads((root/"game.json").read_bytes())
        data["navigation"]={"regions":[{"id":"yard","points":[{"x":0,"y":0},{"x":400,"y":0},{"x":0,"y":400}]}],"links":[]}
        data["rendering"]={"lights":[{"name":"Sun lamp","radius":30}]}
        def track(target,prop,first,last):
            return {"target":target,"property":prop,"keys":[{"time":0,"value":first},{"time":1,"value":last}]}
        data["timeline"]={"duration":1,"loop":False,"tracks":[track("player","opacity",1,0),
            track("signal-beacon","parameter.0",0,1),track("@light/0","radius",20,60),track("@camera","zoom",1,3)]}
        campaign,_=inspect_adventure(root,config,data)
        view=AdventureView(campaign,engine.AssetDirectory(root),config,None,resume=False)
        self.assertEqual(view.scene.navigation2d.region(engine.Vec2(10,15)),"yard")
        view.advance_preview(.5)
        self.assertAlmostEqual(view.game.state["clock"],.5)
        self.assertAlmostEqual(view.avatar.opacity,.5)
        self.assertAlmostEqual(view.placements["signal-beacon"].animated_parameters[0],.5)
        self.assertAlmostEqual(view.scene.rendering2d.lighting.lights[0].radius,40)
        self.assertAlmostEqual(view.scene.camera2d.zoom,2)
        data["timeline"]["tracks"][0]["target"]="missing-actor"
        with self.assertRaisesRegex(KeyError,"missing-actor"):
            inspect_adventure(root,config,data)

    def test_world_and_hud_instance_share_branch_with_distinct_overrides(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)/"project"
            copytree(Path(__file__).parents[1]/"engine/example/adventure",root)
            folder=root/"scenes";folder.mkdir()
            (root/"paint.png").write_bytes(png(80))
            file="scenes/marker.scene.json"
            (root/file).write_text(json.dumps({"version":1,"world2d":{"transforms":[{},{"parent":0,"position":{"x":8,"y":6}}],
                "entities":[{"kind":"transform","transform":0,"name":"Root"},
                            {"kind":"sprite","transform":1,"name":"flag","texture":"paint.png"}]}}))
            path=root/"campaign.json";data=json.loads(path.read_text())
            data["presentation"]["hudScene"]=file
            marker=data["instances"][0]
            marker["overrides"].update(scene_asset=file,branch_overrides={"flag":{"opacity":.25}})
            path.write_text(json.dumps(data))
            config=json.loads((root/"game.json").read_text())
            campaign,assets=inspect_adventure(root,config)
            self.assertTrue({file,"paint.png"}<=assets)
            view=AdventureView(campaign,engine.AssetDirectory(root),config,Path(directory)/"state",resume=False)
            flag=view.scene.get(view.scene.entity(marker["id"]+".flag"))
            self.assertEqual(flag.opacity,.25)
            world=flag.transform.transform_point(engine.Vec2())
            self.assertEqual(world,engine.Vec2(marker["x"]+8,marker["y"]+6))
            hud=view.scene.get(view.scene.entity("@hud.flag"))
            self.assertEqual(hud.opacity,1)
            self.assertTrue(view.scene.rendering2d.layer(hud.canvas_layer).screen)
            self.assertNotIn(marker["id"],view.placements)
            (root/"scene-catalog.json").write_text(json.dumps({"version":1,"start":"world","scenes":[
                {"id":"world","project":".","starter":"adventure","portals":[]}]}))
            catalog=CatalogGame(root,Path(directory)/"travel")
            active=catalog.hosts["world"][0].scene
            self.assertTrue(active.rendering2d.layer(active.get(active.entity("@hud.flag")).canvas_layer).screen)
            self.assertTrue(project_manifest(root).complete)
