# Alderwatch

Alderwatch is a first-person birdsong survey in an endless mountain forest. Follow the amber flags to record at Fern Hollow, Split Rock and High Lookout, or leave the trail at any time. To find the first lake, head east from the trailhead. Walk along its shore to find a shallow ford. Your field journal keeps a relief map of the ground you cover and a bearing back to the trailhead.

## Play

Run this from the engine repository root with its Python 3.12+ environment. The window opens at 1920 × 1080.

```powershell
.\.venv\Scripts\python -m engine.example.forest
```

For a reproducible rainy walk, open seed 27 with the fixed rain preset.

```powershell
.\.venv\Scripts\python -m engine.example.forest --seed 27 --weather rain
```

| Option | Effect |
| --- | --- |
| `--seed <integer>` | Open a particular signed 64-bit seed. Its landscape, vegetation and discoveries regenerate at the same coordinates. |
| `--weather dynamic\|clear\|mist\|rain` | Dynamic is the default. The other values hold a weather condition for this session. |
| `--save-dir <directory>` | Store the world index and per-seed journals in that directory. An empty directory starts a fresh expedition. |
| `--fullscreen`, `--mute` | Start in fullscreen or disable audio. The recorder meter and on-screen prompts work when muted. |

### Controls

| Action | Keyboard and mouse | Gamepad |
| --- | --- | --- |
| Walk / run | W A S D / hold Space while moving | Left stick / hold west face button |
| Look around | Click to capture the mouse, then move it. Arrow keys also look around. | Right stick |
| Record at the current station | Stand by the recorder and hold E until the call is archived | Hold south face button |
| Open or close the field journal | Tab. Esc also closes an open journal. | North face button |
| Select a destination in the journal | Left / Right | West / east face button |
| Zoom the map in / out | Up / Down | |
| Switch map center between yourself and the selected destination | C | |
| Set a bearing and return to the walk | E | South face button |
| Start another survey after the third recording | R | East face button |
| Pause / resume | Esc / click or E | South face button to resume |
| Quit | Esc again while paused, or close the window | |

### Journal and saves

The first launch chooses a seed. Later launches resume the last world you opened in that save directory. Selecting another seed switches to its journal. Pass the previous seed to return to it. The launcher prints the active seed.

Each `world-<seed>.sqlite3` stores your position and view, survey progress, distance walked, explored map cells, discovered places, selected bearing, weather clock and surface wetness. `index.sqlite3` remembers the selected seed. Checkpoints are written during play, on discoveries, after recordings, on pause and on a normal exit. Restarting a completed survey takes you back to the trailhead in the same world with your discoveries and explored map.

