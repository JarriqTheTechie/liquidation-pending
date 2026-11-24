from contextlib import ExitStack
from dataclasses import replace
from itertools import product
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _gpu_types as t, _handles as h, _mesh, sdl
from engine._visibility import world_bounds
from engine.assets import AssetDirectory, TextureData, _Sampling
from engine.geometry import MeshData, Position, Scale, Shear, Transform
from engine.scene import Camera, DirectionalLight, Material, Orthographic, Perspective, Scene, SceneManager, SceneObject, _GeometryScene
from engine.shadows import ShadowMap, ShadowSettings
from engine.ui import FilledRect


class VisibilityTests(TestCase):
    def test_world_bounds_enclose_mirrored_and_sheared_corners(self) -> None:
        parent = Transform(position=Position(z=5), pitch_degrees=35, rotation_y_degrees=20,
                           scale=Scale(x=-2, y=3), shear=Shear(xy=.5))
        corners = [parent.to_world(Position(x=x, y=y, z=z)) for x, y, z in product((-3,4), (0,2), (-2,1))]
        box = world_bounds(parent.matrix(), (-3,0,-2,4,2,1))
        for i, axis in enumerate(("x", "y", "z")):
            self.assertAlmostEqual(box[i], min(getattr(p, axis) for p in corners))
            self.assertAlmostEqual(box[i+3], max(getattr(p, axis) for p in corners))

    def renderer(self, scene: Scene, light: DirectionalLight = DirectionalLight()) -> tuple[Mock, _GeometryScene]:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = h.Sampler(1)
        api.SDL_CreateGPUTexture.return_value = h.Texture(2)
        api.SDL_AcquireGPUCommandBuffer.return_value = h.CommandBuffer(3)
        api.SDL_BeginGPURenderPass.return_value = h.RenderPass(4)
        resources = self.enterContext(ExitStack())
        resources.enter_context(patch.object(_mesh, "create_pipeline", return_value=h.Pipeline(5)))
        resources.enter_context(patch.object(_mesh, "upload_texture", return_value=h.Texture(6)))
        resources.enter_context(patch.object(_mesh, "upload_buffer", return_value=t.BufferBinding(buffer=h.Buffer(7))))
        renderer = _GeometryScene(api, h.Device(1), h.Window(2), resources, objects=(),
                                  manager=SceneManager(scene), assets=AssetDirectory("."), camera=Camera(), light=light)
        return api, renderer

    def test_camera_culling_tracks_frustum_and_parent_motion(self) -> None:
        parent = Transform()
        pose = Transform(position=Position(z=4))
        pose.reparent(parent)
        cube = SceneObject(position=Position(), transform=pose, mesh=MeshData.cube())
        api, renderer = self.renderer(Scene([cube]))
        for lens in (Perspective(near=1, far=8), Orthographic(view_height=4, near=1, far=8)):
            renderer.camera.projection = lens
            for offset, expected in ((Position(x=64), 0), (Position(z=-6), 0), (Position(z=6), 0), (Position(), 1)):
                with self.subTest(lens=lens, offset=offset):
                    parent.position = offset
                    renderer.depth_target(100, 100)
                    api.SDL_DrawGPUIndexedPrimitives.reset_mock()
                    renderer.draw(h.CommandBuffer(), h.RenderPass(), 1)
                    self.assertEqual(api.SDL_DrawGPUIndexedPrimitives.call_count, expected)

    def test_light_casters_independent_of_camera_and_refreshed_on_removal(self) -> None:
        obj = SceneObject(mesh=MeshData.cube(), position=Position(x=8))
        far = SceneObject(mesh=obj.mesh, position=Position(x=800))
        idle = SceneObject(mesh=obj.mesh, position=Position(), material=Material(casts_shadow=False))
        scene = Scene([obj, far, idle])
        api, renderer = self.renderer(scene, DirectionalLight(shadows=ShadowSettings(resolution=32)))
        renderer.depth_target(100, 100)
        self.assertEqual(api.SDL_DrawGPUIndexedPrimitives.call_count, 1)
        renderer.camera.rotation_y_degrees = 90
        renderer.depth_target(200, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)
        scene.remove(obj)
        renderer.depth_target(200, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)
        self.assertEqual(api.SDL_DrawGPUIndexedPrimitives.call_count, 1)

    def test_shadow_allocation_cleans_up_after_partial_failure(self) -> None:
        api = Mock(spec_set=list(sdl.SDL.__annotations__))
        dev, pipeline, color = h.Device(1), h.Pipeline(2), h.Texture(3)
        api.SDL_CreateGPUTexture.side_effect = (color, RuntimeError("depth failed"))
        with ExitStack() as resources, patch.object(_mesh, "create_pipeline", return_value=pipeline):
            with self.assertRaisesRegex(RuntimeError, "depth failed"):
                ShadowMap(api, dev, h.Window(4), resources, 1024)
            api.SDL_ReleaseGPUTexture.assert_called_once_with(dev, color)
            api.SDL_ReleaseGPUGraphicsPipeline.assert_called_once_with(dev, pipeline)
        api.SDL_ReleaseGPUTexture.assert_called_once()

    def test_hud_edits_reuse_placements_and_shadow_until_a_caster_changes(self) -> None:
        caster = SceneObject(position=Position(), mesh=MeshData.cube(), transform=Transform(),
                             _sampling=_Sampling(1, 1, 2, 2))
        scene = Scene([caster])
        api, renderer = self.renderer(scene, DirectionalLight(shadows=ShadowSettings(resolution=32)))
        renderer.depth_target(100, 100)
        placements = renderer._world_placements()
        hud = scene.add(FilledRect())
        renderer.depth_target(100, 100)
        scene.remove(hud)
        # Model resolution also creates fresh, equivalent SceneObjects around live transforms.
        scene.replace([replace(caster)])
        renderer.depth_target(100, 100)
        self.assertIs(renderer._world_placements(), placements)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)

        replacement = Transform()
        scene.replace([replace(caster, transform=replacement)])
        renderer.depth_target(100, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 1)
        replacement.position = Position(x=1)
        renderer.depth_target(100, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 2)
        cutout = TextureData(width=1, height=1, rgba=bytes(4))
        scene.replace([replace(caster, transform=replacement, texture=cutout)])
        renderer.depth_target(100, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 3)
        scene.replace([replace(caster, transform=replacement, texture=cutout, mesh=MeshData.panel(width=2, height=2))])
        renderer.depth_target(100, 100)
        self.assertEqual(api.SDL_SubmitGPUCommandBuffer.call_count, 4)
