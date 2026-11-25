# Watercolor playthrough verification

The **Original** half of each comparison is the previous playable build with its subtle watercolor filter enabled. The **Watercolor** half uses the repainted game. Both halves use the Cinematic preset, Vulkan and the same 1920 × 1080 drawable. Each still preserves the native resolution of both views.

## Ferry Landing

The review begins at the original spawn. A recorded camera input looks straight down the street toward the iron gate. Ren speaks with Sota, walks across sunlit paving, steps beneath the west tea awning and speaks with Ume. He passes through the gate, turns to look back through it and visits Mio. The tea counter lies inside the shadow projected by the modeled canopy. Each run goes through normal game input, collision, animation and dialogue.

| View | Simulation tick | Comparison |
| --- | ---: | --- |
| Original opening camera at spawn | 3 | [Opening camera](../media/watercolor/spawn.jpg) |
| Ferry Landing, facing Indigo Lane | 248 | [Original and watercolor](../media/watercolor/landing.jpg) |
| Open road beside the canopy | 962 | [Open road](../media/watercolor/sunlit.jpg) |
| Ume in the shade of the tea counter | 1270 | [Tea counter and live dialogue](../media/watercolor/tea.jpg) |
| Reverse angle through the gate | 1830 | [Looking back](../media/watercolor/gate.jpg) |
| Mio's peach errand | 2364 | [Fruit counter](../media/watercolor/peaches.jpg) |

The [side-by-side walk](../media/watercolor/market-walk.mp4) runs for 27.03 seconds at 30 frames per second. The 811 matched frames follow the same 60 Hz simulation in real time. The movie has two 960 × 540 views and omits audio. The stills retain more detail for inspection of the jacket emblem, rooflines, signage and paper.

In open sun, the gold shoulder trim and white crane separate from the dark jacket. Beneath the tea canopy, the paving goes violet and the trim darkens, but the wing silhouette and Ume’s live dialogue remain legible. On the reverse angle, the texture marks stay on the timber and paving while the ragged paper border stays on the screen. The finest distant ropes and sign edges can still step between pixels during the turn.

## Other parts of the game

The normal mission replay supplies [Indigo Lane combat](../media/watercolor/duel.jpg), [Canal Crossing](../media/watercolor/crossing.jpg), [the fight in Customs Square](../media/watercolor/captain.jpg), [the repaired stall](../media/watercolor/reopening.jpg) and [the ending](../media/watercolor/ending.jpg). The return still uses the same inspection camera in both builds. All four districts share one continuous daytime level.

The [character study](../media/watercolor/character-detail.jpg) and [street study](../media/watercolor/street-detail.jpg) isolate the geometry refinement. Their left views use the repainted game immediately before the mesh and lighting refinements. Both columns use matching camera angles, animation ticks and native renderings. Ren’s hair tips taper and his thumb separates from the palm. At this inspection distance the other fingers read as a single grouped shape. In the street, the chamfered timbers catch a narrow rim of light, the canvas edge sags and the shop-front step breaks into individual stones.

## Reproducing the comparison

Run the following from the repository root in the project's Python 3.12 environment. The original `indigo_quay` package must be an untouched snapshot from before the repaint. Its neighboring `gtaclone/assets` must resolve to the existing shared HUD font. The camera driver and game engine are common to both runs. The review suite uses Pillow, NumPy and `imageio-ffmpeg`. Ordinary gameplay uses the packaged assets directly.

```powershell
$review = 'engine/example/indigo_quay/tools'
python "$review/review.py" walk --game-dir $originalGame --output $before --motion
python "$review/review.py" walk --output $after --motion
python "$review/review.py" landmarks --game-dir $originalGame --output $before --only spawn duel crossing captain reopening ending
python "$review/review.py" landmarks --output $after --only spawn duel crossing captain reopening ending
python "$review/pair_captures.py" $before $after engine/example/indigo_quay/media/watercolor
python "$review/review.py" details --game-dir $paintedGame --output $paintedDetails
python "$review/review.py" details --output $finalDetails
python "$review/pair_details.py" $paintedDetails $finalDetails engine/example/indigo_quay/media/watercolor
python "$review/check_art.py" $originalGame
python -m unittest engine.example.indigo_quay.tools.test_painted_hud tests.test_indigo_quay_mission tests.test_indigo_quay_presentation
python -m engine.example.indigo_quay.tools.check_paint --backend vulkan
python -m engine.example.indigo_quay.tools.check_wind --backend vulkan
python -m engine.example.indigo_quay.tools.check_contact --backend vulkan
```

The pairing step checks simulation tick, player pose, camera position and orientation, dialogue, viewport and frame count before composing the review. The asset check compares geometry attributes, indices, material partitions, skeleton bindings, animation channels and keyframe data against the original GLBs.