| Platform | Default save directory |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Alderwatch` |
| macOS | `~/Library/Application Support/Alderwatch` |
| Linux | `$XDG_DATA_HOME/Alderwatch` or `~/.local/share/Alderwatch` |

## Exploring the reserve

[1080p forest and lake gallery](wilderness-walk.jpg) · [Forest floor at walking height](wilderness-floor.jpg) · [Douglas-fir stand in-game](wilderness-firs.jpg) · [Blue Badger Lake in-game](wilderness-lake.jpg)

The 144 m square around the trail retains the hand-placed stations. Fern Hollow has a 25.5 m Douglas-fir, sword fern beds and a fallen trunk where a wren perches. Deer ferns grow beside a granite shelf at Split Rock. A storm-broken fir stands on the inland side of High Lookout. The trail and recorders occupy the same locations in every seed. [Trailhead](preview.jpg) · [Fern Hollow approach](fern-hollow-approach.jpg) · [Fir roots](fern-hollow-roots.jpg) · [Lookout approach](lookout.jpg)

Beyond the trail, each 384 m region has a seeded basin. An irregular shore and a winding channel share a water surface that slopes along the stream. Pebbles and reeds mark the shallows. Water slows walking as it deepens, and the controller lets you wade to 0.72 m. Follow the bank to a gravel ford when the lake becomes too deep. Named lakes, fords, groves, clearings and crags enter the journal when you reach them.

| Habitat | What to look for |
| --- | --- |
| Old growth | Douglas-fir and western hemlock shade nurse logs, sword ferns, deer ferns and salal. |
| Upland | Fir, exposed granite, huckleberry and seedlings occupy the drier ground. |
| Shore | Red alders and coppiced stems grow along damp banks with sedges, rushes, reeds and gravel. |
| Storm gap | Openings contain snags, broken crowns, upturned roots, windfall and regenerating fir. |

Weather fronts move across the landscape as time advances. Fog thickens near water and hangs lower in the valley. Rain produces visible streaks and rings on water, changes the ambience and wets bark, rocks and soil. Surfaces dry gradually after a shower. The lake reflects the sky and nearby banks.

To see the landscapes in the gallery, launch seed 73 with clear weather. Follow the first amber flags into Fern Hollow to see exposed roots and lichen-covered granite at arm's length. From the trailhead, head east to Blue Badger Lake. Follow the southern shoreline for a view north over the water to the granite peaks. Continue around the eastern bank to find the grass and seedheads growing on a bench above the water.

## Assets and generation

The ground uses five original 1.45 m surface studies. Needle litter collects under conifers and curled alder leaves accumulate in sheltered pockets. Worn tread exposes root-scored mineral soil, moss covers damp benches, and silt follows the banks. Each material has a 1024 × 1024 color image and packed normal, roughness and estimated height. The renderer rotates and overlaps patches in world space, blends their boundaries by height, and offsets close detail with the viewing angle. A sixth 0.8 m bark study brings moss partway up the lower trunk and exposed roots. [Source images and ImageGen prompts](source_assets/textures/groundcover/PROMPTS.md) · [Material studies](source_assets/groundcover.jpg)

Forking roots emerge and sink back into the soil. Granite shoulders, moss, curled bark and mushroom colonies have their own silhouettes. Grass seedheads rise in sunny openings, while shorter blades, wood sorrel and bilberry grow on shaded verges. The rocks and vegetation use the walking terrain to seat each cluster. Gaps in the canopy admit afternoon sun onto the path. Across the first watershed, a distant granite divide with snow gullies silhouettes the headwaters in clear weather. [Roots](root_beds.py) · [Ground debris](ground_debris.py) · [Fieldstones](fieldstones.py) · [Ground plants and original art](source_assets/textures/fine_ground/PROMPT.md) · [Vegetation study](source_assets/fine_ground.jpg)

Rebuild these game textures from the masters with `python -m engine.example.forest.source_assets.bake_groundcover` in an environment with NumPy and Pillow.

The 24-model collection has close, stand and distant versions. Eight tall forms cover the canopy and snags. Sixteen more models cover fallen wood, stones, ferns, shrubs and wetland plants. The runtime builds native meshes from the same sources as the self-contained GLBs. The atlases, mipmaps, shaders and audio ship with the example, so you can play immediately. [Model gallery](source_assets/wilderness.jpg) · [GLBs, rebuild commands and single-model export](source_assets/WILDERNESS.md)

The original ImageGen sheets supply bark, split wood, leaf sprays and shore materials. The bakers turn them into cutouts, tiling surfaces and packed normal, height and roughness maps. The distant crowns use two orthographic views of each detailed tree, giving them a recognizable silhouette at four triangles per tree. [Source sheets and prompts](source_assets/textures/wilderness/PROMPTS.md) · [Original Douglas-fir source pack and asset inspector](source_assets/README.md)

The original survey materials also include Dimitrios Savva's *Pine Bark* scan. Its color and displacement appear on the older conifers. [Poly Haven asset](https://polyhaven.com/a/pine_bark) · [CC0 license](https://polyhaven.com/license)

### Implementation guide

Terrain Mixer’s approach to blending heightfields and materials inspired the original terrain. The example builds and streams its world in Python and renders through the custom engine. Blender is optional for inspecting exported art. [Terrain Mixer](https://extensions.blender.org/add-ons/terrainmixer/)

| System | Where to change it |
| --- | --- |
| Terrain and water | The world generator chooses basin sites, carves the shore and channel, and answers height, water depth, flow and habitat queries in absolute coordinates. The walking surface uses the same local triangles as the terrain mesh. [World generator](wilderness.py) · [Authored trail terrain](terrain.py) |
| Streaming and placement | The streamer keeps up to 7 × 7 terrain chunks of 48 m around the player, with a lighter horizon beyond them. It prepares replacement meshes on a worker as you walk and shifts the render origin periodically. Habitat, slope, shoreline distance and clearings control placement. [Chunk streamer](wilderness_stream.py) · [Mesh preparation](stream_mesh.py) · [Species and material catalogue](wilderness_art.py) |
| Route and wildlife | The route and recorder positions come from the layout. Four birds, including a pair of chickadees, use the physical landmarks as perches. [Layout](layout.py) · [Landmarks](landmarks.py) · [Station plantings](core_dressing.py) · [Birds](wildlife.py) |
| Field journal and movement | The walking controller handles slope limits, obstacles, wading and recorder range. The journal records explored cells and destinations in SQLite. The map draws contours, water and habitat from the same queries used in the world. [Controller](survey.py) · [Save format](expedition.py) · [Map](field_map.py) |
| Weather and rendering | The game samples moving fronts in world coordinates. Its renderer combines height fog, wet materials, rain, animated water normals and a low-resolution planar reflection with a sky fallback. A local sun shadow map follows the player and refreshes as nearby casters or the light projection change. [Weather](weather.py) · [Renderer](renderer.py) · [Shader sources](shaders/) |
| Engine integration | The game uses shared mesh bounds and frustum tests, the shadow pass, two-axis mouse input, audio channels and screen-space map images. It selects the woodland materials, weather, reflection and shadow refresh times. The forest HLSL is shipped as Direct3D 12 and Vulkan binaries and as Metal source. [Game](game.py) · [Shader build script](shaders/build.py) |

To rebuild additional terrain, water and sound resources, run the relevant module from the repository root. The shoreline bake uses the shore source sheet. The older vegetation atlas and mountain land-cover map also have standalone generators. [Shore gravel](source_assets/bake_shore.py) · [Water normals](bake_water_normals.py) · [Forest audio](forest_audio.py) · [Trail foliage mips](bake_trail_foliage.py) · [Vegetation atlas](foliage_texture.py) · [Mountain cover](ridge_art.py)

## Features that could move into the engine

| Candidate | Why it would help another game |
| --- | --- |
| Streamed terrain chunks and a floating render origin | A driving or exploration game could keep a bounded working set and accurate local render coordinates over long journeys while maintaining stable world coordinates for saves and gameplay. |
| Shared terrain and water queries | Characters, vehicles, map tools and placement tools could agree on the ground height, water depth and current at a point. The same water information can drive wading, buoys and ford markers. |
| Seeded placement with exclusion zones | Level designers could scatter props by slope, surface or neighbor density and still keep roads, doors and objectives accessible after changing the seed. |
| Distance models and foliage mipmaps | A reusable baker could make distant views from a detailed mesh and preserve coverage in smaller cutout textures. Forests, grass, hedges and perforated fences would retain recognizable silhouettes while reducing geometry and shimmer. |
| Weather sampling and material wetness | One world-space weather sample could coordinate rain particles, sound, fog, and the wetness of terrain or vehicles. A shared drying curve keeps those effects in step after rain ends. |
| Terrain-layer sampling and surface debris | Sand, scree, mud and leaf litter could share the same rotated texture sampling, height-based transitions and near-camera debris placement. An artist could change the materials or placement rules while keeping them fixed to the world as the camera moves. |
| Planar water reflections with a refresh budget | Lakes, pools and other nearly flat surfaces could reflect nearby geometry and sky while sharing a predictable rendering cost. |
| Exploration map and per-world checkpoints | An adventure game could reuse visited cells, discovered destinations, bearings and versioned per-seed saves, then draw its own map and decide which discoveries matter. |

## Open-world performance at 1080p

On an Intel Iris Xe with Direct3D 12, a seed 73 walk covered 2,000.2 m in 4,063 measured frames with dynamic weather. The controller advances 0.12 simulated seconds per presented frame in this benchmark, moving through streaming boundaries faster than ordinary play. The route crossed 47 chunk boundaries, peaked at 49 resident terrain tiles and reached a Windows peak working set of 1,027.8 MiB. A second benchmark covers the first 28.8 m of the denser authored trail through recording at Fern Hollow.

| Walk | Median frame | 95th percentile | Slowest frame |
| --- | ---: | ---: | ---: |
| 2 km across the wilderness | 7.52 ms | 25.34 ms | 378.27 ms |
| Trailhead to Fern Hollow (seed 0) | 29.15 ms | 52.53 ms | 314.92 ms |

The cross-country walk showed visible hitches. Its slowest boundary crossing took 349.83 ms. Both runs included presentation, used the normal player controller and excluded startup and warm-up. To repeat them from the repository root, run these commands.

```powershell
.\.venv\Scripts\python -m profiling.wilderness_walk --seed 73
.\.venv\Scripts\python -m profiling.fern_hollow_walk
```

## Historical 1080p measurements

These measurements cover two earlier builds of the authored survey route. The open-world, weather and water systems were added later.

### Fern Hollow art pass

One detailed fir stands 3.6 m from the recorder. Its seven buttress roots follow the terrain triangles, and two lighter firs frame the approach. The renderer skips upper branches outside the camera view as the player walks under them. The 48 sword ferns are gathered into four draws. The ground uses the same triangles for walking and rendering. It blends the needle and moss materials into the surrounding mineral soil. [Matched Fern Hollow views from the art pass](fern-hollow-comparison.jpg)

The table gives the range of two runs per build at 1920 × 1080 on an Intel Iris Xe with Direct3D 12. The four runs used before/after/after/before order. Each measured 339 presented frame intervals after 60 warm-up frames, with the HUD visible and audio muted. The same inputs advanced the simulation by 1/30 second per frame, including the camera turn and recording at Fern Hollow.

| Elapsed frame time | Previous playable stretch | Fern Hollow art pass |
| --- | ---: | ---: |
| Median | 15.63–16.90 ms | 11.59–11.95 ms |
| 95th percentile | 21.25–22.87 ms | 15.78–20.19 ms |
| 99th percentile | 23.51–24.78 ms | 23.21–40.72 ms |
| Slowest frame | 26.62–27.35 ms | 32.70–107.23 ms |

Both revised runs typically rendered inside the 16.7 ms budget for 60 fps. One run had a 107 ms hitch. The measurement includes presentation, and the cause of that outlier is unconfirmed.

To replay the 28.8 m walk, turn toward the recorder and measure frame times, run the benchmark from the repository root.

```powershell
.\.venv\Scripts\python -m profiling.fern_hollow_walk
```

### Earlier full-route lighting pass

The earlier forest-wide lighting pass was measured over the same 125 m survey route through all three recordings in a 1920 × 1080 window on an Intel Iris Xe using Direct3D 12. The four runs used before/after/after/before order. Each run excluded loading and 40 warm-up frames, then measured 394 frame intervals with the HUD visible and audio muted. The controller advanced by the same simulated time on every frame so the camera followed the same path. The figures are elapsed frame times on this machine, including presentation. [Earlier lighting comparison](comparison.jpg)

| Frame time across the two runs | Original forest | Updated forest |
| --- | ---: | ---: |
| Median | 18.6–20.4 ms | 14.2–14.3 ms |
| 95th percentile | 28.3–29.8 ms | 21.7–23.1 ms |
