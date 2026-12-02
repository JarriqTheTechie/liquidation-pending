"""Check placement preview artwork against native room artwork."""

from unittest import TestCase

from engine.assets import TextureData
from engine.character2d import TopDownController2D
from engine.collision2d import Box2D
from engine.object_mechanics import RoomObjectSpec, RoomObjects
from engine.prop_preview import prop_preview
from engine.scene import Scene
from engine.world2d import Transform2D, Vec2


class PropPreviewTests(TestCase):
    def test_default_preview_style_bounds_and_coverage(self) -> None:
        size = Vec2(300, 240)
        scene = Scene()
        actor = scene.add(Transform2D(position=Vec2(12, 12)))
        collider = scene.add_collider(actor, Box2D(12, 12))
        assert scene.collision2d is not None
        body = TopDownController2D(scene.collision2d, collider)
        row = {"x": 48, "y": 48, "width": 34, "height": 46}
        spec = RoomObjectSpec.read({
            "objects": [{**row, "id": "body", "breakable": True}],
            "sockets": [{**row, "id": "slot"}],
            "surfaces": [{**row, "id": "ice", "kind": "ice"}],
        }, size)
        assert spec is not None
        runtime = RoomObjects(spec, scene, body, size, 2, emit=lambda *args, **kwargs: None)
        for kind, identity in (("break-object", "body"), ("slot-object", "slot"), ("surface-ice", "ice")):
            with self.subTest(kind=kind):
                preview = prop_preview(kind, "graphic", row)
                assert preview is not None
                actual = runtime.sprites[identity]
                assert isinstance(preview.texture, TextureData) and isinstance(actual.texture, TextureData)
                self.assertEqual((preview.texture.width, preview.texture.height, preview.texture.rgba),
                                 (actual.texture.width, actual.texture.height, actual.texture.rgba))
                self.assertEqual((preview.size, preview.tint, preview.opacity, preview.sampling),
                                 (actual.size, actual.tint, actual.opacity, actual.sampling))

        for kind in (
            "push-pull", "carry-object", "throw-object", "stack-object", "physical-object",
            "surface-conveyor", "surface-mud", "surface-water", "surface-buoyancy", "surface-bounce", "surface-gravity",
            "feature-hold", "feature-charge", "feature-timing", "feature-resource", "feature-craft", "feature-build",
            "feature-loot", "feature-race-start", "feature-race-split", "feature-variant",
            "shop", "barter", "storage", "production",
        ):
            self.assertIsNotNone(prop_preview(kind, "graphic", {}), kind)
        rain = prop_preview("weather-cycle", "rain", row)
        assert rain is not None
        self.assertEqual(rain.size, Vec2(1, 9))
        self.assertEqual(rain.transform.rotation_degrees, -14)
        bounded = prop_preview("push-pull", "graphic", {"width": 10 ** 500, "height": float("inf")})
        assert bounded is not None
        self.assertEqual(bounded.size, Vec2(1024, 24))
        self.assertIsNone(prop_preview("feature-spawn", "graphic", {}))
        self.assertIsNone(prop_preview("weather-cycle", "graphic", {}))
        self.assertIsNone(prop_preview("surface-unknown", "graphic", {}))
