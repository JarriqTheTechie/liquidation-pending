# Stormbell · The Silent Summit

A courier brings the missing clapper back to a storm-struck mountain shrine. Climb the lantern stair, fight two keepers on the covered bridge, and reach the bronze bell beyond the guardian. The split-circle seal before the bell court restores health and serves as the checkpoint.

[![Six views from the game](gameplay.jpg)](gameplay.jpg)

[Open the guardian fight at its native 1920 × 1080 resolution](guardian.jpg)

## Play

From the engine checkout, with the repository's SDL3 and collision library available, run the following command. The window opens at 1920 × 1080. All models, textures, audio and compiled shaders ship with the example.

```powershell
.\.venv\Scripts\python -m engine.example.stormbell
```

Add `--quality cinematic --fullscreen` for denser scenery, wider ink contours, layered rain and a 2048-pixel shadow map updated every frame. Performance is the default. It uses a 1024-pixel map and refreshes moving shadows every second rendered frame, or immediately when the light volume moves. Both presets render at the window's drawable resolution. Add `--mute` to silence the soundtrack and effects.

SDL selects the graphics driver unless you supply `--backend`. On the tested Intel Iris Xe, the fastest configuration for the bridge fight was the Performance preset with `--backend vulkan`.

| Action | Mouse and keyboard | Gamepad |
| --- | --- | --- |
| Move / orbit camera | WASD / mouse or arrow keys | Left / right stick |
| Light cut / heavy cut | Left / right mouse button | West / North |
| Parry / directional dodge | E / Space | East / South |
| Lock or unlock / cycle target | Tab / C | D-pad up / right |
| Read, train, return the clapper, skip or confirm | Enter | D-pad down |
| Pause / resume | Esc | Start |
| Leave from pause, defeat or victory | Backspace | D-pad left |

Tap light again after contact to continue the three-cut chain. Parry as the blade reaches you. Parries and committed heavy strikes strain an opponent's posture. Move in and use light on a broken opponent for a riposte. On the bridge, cycle between the sword and spear. In the guardian's second phase, watch the ground and dodge outside the marked circle.

The three votive racks stand on the east parapet below the first stair, the west parapet beyond the sentinel, and the west side of the checkpoint. Read a rack and interact again to enter its training ring. Each rack teaches four forms followed by a live duel. Master one to earn a red cord and six additional points of vitality. You can leave a trial at any time. Ringing the bell ends the mission and unlocks an immediate guardian rematch.

A simulated first visit with imperfect timing completed the full ascent, all three training duels and the bell in **7 min 41 s** of game time. Following the scenic route and skipping training took **3 min 52 s**. Both measurements come from the included input replay.

## Art and sound

The example contains **72 original production assets**, counting a painted material set or a four-frame effect sheet once. Instanced scenery, animation clips, individual material channels, shader binaries, source paintings and preview images do not add to the count.

| Asset family | Count | Contents |
| --- | ---: | --- |
| Animated fighters | 4 | Courier, blade sentinel, spear warden and two-phase guardian. Each GLB carries 26 joints, weighted equipment, secondary-motion bones and 20 clips. |
| Equipment | 6 | Courier sword and sheath, three keeper weapons and the transported bronze clapper. |
| Scenery | 26 | Stairs, paving, torii, galleries and piers, tiled pilgrim halls, cliff islands, pine, cedar, maple, bell pavilion and hanging bell. |
| Painted material sets | 12 | Courier face, guardian mask, patterned cloth, lacquer, six architectural surfaces, foliage and a panoramic cloud sea. Related surfaces share atlases in the renderer. |
| Effects | 8 | Sword arc, parry flare, contact, posture break, lightning seal, rain, paper and bell wave. |
| Interface | 4 | Courier and guardian portraits, summit end card and a HUD atlas with the title treatment. Barlow glyphs come from the repository's OFL-licensed type atlas. |
| Audio | 12 | Two original looping scores, wind, rain, stone and wood footsteps, sword air, impact, parry, guard break, thunder and bell. |

The [character and motion study](source_assets/cast_study.jpg) shows the shipped meshes in neutral light. The [cast workshop](source_assets/cast_notes.md) and [shrine workshop](source_assets/shrine_art.md) include dimensions, source art, prompts and construction details. The [paint masters](source_assets/paint/PROMPTS.md) accompany the baked assets.

## Build and inspect

