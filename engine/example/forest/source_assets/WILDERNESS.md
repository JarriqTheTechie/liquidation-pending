# Alderwatch wilderness art

The 24 models share a consistent metre scale, with Y up and their base at soil level. The trees have different crown shapes, ages and species. The rocks, fallen wood and plants can be placed individually or as small groups around a stream, storm gap or forest bank.

![Twenty-four textured model studies, each framed to show its form](wilderness.jpg)

## Portable models

Open a GLB's default scene to see the collection arranged in rows. Select a named scene to inspect one model at the local origin. Each model has Close, Stand and Far scenes. The comparison image above frames each model separately. In the downloadable collection, a fir seedling stands about one metre high and the mature Douglas-fir is 25.5 metres tall.

| Collection | Included models |
| --- | --- |
| [Canopy GLB](models/wilderness_canopy.glb) | Mature Douglas-fir, storm-broken fir, young fir, mature and young western hemlock, single-stem red alder, coppiced alder and standing snag |
| [Forest-floor GLB](models/wilderness_floor.glb) | Windfall, nurse log, splintered stump, upturned root plate, moss boulder, granite slab, cobble cluster, gravel bar, sword and deer ferns, salal, red huckleberry, fir seedling, sedge, rush and reeds |

## Artwork and distance detail

The opaque atlas combines twelve materials, including furrowed fir and hemlock bark, mottled alder, exposed wood fibers, end grain, lichen granite, moss and wet shoreline sediment. The physically based normal, height and roughness channels are estimates derived from the color artwork. The foliage atlas includes six isolated plant sources and three compound boughs built from these sprigs. [Original generated PNGs and prompts](textures/wilderness/PROMPTS.md)

Close trees carry individually bent branches and two-sided cutouts. Stand trees have a volumetric crown with fewer polygons. Far trees use two different orthographic views baked from each close model, with transparent borders, measured world-space bounds and coverage-preserving mipmaps. Each far tree requires four triangles. The cutouts retain overhead sky shading so the runtime can apply the local sun, fog and weather.

The tall red alder spreads lateral branches into a crown roughly 16 m wide. Its smaller coppiced form grows from three diverging stems. Each form carries drooping inner leaves, overlapping twig fans and occasional openings in the crown.

In the backcountry the mature Douglas-fir has a clear lower bole and lateral pads of drooping sprays, with gaps where neighboring trees shaded the younger branches. Young firs retain lower live branches. The mature and young stand models use the branch positions of their close models. [Fir branch construction](woodland_fir.py)

The supplied Douglas-fir stand and pine studies guided the spacing between the live branches and the amount of trunk visible from the ground. The Swedish forest studies guided how moss reaches onto roots and stones and how small plants emerge from gaps in the duff. The source meshes and generated texture masters for this example are included here. [Douglas-fir stand reference](https://img-new.cgtrader.com/items/4149496/54f16edd26/douglas-fir-forest-trees-3d-model-54f16edd26.webp) · [Jannik Herrling’s pine study](https://cdnb.artstation.com/p/assets/images/images/006/472/567/large/jannik-herrling-pine-test-both-as-00000.jpg?1498844959) · [Jacob Claussen’s forest floor](https://cdna.artstation.com/p/assets/images/images/014/722/822/large/jacob-claussen-jacobclaussen-2018-swedishforest-02.jpg?1545170771)

At walking distance a dedicated transparent atlas textures the curved grass tussocks, bleached seed heads, wood sorrel and bilberry sprigs. The grass fans are supplemented with twisted, individually tapered blades. Sunlit swards, shaded banks and exposed strips have different densities. Rebuild the atlas with `python -m engine.example.forest.source_assets.bake_fine_ground`. [Texture plate](fine_ground.jpg) · [Source and generation prompt](textures/fine_ground/PROMPT.md) · [Near-ground plantings](../fine_ground_plants.py)

The native templates and habitat groupings are in [wilderness_art.py](../wilderness_art.py). The shared submeshes carry materials, normals and texture coordinates. Windfall and nurse-log lengths run along local Z. The Fern Hollow windfall uses these vertices for the visible bark and the wren's two perches.

Along the original trail, a shelf of granite, moss and deer ferns rises beside Split Rock. At High Lookout, a storm-broken fir stands above young seedlings on the inland shoulder. Both groups follow the local slope and each uses two draw calls. [Station plantings](../core_dressing.py)

## Rebuild

From the repository root, use the engine's Python 3.12+ environment. Pillow and NumPy are offline baking dependencies. The crown baker also uses ModernGL and an OpenGL 3.3 context to render the close geometry offscreen. The shipped textures, mipmaps and bounds are ready for use in the custom engine.

```powershell
python -m engine.example.forest.source_assets.bake_wilderness
python -m engine.example.forest.source_assets.bake_crowns
python -m engine.example.forest.source_assets.export_wilderness
```

To export a separate self-contained GLB for one model, use its identifier and a destination folder.

```powershell
python -m engine.example.forest.source_assets.export_wilderness --asset western_hemlock --output build/forest-models
```
