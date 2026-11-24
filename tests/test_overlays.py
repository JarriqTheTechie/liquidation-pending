from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from engine.assets import AssetDirectory, TextureData
from engine.example.fps2.gameplay import Game
from engine.example.fps2.hud import Hud as ClubHud
from engine.example.fps_example.gameplay import RangeGame
from engine.example.fps_example.hud import Hud as RangeHud
from engine.example.gtaclone.engine_bridge import CustomScene, CustomUI, Vec3
from engine.mesh_builder import AtlasRegion
from engine.scene import Scene
from engine.ui import Anchor, Image, ScreenLayout, _region_panel, _screen_uniform
from tests.test_asset_reload import png


class OverlayTests(TestCase):
    def test_atlas_uses_top_left_pixels_and_rejects_invalid_regions(self) -> None:
        panel = _region_panel(AtlasRegion(10, 4, 6, 8), 20, 16)
        self.assertEqual([(v.u, v.v) for v in panel.vertices],
                         [(0.5, 0.25), (0.8, 0.25), (0.8, 0.75), (0.5, 0.75)])
        with self.assertRaises(ValueError):
            _region_panel(AtlasRegion(10, 12, 6, 8), 20, 16)

    def test_lifetime_of_file_backed_image_and_live_layout(self) -> None:
        with TemporaryDirectory() as tmp:
            filename = Path(tmp) / "hud.png"
            filename.write_bytes(png(16))
            assets = AssetDirectory(tmp)
            sprite = Image("hud.png", layout=ScreenLayout(anchor=Anchor.BOTTOM_RIGHT, inset_x=4, inset_y=8))
            scene = Scene([sprite])
            placements, _ = scene._resolve(assets)
            first = placements[0]
            assert isinstance(first, Image) and isinstance(first.texture, TextureData)
            self.assertIs(first.layout, sprite.layout)
            self.assertEqual(first.texture.rgba[0], 16)
            filename.write_bytes(png(127))
            assets.reload("hud.png")
            updated = scene._resolve(assets)[0][0]
            assert isinstance(updated, Image) and isinstance(updated.texture, TextureData)
            self.assertEqual(updated.texture.rgba[0], 127)
            sprite.layout.width = 12
            self.assertEqual(updated.layout.rectangle(100, 80, (1, 1)), (84, 60, 12, 12))

    def test_map_fits_wide_and_narrow_displays_and_rotations_use_pixel_axes(self) -> None:
        layout = ScreenLayout(anchor=Anchor.CENTER, inset_y=-12, fit=(0.62, 0.85))
        for width, height in ((320, 1000), (1920, 1080)):
            x, y, w, h = layout.rectangle(width, height, (600, 400))
            self.assertAlmostEqual(w / h, 1.5)
            self.assertLessEqual(w, width * 0.62)
            self.assertLessEqual(h, height * 0.85)
            self.assertAlmostEqual(x + w / 2, width / 2)
            self.assertAlmostEqual(y + h / 2, height / 2 - 12)
        texture = TextureData(width=1, height=1, rgba=bytes([255]) * 4)
        sprite = Image(texture, layout=ScreenLayout(width=100, height=10, rotation_degrees=90))
        matrix = _screen_uniform(sprite, 800, 450, texture)
        self.assertAlmostEqual(matrix[0], 0)
        self.assertAlmostEqual(matrix[1] * 450 / 2, 100, places=4)
        self.assertAlmostEqual(matrix[4] * 800 / 2, -10, places=4)

    def test_fps_huds_use_original_double_resolution_art_and_stay_centered(self) -> None:
        examples = Path(__file__).resolve().parents[1] / "engine/example"
        bay = RangeHud(AssetDirectory(examples / "fps_example/assets"))
        bay.update(RangeGame(), feedback="idle")
        club = ClubHud(AssetDirectory(examples / "fps2/assets"))
        club.update(Game())
        for objects, region in ((bay.objects, AtlasRegion(0, 956, 60, 60)),
                                (club.objects, AtlasRegion(1520, 48, 100, 100))):
            aim = next(item for item in objects if isinstance(item, Image) and item.region == region)
            assert isinstance(aim.texture, TextureData)
            self.assertTrue(aim.layout.visible)
            for width, height in ((1920, 1080), (960, 540), (512, 720)):
                matrix = _screen_uniform(aim, width, height, aim.texture)
                self.assertEqual((matrix[12], matrix[13]), (0, 0))

    def test_city_radar_and_reticle_keep_pixel_layout_on_resize(self) -> None:
        city = CustomScene(Path(__file__).resolve().parents[1] / "engine/example/gtaclone/assets")
        hud = CustomUI(city, [(Vec3(-20, 0, 0), Vec3(20, 0, 0))])
        for width, height in ((1920, 1080), (400, 900)):
            city.aspect = width / height
            hud.update(health=100, cash=0, weapon="none", wanted=0, position=Vec3(), yaw=90,
                       markers=[(Vec3(0, 0, 5), "car")], aiming=True)
            x, y, w, h = hud._bezel[0].rectangle(width, height, (1, 1))
            self.assertEqual(w, h)
            self.assertTrue(0 < x and x + w < width / 2 and height / 2 < y and y + h < height)
            self.assertEqual(hud._pointer.rotation_degrees, -90)
            centers = []
            for stroke in hud._reticle:
                self.assertTrue(stroke.visible)
                x, y, w, h = stroke.rectangle(width, height, (1, 1))
                centers.append((x + w / 2, y + h / 2))
            self.assertAlmostEqual(sum(x for x, y in centers) / 4, width / 2)
            self.assertAlmostEqual(sum(y for x, y in centers) / 4, height / 2)
