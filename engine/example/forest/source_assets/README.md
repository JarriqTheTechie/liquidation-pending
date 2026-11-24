# Douglas-fir and forest floor

The [wilderness collection](WILDERNESS.md) extends this original study with trees, shrubs, wetland plants, deadwood and stone for the open world.

A source-art pack for Alderwatch's next forest iteration. The fir is built for two viewing distances. From the trail you see a broken, uneven crown. At its base you can see the bark plates follow the trunk into the root flare, with fractured wood at the ends of broken limbs.

![The Douglas-fir, root flare, bark, and forest floor rendered in the custom engine, alongside five original texture sources](preview.jpg)

## Placeable models

All three are self-contained glTF 2.0 binaries. Dimensions are in metres, with Y up.

| Model | Size and geometry | Placement |
| --- | --- | --- |
| [Douglas-fir](models/douglas_fir.glb) | 25.5 m tall. Hero has 103,479 triangles and Grove has 24,144. | Place the origin at soil level so the buttress roots enter the ground. Select the default Hero scene for a trail-side tree or the Grove scene for a stand seen at a distance. The two scenes are alternate versions of the same tree. |
| [Sword fern](models/sword_fern.glb) | About 1.4 m across and 0.34 m high. Eight arching fronds, 224 triangles. | Place the crown at soil level. Each frond curves in 3D and uses a two-sided leaf mask to retain its individual leaflets. |
| [Forest floor](models/forest_floor.glb) | 5.4 × 5.4 m, with 16.2 cm of modeled relief. The tile has 32,768 triangles, 4096 × 4096 color and normal maps, and a 2048 × 2048 roughness map. | Place adjacent tile centers 5.4 m apart along X or Z, at the same elevation and orientation. Heights and normals meet along opposite edges. |

## Original texture artwork

The five lossless PNGs are the original ImageGen outputs. The foliage masters include transparency around the needles and leaflets. Both face upward in the image, with the cut stem near the lower center. [Generation prompts](PROMPTS.md)

| Master | Pixels | Use |
| --- | --- | --- |
| [Fir bark](textures/fir_bark.png) | 1254 × 1254 | Cork plates and fissures for trunks, branches, and roots |
| [Needle duff](textures/needle_duff.png) | 1254 × 1254 | Dry needles, twig fragments, and exposed forest soil |
| [Moss bank](textures/moss_bank.png) | 1254 × 1254 | Moss cushions with litter visible between patches |
| [Fir spray](textures/fir_spray.png) | 1254 × 1254 | A complete needle spray for overlapping branch cards |
| [Sword fern frond](textures/sword_fern.png) | 1024 × 1536 | A single frond that can be bent, scaled, or arranged around a crown |

## Tileable material maps

Each material has four 1254 × 1254 PNGs. Read `basecolor.png` as sRGB. Read `roughness.png`, `normal_gl.png`, and `height.png` as linear data. The normal map uses tangent-space +Y. Height is 16-bit grayscale with white high. Height, normals, and roughness are art-directed estimates derived from the generated color artwork. The table gives the intended repeat scale and the full black-to-white height span used during derivation.

| Material | One UV repeat | Height span |
| --- | --- | --- |
| [Fir bark](materials/fir_bark/) | 0.80 × 0.80 m | 28 mm |
| [Needle duff](materials/needle_duff/) | 1.20 × 1.20 m | 26 mm |
| [Moss bank](materials/moss_bank/) | 0.90 × 0.90 m | 47 mm |

## Inspect in the engine

From the repository root, use the engine's Python environment to open the 1920 × 1080 asset inspector.

```sh
python -m engine.example.forest.source_assets.inspect_assets
```

Tab cycles the root flare, bark, forest floor, living bough, and whole-tree cameras. Arrow keys orbit, W/S zooms, Space toggles the turntable, C hides the labels, and Escape closes the window. To open directly on a camera, use `--view roots|bark|floor|bough|tree`. Add `--clean` for a capture.

The inspector renders the fir and fern from their mesh sources over a cutaway blended from the moss and duff materials. The square floor GLB is a separate, repeatable tile for level placement. In the playable forest, the same mesh sources and textures dress the first recorder at Fern Hollow. The trail blends the materials directly onto its walking terrain. Launch it with `python -m engine.example.forest`. [Fern Hollow in the game](../README.md)

## Edit and rebuild

Edit [hero_tree.py](hero_tree.py) for the trunk, branch architecture, roots, needle placement, and detail levels. Edit [fern.py](fern.py) for frond shape and arrangement. The original PNGs are inputs to the following commands. The material and ground bakers use NumPy and Pillow in the offline build environment. The exported models and the inspector are ready to use.

```sh
python -m engine.example.forest.source_assets.build_materials
python -m engine.example.forest.source_assets.export_models
python -m engine.example.forest.source_assets.build_floor_tile
```

The material shader source and its compiled versions for the native inspector are in [shaders/](shaders/).
