from contextlib import ExitStack
import ctypes as c
from unittest import TestCase
from unittest.mock import Mock, patch

from engine import _gpu_types, _handles, _mesh
from engine.assets import TextureData
from engine.example.geometry_demo import triangle
from engine.geometry import MeshData, Position, Transform
from engine.scene import Camera, SceneObject, _GeometryScene, _object_uniform
from engine.sdl import SDL


class SceneTests(TestCase):
    def test_camera_turns_toward_object_to_its_right(self) -> None:
        obj = SceneObject(mesh=triangle(), position=Position(x=6, y=2, z=3))
        camera = Camera(position=Position(x=1, y=2, z=3), rotation_y_degrees=90)
        uniform = _object_uniform(1.0, obj, camera)
        # The object origin projects to the center, five meters ahead of the camera.
        self.assertAlmostEqual(uniform[12], 0)
        self.assertAlmostEqual(uniform[13], 0)
        self.assertAlmostEqual(uniform[15], 5)

    def test_distinct_meshes_upload_once_and_draw_in_submission_order(self) -> None:
        cube = MeshData.cube()
        pose = Transform()
        texture = TextureData(width=1, height=1, rgba=bytes([255, 128, 0, 255]))
        objects = [
            SceneObject(mesh=cube, position=Position(z=4)),
            SceneObject(mesh=triangle(), position=Position(z=3), texture=texture),
            SceneObject(mesh=cube, position=Position(z=2), texture=texture, transform=pose),
            SceneObject(mesh=cube, position=Position(z=1)),
        ]
        api = Mock(spec_set=list(SDL.__annotations__))
        api.SDL_CreateGPUSampler.return_value = _handles.Sampler(1)
        with ExitStack() as resources:
            images = resources.enter_context(patch("engine.scene.mesh.upload_texture",
                                                    side_effect=[_handles.Texture(1), _handles.Texture(2)]))
            resources.enter_context(patch("engine.scene.mesh.create_pipeline", return_value=_handles.Pipeline()))
            upload = resources.enter_context(patch("engine.scene.mesh.upload_buffer",
                                                   side_effect=lambda *args: _gpu_types.BufferBinding()))
            scene = _GeometryScene(api, _handles.Device(), _handles.Window(), resources,
                                   objects=objects, camera=Camera())
            self.assertEqual(upload.call_count, 4)  # One vertex and one index buffer per distinct mesh.
            scene.draw(_handles.CommandBuffer(), _handles.RenderPass(), 1.0)
            counts = [call.args[1] for call in api.SDL_DrawGPUIndexedPrimitives.call_args_list]
            self.assertEqual(counts, [36, 3, 36, 36])
            self.assertEqual(images.call_count, 2)
            self.assertIs(images.call_args_list[1].args[2], texture)
            self.assertEqual([call.args[2].texture.value for call in api.SDL_BindGPUFragmentSamplers.call_args_list],
                             [1, 2, 1])
            pose.visible = False
            api.SDL_DrawGPUIndexedPrimitives.reset_mock()
            scene.draw(_handles.CommandBuffer(), _handles.RenderPass(), 1.0)
            self.assertEqual(api.SDL_DrawGPUIndexedPrimitives.call_count, 3)
        api.SDL_ReleaseGPUSampler.assert_called_once()

    def test_failed_texture_transfer_releases_gpu_resources(self) -> None:
        api = Mock(spec_set=list(SDL.__annotations__))
        device = _handles.Device(1)
        target = _handles.Texture(2)
        staging = _handles.TransferBuffer(3)
        memory = c.create_string_buffer(4)
        api.SDL_CreateGPUTexture.return_value = target
        api.SDL_CreateGPUTransferBuffer.return_value = staging
        api.SDL_MapGPUTransferBuffer.return_value = c.addressof(memory)
        api.SDL_UploadToGPUTexture.side_effect = RuntimeError("texture upload failed")
        pixels = TextureData(width=1, height=1, rgba=b"abcd")
        with self.assertRaisesRegex(RuntimeError, "texture upload failed"), ExitStack() as resources:
            _mesh.upload_texture(api, device, pixels, resources)
        self.assertEqual(memory.raw, pixels.rgba)
        api.SDL_EndGPUCopyPass.assert_called_once()
        api.SDL_CancelGPUCommandBuffer.assert_called_once()
        api.SDL_ReleaseGPUTransferBuffer.assert_called_once_with(device, staging)
        api.SDL_ReleaseGPUTexture.assert_called_once_with(device, target)