## Compatibility checks

All 51 final GLBs passed Khronos validation with zero errors, warnings or informational findings. The 91 primitive/material assignments, 80 UV0 stream bindings, 13 skins, socket hierarchy and 105 animation clips match the original. All 51 models reference new paint. The foliage PNG retains every original alpha texel, including its 44.2% coverage at a 0.5 cutoff.

The geometry audit compares each GLB with the original. It found 54 explicitly permitted primitive revisions and 37 byte-identical primitives. It checks unedited streams, material layout, valid triangle indices and vertex counts, finite positions, unit normals, original UV chart bounds and designated atlas cells. It also verifies joint indices and normalized skin weights. The revised cast surfaces belong to `ren`, the four `bandit` variants, and the eight near/far `civilian` variants. Revised market surfaces belong to the four `awning`, `shop` and `wares` variants, the two `standard` variants, `crates`, `quay`, `willow` and `wisteria`. The paving mesh retains its original geometry. Gameplay state, checkpoints, AI, inputs, sword contact, errands and replay source files passed byte comparisons.

The automated first visit completed all five errands and three fights in 38,328 simulation ticks (10 minutes 39 seconds), with 22 conversations, seven yields and three checkpoints. The two game-local paper tests and eight gameplay/presentation tests passed. They cover sharp live dialogue fitting its parchment and the screen-clear center and border order at 1080p, 1440p and 4K, plus combat windows, camera framing, crowd detail switches, stall repair and checkpoint retry.

## Native material and motion checks

| Check | Measured result |
| --- | --- |
| Ordinary, instanced, skinned and alpha-tested surfaces under the same sun | Vulkan and D3D12 both produced RGB (227, 180, 126) in light and (118, 111, 120) beneath a moving blocker. All four recovered their original sunlit value after it moved. The foliage cutout remained open. |
| Awning phase change under a fixed camera | Vulkan changed 21,455 cloth pixels and D3D12 changed 21,442. Each backend also changed 1,134 pixels in the projected floor shadow. All 1,277 sampled exposed support pixels stayed fixed. Repeating the first wind phase reproduced its frame exactly. |
| Contact beneath a curb | With cast shadows disabled, the Vulkan depth-contact pass darkened the adjacent floor by a median 18.33 of 255 levels and a maximum of 20. The separated control region had zero change. |

At 2560 × 1440, D3D12 rendered the lane duel and its parchment objective and combat prompt. At 3840 × 2160, Vulkan rendered the lane with a live walking objective. Inspection at native pixel scale showed complete lettering, with the world wash ending beneath the type. The original and final 1080p walkthroughs and eleven still pairs were captured on Vulkan. The paired H.264 file was decoded end to end at 1920 × 584.

## Capture-free timing

Windows, Intel Core i5-1235U, Intel Iris Xe, driver 32.0.101.7088, Vulkan, Cinematic at 1920 × 1080. Both builds used the same hidden SDL3 window and a full-size native GPU render target. Each frame included the normal mission input, pose and camera update, shadow pass, painted world with depth, final resolve and live HUD. The timing driver waited for the GPU to finish each submission. The measurements express synchronized CPU-plus-GPU frame intervals. Window presentation and queue overlap can change the interactive frame rate.

Each of three alternating original/final runs measured the same 150 frame intervals after a 30-frame warmup per area. Startup, shader creation, screenshots and encoding were outside the measurement windows. To repeat one pair, run each command in its own process.

```powershell
python "$review/review.py" time --game-dir $originalGame --output $before
python "$review/review.py" time --output $after
```

| Area | Original run medians (ms) | Final run medians (ms) | Typical original → final |
| --- | --- | --- | --- |
| Ferry market | 53.70, 47.75, 57.63 | 52.33, 54.33, 56.51 | 53.70 → 54.33 ms (+1.2%) |
| Indigo Lane duel | 53.58, 67.20, 58.71 | 42.32, 49.91, 52.94 | 58.71 → 49.91 ms (−15.0%) |

| Area | Original run 95th percentiles (ms) | Final run 95th percentiles (ms) | Median of run p95s |
| --- | --- | --- | --- |
| Ferry market | 86.71, 118.79, 86.32 | 80.00, 83.67, 68.30 | 86.71 → 80.00 ms |
| Indigo Lane duel | 116.84, 114.60, 96.35 | 50.46, 65.66, 127.78 | 114.60 → 65.66 ms |

The typical final market interval was 0.63 ms longer, inside the run-to-run spread. The typical duel interval was 8.80 ms shorter. One final duel run reached a 127.78 ms 95th percentile, so perceptible hitches remain possible on this integrated GPU. A steady 60 Hz presentation requires 16.67 ms per frame.
