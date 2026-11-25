# Indigo Quay

Play as Ren, a ferry hand working the morning market. Walk from Ferry Landing through Indigo Lane and Canal Crossing to Customs Square, help the stallholders, and return when the market reopens.

## Play

For the Windows x64 portable release, extract the ZIP and double-click **Indigo Quay.exe**.
Use `Launch.cmd` to set a resolution, select a graphics backend, or see startup diagnostics.

From the repository root with Python 3.12 and the engine runtime set up, run:

```powershell
.venv/Scripts/python -m engine.example.indigo_quay
```

The default is a 1920 × 1080 window with Cinematic lighting. Use `--resolution 1440p` or `--resolution 4k` for a larger drawable, `--fullscreen` for fullscreen, or `--quality performance` for a lighter crowd and shadow budget. `V` toggles the finishing wash and paper edge during play. The painted surfaces and lighting are part of the world in either view.

To rebuild the portable release on Windows x64, run `python -m engine.example.indigo_quay.tools.package_windows` with Zig or the project's `ziglang` build dependency installed. The engine exporter verifies and bundles its pinned embeddable Python runtime. Use `--runtime-zip PATH` for an offline build. The finished archive is `dist/Indigo-Quay-Windows-x64.zip`.

| Action | Keyboard and mouse | Controller |
| --- | --- | --- |
| Walk and look | WASD, mouse or arrow keys | Left and right sticks |
| Jog | Hold Ctrl while moving | Push the left stick fully |
| Talk or continue | Enter | D-pad down |
| Light or heavy attack | Left or right mouse | West or north face button |
| Deflect, then hold to guard | E | East face button |
| Dodge | Space | South face button |
| Lock or cycle target | Tab or C | D-pad up or right |
| Track an active errand | I | D-pad left |
| Pause | Esc | Start |

## The painted market

The street has a continuous ochre painting that follows the actual stones. The cast carries garment washes on its UVs, including Ren’s white crane. Leaf cards share crown normals, timber bevels retain the large faces’ shading, and the striped awnings flex between fixed supports. Walk to the west tea stall to see the crane and local fabric color under a moving indigo shadow.

The game includes original paint masters, offline bakers, compiled SDL GPU shader variants and the finished assets. The runtime reads the shipped textures and GLBs. The cast and market bakers use Pillow; the surface and paper bakers also use NumPy. Rebuild from the checkout with `python -m engine.example.indigo_quay.source_assets.market_bake`, `python -m engine.example.indigo_quay.source_assets.cast_export` and `python -m engine.example.indigo_quay.source_assets.bake_interface`. The interface bake also uses Georgia for the title graphic. Shader source compilation uses DXC and SPIRV-Cross through `python -m engine.example.indigo_quay.shaders.build`.

- [Ferry Landing before and after](media/watercolor/landing.jpg)
- [Ren’s hands, cuffs and hair at close range](media/watercolor/character-detail.jpg)
- [Shop joinery, fabric and street-edge detail](media/watercolor/street-detail.jpg)
- [Paired walk through the market](media/watercolor/market-walk.mp4)
- [Verification, timings and additional captures](docs/verification.md)
- [Engine extension notes](docs/ENGINE_EXTENSION_NOTES.md)
- [Original wardrobe, crane and menu paintings and prompts](source_assets/paint/wash_cast_prompts.md)
- [Original market paintings and prompts](source_assets/paint/wash_market_prompts.md)

