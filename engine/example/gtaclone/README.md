# Port Calder · South Quay

A third-person driving and street sandbox built with the repository's Python engine. Sixteen city blocks link corner bakeries, apartment buildings, planted courtyards and a working container quay. A parked coupe is waiting beside the starting sidewalk. Take it to the amber marker for a $250 courier payment, explore the waterfront on foot, or take an occupied vehicle and draw a police response.

![Port Calder running in the custom engine](preview.png)

[Driving through South Quay at 1080p](driving-preview.png)

## Run

From the repository root, after the [SDL setup](../../../README.md#run-the-window-demo) and [native collision build](../../../README.md#build-the-c-library-and-walk-through-the-room), launch the game with the engine's Python 3.12 interpreter.

```powershell
py -3.12 -m engine.example.gtaclone
```

The example opens at 1920 × 1080. Use `--fullscreen` to fill the desktop or `--mute` to disable audio. The complete asset kit ships with the example and runs offline.

| Action | Controls |
| --- | --- |
| Walk / sprint / jump | WASD / hold left Shift / Space |
| Orbit the camera | Click to capture the mouse, then move it. Arrow keys also orbit. |
| Enter or exit a vehicle | E near a slow or parked vehicle. Slow down before exiting. |
| Drive | W accelerates. S brakes, then reverses. A and D steer. Space applies the handbrake. |
| Aim / attack | Hold right mouse for the reticle. Left mouse or F uses the active weapon. Q punches. |
| Choose a weapon / reload | 1 for fists, 2 for pistol, Tab to switch. R reloads. An empty magazine reloads automatically. |
| Pause / resume / restart | Esc pauses and releases the mouse. Enter or click resumes. R restarts while paused or after defeat. |

The radar is north-up. The arrow shows your heading, the amber diamond marks the delivery, and pink blips show police. Distant deliveries stay on the rim. Taking the parked coupe is free. Carjacking and attacks increase heat through three wanted levels. Police use the road network to approach, then steer toward an intercept point when they see the player. Breaking contact and staying out of sight lets heat decay.

## System and asset pipeline

| File | Responsibility |
| --- | --- |
| [generate_assets.py](generate_assets.py) | Assembles the licensed models and credits, bakes the road markings, planting beds, clothing and props, and exports the playable asset kit. |
| [third_party/](third_party/) | Game-ready inputs for offline rebuilds, with artist credits, source listings, licenses, and adaptation notes. |
| [generate_district.py](generate_district.py), [generate_scenery.py](generate_scenery.py) and [generate_palms.py](generate_palms.py) | Bake the waterfront, 33 modeled high-rises, bridge, traffic signals, shop signs, feather palms, sky and five synthesized WAV cues. The city and scenery generator share the lot dimensions. |
| [generate_hud.py](generate_hud.py) | Rasterizes the bundled Barlow Semi Condensed letterforms and writes proportional glyph metrics. The [font license](third_party/HUD-TYPE-LICENSE.txt) travels with the output. |
| [assets/](assets/) | Playable GLBs, surface and HUD textures, sound cues, and [model credits](assets/ASSET_CREDITS.md). |
| [city.py](city.py) | Places eight-metre street tiles, buildings, props and solid boundaries. Defines traffic lanes, sidewalk circuits, and the same street centerlines used by the radar. |
| [driving.py](driving.py) | Integrates engine, brake, lateral tire, and drag forces. Chassis mass and speed affect handling. The handbrake reduces lateral grip. Steering and wheel travel drive the wheel joints. |
| [gameplay.py](gameplay.py) and [health.py](health.py) | Player transition states, traffic sensing, pedestrian wandering and flight, shared damage, weapons, camera-assisted hit detection, crime events, pursuit, and courier payouts. |
| [presentation.py](presentation.py) | Maps simulation state to model instances and joint poses. Animates walking, wheel spin and steering, cruiser beacons, weapon attachments, shot flashes, tracers, and the delivery marker. |
| [engine_bridge.py](engine_bridge.py) | Defines the four abstract interfaces and binds physics, input, models, audio and HUD drawing to the engine. |
| [port_renderer.py](port_renderer.py) and [shaders/](shaders/) | The rendering part of the bridge. Reuses the engine's SDL window, mesh uploads and scene objects, then draws the sun's shadow map and the player's view. |
| [__main__.py](__main__.py) | Wires the adapters, routes input to the current player state, updates the chase camera, triggers audio, and supplies the HUD and radar data each frame. |

### Rebuild the artwork

Run the standalone script from any working directory using its path. The default destination is the `assets` folder beside the script. From the repository root:

```powershell
py -3.12 engine/example/gtaclone/generate_assets.py
```

Pass `--output PATH` to export to a separate directory. The standard-library build copies the fourteen adapted GLBs from `third_party/models`, carries their credits into the output, and regenerates the procedural artwork and audio. It works offline. If you copy only `generate_assets.py` into an empty directory, it can still generate the original 17-model procedural starter kit.

Every shipped GLB can open independently in a glTF viewer. The building façades, vehicle paint and harbor props carry embedded PNG textures. The tree and shrub use baked vertex colors. The wheel origins sit at the hubs, and the characters' rigid limbs pivot at their joints. The runtime composes each animated pose with its authored rest and parent transforms.

### Street rendering

The chase camera uses a 60-degree vertical field of view and a 400-metre far plane. The skyline and bridge stay fixed across the harbor as the camera moves. Near surfaces receive warm directional light, cool sky fill and filtered shadows from a 2048² map. Ambient contact shading anchors tires and pedestrians on the raised pavement. Glass, paint and chrome respond separately to viewing angle. Fog softens the distant blocks, and passing buildings occlude the glow around streetlamps and signals.

The game ships compiled Direct3D and Vulkan shaders and Metal shader source. To rebuild them after editing the HLSL, run `python engine/example/gtaclone/shaders/build.py` with DXC and SPIRV-Cross on your path.

### Engine hooks

| Interface | Hooks to bind when porting |
| --- | --- |
| `EnginePhysics` | Raycast to the nearest world solid, query overlap, slide a box along free axes, and integrate force into velocity. The shipped adapter uses engine collision queries and a local Newtonian force integrator. |
| `EngineInput` | Named held buttons and press edges, relative mouse X/Y, window focus, and pointer capture. Gameplay consumes a `Commands` record per update. |
| `EngineScene` | `load_gltf_model(path: str)`, model instancing, live transforms and joints, simple effect geometry, collision-aware camera follow, WAV cues, and the per-frame elapsed-time callback. |
| `EngineUI` | Consume health, cash, weapon, ammunition, wanted level, prompts, heading, and world blips. The adapter projects road segments and blips onto a circular radar and lays out the HUD for the current window. |

The `TODO: Bind to custom Python engine API` comments identify the porting points. The supplied adapters implement them for this repository. Vehicle motion is planar arcade physics. Character articulation uses rigid joints, and the city is a single exterior district.

Port Calder uses shared engine culling and the directional shadow pass. The city keeps its glass, contact shading, and corona effects. Its radar and proportional text use the screen-space overlay.

### Features worth moving into engine tooling

- **Offline asset packaging.** The example gathers prepared models and their artist notices into each export. A shared packager could give other games reproducible builds even when a storefront changes its download links.
- **Animated model validation.** The vehicle checks load the shipped GLBs and verify that each wheel has geometry at the expected axle and that both cruiser beacons can be addressed individually. A shared validator could let each game declare its required joints and detect an incompatible model before play.

Run the deterministic sandbox checks with `py -3.12 -m unittest discover -s tests -p test_gtaclone.py`. They exercise the simulation, native collision, replacement models, and their rebuild inputs without opening a game window.
