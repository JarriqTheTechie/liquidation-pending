"""Compose world and HUD material stages, keeping each camera's sampled image isolated."""

from contextlib import ExitStack
from typing import TYPE_CHECKING

from . import _gpu_types as t, _handles as h, _mesh, sdl
from ._sprite_render import _SpriteRenderer
from .assets import AssetDirectory, TextureData
from .input import Viewport
from .world2d import Camera2D, Sprite, Vec2, _ResolvedSprite

if TYPE_CHECKING:
    from .scene import _GeometryScene


class CameraEffects:
    def __init__(self, renderer: "_GeometryScene", owner: ExitStack) -> None:
        self.api, self.device, self.window = renderer.api, renderer.device, renderer.window
        self.quad = renderer._upload_mesh(renderer.panel, owner)
        self.draws = _SpriteRenderer(self.api, self.device, self.window, owner)
        self.placeholder = TextureData(width=1, height=1, rgba=bytes([255]) * 4)
        self.sprite = Sprite(self.placeholder, pivot=Vec2(0, 0))
        self.camera = Camera2D()
        self.size = None
        self.base = None
        self.scratch = {}
        self.owner = ExitStack()
        owner.callback(self.owner.close)
        self.key = None
        self.seconds = 0.
        self.effects = {}
        self.identity = _ResolvedSprite(self.sprite, self.placeholder)

    def configure(self, assets: AssetDirectory, views, width: int, height: int) -> None:
        self.views = views
        names = frozenset(name for _, _, stages in views for stage in stages for name in stage)
        if self.key != (assets, names):
            self.effects = {name:_ResolvedSprite(self.sprite, self.placeholder, assets.material(name)) for name in names}
            self.draws.retain(tuple(self.effects.values()))
            self.key = assets, names
        widths = frozenset(w for _, w, stages in views if any(stages))
        if self.size == (width, height) and self.scratch.keys() == widths:
            return
        fmt = self.api.SDL_GetGPUSwapchainTextureFormat(self.device,self.window)
        with ExitStack() as pending:
            def texture(w, depth=False):
                info = t.TextureCreateInfo(format=_mesh.D16_UNORM if depth else fmt,usage=4 if depth else 3,
                    width=w,height=height,layer_count_or_depth=1,num_levels=1)
                texture = self.api.SDL_CreateGPUTexture(self.device, info)
                pending.callback(self.api.SDL_ReleaseGPUTexture, self.device, texture)
                return texture
            base = texture(width)
            scratch = {w:(texture(w), texture(w), t.DepthStencilTargetInfo(texture=texture(w,True),clear_depth=1,
                         load_op=1,store_op=1,cycle=True)) for w in widths}
            self.owner.close()
            self.owner.enter_context(pending.pop_all())
            self.base, self.scratch = base,scratch
        self.size = width, height

    def draw(self, command, render_pass, image=None, name=None, width=None):
        w,hgt = self.size
        size = (width or w, hgt)
        self.sprite.size = Vec2(*size)
        self.draws.draw(command,render_pass,self.camera,Viewport(window_size=size),
            [self.effects[name] if name else self.identity],{self.placeholder:image or self.base},
            self.quad.vertices,self.quad.indices,seconds=self.seconds)

    def _copy(self, command, source, sx, dest, dx, width):
        copy = self.api.SDL_BeginGPUCopyPass(command)
        try:
            self.api.SDL_CopyGPUTextureToTexture(copy,t.TextureLocation(texture=source,x=sx),
                t.TextureLocation(texture=dest,x=dx),width,self.size[1],1,False)
        finally:
            self.api.SDL_EndGPUCopyPass(copy)

    def _apply(self, command, stage):
        for x,width,stages in self.views:
            names = stages[stage]
            if not names:
                continue
            src,dst,depth = self.scratch[width]
            self._copy(command,self.base,x,src,0,width)
            for name in names:
                render_pass = self.api.SDL_BeginGPURenderPass(command,
                    sdl.ColorTargetInfo(texture=dst,clear_color=(0,0,0,1),load_op=1,store_op=0,cycle=True),1,depth)
                try:
                    self.draw(command,render_pass,src,name,width)
                finally:
                    self.api.SDL_EndGPURenderPass(render_pass)
                src,dst = dst,src
            self._copy(command,src,0,self.base,x,width)

    def prepare(self, renderer: "_GeometryScene", command: h.CommandBuffer, depth: t.DepthStencilTargetInfo,
                background: tuple[float, float, float, float]) -> None:
        target = sdl.ColorTargetInfo(texture=self.base,clear_color=background,load_op=1,store_op=0,cycle=True)
        render_pass = self.api.SDL_BeginGPURenderPass(command,target,1,depth)
        try:
            renderer._draw_camera_world(command,render_pass,self.size[0]/self.size[1])
        finally:
            self.api.SDL_EndGPURenderPass(render_pass)
        self._apply(command,0)
        target.load_op, target.cycle = 0,False
        render_pass = self.api.SDL_BeginGPURenderPass(command,target,1,depth)
        try:
            renderer._draw_sprites(command,render_pass,screen=True)
            renderer._draw_overlays(command,render_pass)
        finally:
            self.api.SDL_EndGPURenderPass(render_pass)
        self._apply(command,1)