`game.py` connects the example to the engine's camera, collision, skinned models and input. The simulation, move windows, blade sweeps, trials and replay live in `duel*.py`. The shrine layout and physical route live in `shrine.py` and `shrine_scene.py`. `renderer.py` and `shaders/` supply the cel and ink passes. `effects.py` handles sound and world-space effects, and `hud.py` presents the interface.

For asset development, install Pillow and NumPy in a build environment. The following modules run from the repository root. Rebuild the socket traces after changing attack animation or weapon geometry.

```powershell
python -m engine.example.stormbell.source_assets.cast_export
python -m engine.example.stormbell.duel_blades
python -m engine.example.stormbell.source_assets.shrine_bake
python -m engine.example.stormbell.source_assets.bake_effects
python -m engine.example.stormbell.source_assets.bake_interface
python -m engine.example.stormbell.source_assets.bake_audio
```

To rebuild the character shaders, run `python -m engine.example.stormbell.shaders.build --dxc <path-to-dxc> --spirv-cross <path-to-spirv-cross>`. The shader compiler produces DXIL, SPIR-V and Metal source variants.

The walkthrough submits the same commands as a player to the fixed 60 Hz simulation, including movement to each rack, mistimed parries, fights and bell interaction. The native profiler replays the bridge battle and the guardian's phase change at 1080p. The capture option requires Pillow and saves frames read from the GPU. The two character studies in the capture sequence use alternate camera positions in the live scene.

```powershell
python -m unittest tests.test_stormbell_duel tests.test_stormbell_presentation
python -m engine.example.stormbell.duel_replay --walkthrough
python -m profiling.stormbell_duel --backend direct3d12 --quality performance
python -m profiling.stormbell_duel --backend vulkan --quality cinematic --capture-dir captures
```

All 36 shipped GLBs passed the Khronos glTF validator with zero errors and warnings. Gameplay checks cover attacks that cross between ticks, correct and mistimed parries, posture breaks, training rewards, checkpoint recovery and the bell rematch. The presentation checks exercise the actual font atlas, gamepad prompts, camera projection and HUD across all nine mission states.

### 1080p performance

These timings were recorded on Windows using an Intel Core i5-1235U, Iris Xe graphics (driver 32.0.101.7088) and 16 GB of RAM. Each row is a fresh muted launch with 40 warmup and 320 measured frames per encounter. Values include one fixed simulation tick, rendering and presentation. The physics and input simulation runs at 60 Hz in ordinary play. Slower rendered frames can require multiple simulation ticks.

| Backend and preset | Bridge median / p95 | Guardian median / p95 |
| --- | ---: | ---: |
| Vulkan · Performance | 25.18 / 37.84 ms | 20.98 / 31.00 ms |
| Direct3D 12 · Performance | 33.82 / 49.03 ms | 27.63 / 44.09 ms |
| Vulkan · Cinematic | 37.15 / 53.35 ms | 26.80 / 43.06 ms |
| Direct3D 12 · Cinematic | 36.99 / 54.84 ms | 29.61 / 48.71 ms |

The fastest run gave approximately **40 FPS on the bridge and 48 FPS at the guardian** at the median. Both exceeded the 16.67 ms frame budget for sustained 60 FPS. The bridge costs more because three nearby animated fighters share a view with the covered gallery, foliage, shadows and rain.

## Systems that could move into the engine

| Candidate | Why another game might use it |
| --- | --- |
| Material-selectable cel and silhouette passes | Skinned characters need lighting that follows their normals, cast shadows and animated poses. A selectable surface pass would let games share that work while keeping their own tones, contour widths and paint. |
| Shared per-frame skeleton palettes | A coat, face and weapon often belong to the same rig. Sampling each bone once and reusing its matrix across those surfaces, shadows and outlines avoids repeated traversal without changing the pose. |
| Time-stamped sweeps between animated sockets | Here, samples at 120 Hz follow the real edge of each blade through a 60 Hz simulation. Tools, sports equipment and other fast-moving attachments could use the same sweep to catch contacts between ticks. Each game would still decide what a contact means. |
| Event-driven world-space flipbooks | The same atlas playback places a spark at a contact point, a warning on the ground and rain near the camera. Shared UV animation, orientation and pooling would remove mesh bookkeeping from other examples. |
| Two-subject camera framing | The lock-on camera tracks both fighters, changes distance with their separation and uses the collision world to clear the view. Conversations, co-op encounters and vehicles approaching a target could reuse that framing independently of the sword controls. |
| Spatial indexing for static collision | The shrine can skip distant staircase and railing colliders before making a short sweep. Larger maps could share a general index to speed up both character and camera movement while preserving the engine's exact contact tests. |
