"""Bake two orthographic whole-tree views per species. Offline OpenGL 3.3, Pillow and NumPy."""
# mypy: disable-error-code="import-not-found"

import json
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

from .bake_wilderness import cutout_mips
from .wilderness_species import TALL, canopy

_OUT = Path(__file__).resolve().parent.parent / "assets"
_WIDTH, _HEIGHT = 256, 512
_VERTEX = """#version 330
in vec3 p; in vec3 normal; in vec2 uv; in vec3 tint;
uniform mat4 projection; out vec3 N; out vec2 UV; out vec3 color;
void main() { gl_Position=projection*vec4(p,1); UV=uv; N=normal; color=tint; }
"""
_FRAGMENT = """#version 330
uniform sampler2D pigment; uniform bool cutout;
in vec3 N; in vec2 UV; in vec3 color; out vec4 result;
void main() {
  vec4 c=texture(pigment,UV);
  if(cutout && c.a<0.42) discard;
  // Soft sky occlusion gives inner sprays volume without baking a sun direction.
  float light=0.80+0.20*clamp(0.5+0.5*normalize(N).y,0.,1.);
  result=vec4(c.rgb*color*light,1);
}
"""


def main() -> None:
    ctx = moderngl.create_standalone_context(require=330)
    framebuffer = ctx.simple_framebuffer((_WIDTH * 2, _HEIGHT * 2), components=4)
    framebuffer.use()
    ctx.enable(moderngl.DEPTH_TEST)
    program = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
    textures = []
    for name in ("wilderness_surfaces.png", "wilderness_leaves.png"):
        with Image.open(_OUT / name) as source:
            image = source.convert("RGBA")
        tex = ctx.texture(image.size, 4, image.tobytes())
        tex.build_mipmaps()
        textures.append(tex)
    gallery = Image.new("RGBA", (_WIDTH * len(TALL), 2 * _HEIGHT))
    bounds = {}
    tiles = []
    for view in range(2):
        for index, name in enumerate(TALL):
            buffers = []
            points = []
            for k, mesh in enumerate(canopy(name, 0)):
                if not mesh.indices:
                    continue
                values = np.array(
                    [
                        (
                            v.x,
                            v.y,
                            v.z,
                            v.normal.x,
                            v.normal.y,
                            v.normal.z,
                            v.u,
                            v.v,
                            *v.color,
                        )
                        for v in mesh.vertices
                        if v.normal is not None
                    ],
                    dtype="f4",
                )
                points.append(values[:, :3])
                vb = ctx.buffer(values.tobytes())
                ib = ctx.buffer(np.asarray(mesh.indices, dtype="u2").tobytes())
                vao = ctx.vertex_array(
                    program,
                    [(vb, "3f 3f 2f 3f", "p", "normal", "uv", "tint")],
                    ib,
                    index_element_size=2,
                )
                buffers.append((k, vao, vb, ib))
            xyz = np.concatenate(points)
            lo, hi = xyz.min(axis=0).astype(float), xyz.max(axis=0).astype(float)
            # Guard texels ensure adjacent species never bleed through the cutout.
            margin = (hi - lo) * 0.027
            lo -= margin
            hi += margin
            bounds[name] = [float(n) for n in (*lo, *hi)]
            axes = np.array(
                ((1, 0, 0), (0, 1, 0), (0, 0, -1))
                if view == 0
                else ((0, 0, -1), (0, 1, 0), (-1, 0, 0))
            )
            corners = np.array([lo, hi]) @ axes.T
            mn, mx = corners.min(axis=0), corners.max(axis=0)
            proj = np.eye(4)
            proj[:3, :3] = axes / (0.5 * (mx - mn))[:, None]
            proj[:3, 3] = -(mx + mn) / (mx - mn)
            program["projection"].write(proj.T.astype("f4").tobytes())
            framebuffer.clear(0, 0, 0, 0, depth=1)
            for k, vao, vb, ib in buffers:
                program["cutout"].value = bool(k)
                textures[k].use(0)
                vao.render()
                vao.release()
                vb.release()
                ib.release()
            tile = Image.frombytes(
                "RGBA", framebuffer.size, framebuffer.read(components=4, alignment=1)
            )
            tile = tile.transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize(
                (_WIDTH, _HEIGHT), Image.Resampling.BOX
            )
            tiles.append(tile)
            gallery.paste(tile, (index * _WIDTH, view * _HEIGHT))
    gallery.save(_OUT / "wilderness_crowns.png", compress_level=8)
    cutout_mips(tiles, len(TALL), _OUT / "wilderness_crowns_mips.png")
    (_OUT / "wilderness_crowns.json").write_text(
        json.dumps(bounds, indent=2) + "\n", encoding="utf8"
    )
    ctx.release()


if __name__ == "__main__":
    main()
