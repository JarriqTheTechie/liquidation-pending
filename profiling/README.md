# Engine performance baseline

## Current 1080p frame budgets

On November 24, 2026, Direct3D 12 met the 33.33 ms budget for 30 FPS on every measured frame of both routes. Forest averaged 51–56 FPS and Port Calder averaged 39–42 FPS on that backend. On Vulkan, Port Calder exceeded 33.33 ms on 36 of 180 frames, and Forest exceeded it on 13. None of the four configurations sustained the 16.67 ms budget for 60 FPS.

| Sample | Backend | Average submitted FPS, runs 1 / 2 | Median ms, runs 1 / 2 | P95 ms, runs 1 / 2 | Frames within 30 FPS budget | Frames within 60 FPS budget |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Forest | Direct3D 12 | 51.3 / 56.4 | 18.87 / 17.13 | 24.32 / 23.12 | 180 / 180 | 42 / 180 |
| Forest | Vulkan | 42.7 / 23.9 | 23.20 / 27.55 | 32.71 / 38.27 | 167 / 180 | 8 / 180 |
| Port Calder | Direct3D 12 | 41.7 / 38.5 | 23.93 / 25.05 | 26.96 / 30.96 | 180 / 180 | 0 / 180 |
| Port Calder | Vulkan | 33.8 / 29.8 | 27.93 / 28.42 | 40.97 / 66.16 | 144 / 180 | 0 / 180 |

The current checkout ran on Intel Iris Xe at 1920 × 1080. Each muted run walked the same route for 30 warmup frames followed by 90 measured frames. The second trial reversed the sample and backend order. FPS uses elapsed time between successful frame submissions, including simulation, rendering calls, and swapchain waits. A few long frames can lower the average even when most frames meet budget, as in Forest's second Vulkan run. These short routes cover gameplay after startup. [Benchmark and reproduction command](#forest-and-port-calder-in-engine-0100)

### Workstation and resolution check

The development workstation reported a Core i5-1235U, Intel Iris Xe integrated graphics, and 16 GiB of RAM. It was on AC power with the High Perf power plan. Six fresh processes ran the same Port Calder 0.10.0 snapshot and Direct3D 12 walking route with 30 warmup frames and 90 measured frames each. The window size was overridden at creation and its drawable pixel size verified. The order in each pair was 1080p then 720p, reversed for the middle pair.

| Drawable size | Median frame time by pair (ms) | Average submitted FPS by pair | Indexed draws per frame |
| --- | --- | --- | ---: |
| 1920 × 1080 | 39.05 / 37.86 / 50.40 | 25.5 / 25.1 / 19.1 | 555.6 |
| 1280 × 720 | 39.47 / 57.71 / 40.33 | 22.7 / 15.1 / 24.0 | 555.6 |

Reducing the pixel count by 56% improved the median frame time in one of three pairs. One system-wide sample during testing showed 76% CPU usage and 1,808 MiB of available memory. These short runs suggest that reducing the output resolution alone had little dependable benefit on this route. CPU work, fixed-size render passes and presentation waits still contribute at both resolutions. A comparison on a second machine would be needed to quantify the hardware difference.

### Retest after closing background applications

The same workstation ran the same Port Calder 0.10.0 snapshot and Direct3D 12 route again after resource-heavy applications were closed. The six fresh processes used the original resolution order, warmup and frame counts. Each run verified the drawable size and averaged 555.6 indexed draws per frame.

| Drawable size | Average FPS before → after | FPS after, by run | Median frame time after, ms by run | P95 after, ms by run | Frames within 33.33 ms before → after |
| --- | ---: | --- | --- | --- | ---: |
| 1920 × 1080 | 22.8 → 28.3 | 26.9 / 25.7 / 33.3 | 32.15 / 32.26 / 29.39 | 68.97 / 61.12 / 39.92 | 16/270 → 171/270 |
| 1280 × 720 | 19.7 → 33.2 | 34.3 / 35.6 / 30.2 | 26.45 / 27.38 / 31.97 | 52.08 / 34.63 / 43.99 | 16/270 → 212/270 |

Average FPS across the 270 frames at each resolution is estimated from the three rounded run speeds using their harmonic mean. It rose about 24% at 1080p and 68% at 720p. Both sets recorded zero frames within 16.67 ms. Slow frames persisted at 1080p even as more frames met the 30 FPS budget. During a 20-second retest sample, available memory ranged from 3,783 to 5,997 MiB and system-wide CPU use averaged 63%. The comparison measures the combined change in workstation load and does not isolate its CPU, GPU or memory contribution.

### Forest resolution test after closing background applications

Forest used the same 0.10.0 snapshot, Intel Iris Xe workstation, Direct3D 12 backend, and resolution order as the Port Calder retest. Each fresh process verified its drawable size and walked the same muted, seed-zero route. Each run discarded 30 warmup frames and measured 90 frames.

| Drawable size | Combined average FPS | Average FPS by run | Median frame time by run (ms) | P95 by run (ms) | Frames within 33.33 ms | Frames within 16.67 ms |
| --- | ---: | --- | --- | --- | ---: | ---: |
| 1920 × 1080 | 42.2 | 48.1 / 43.7 / 36.5 | 20.13 / 21.73 / 21.63 | 27.97 / 32.19 / 62.66 | 252/270 | 25/270 |
| 1280 × 720 | 45.6 | 46.5 / 63.1 / 35.1 | 20.89 / 15.06 / 20.67 | 34.51 / 22.69 / 72.90 | 245/270 | 103/270 |

Combined averages use the harmonic mean of the three rounded run speeds. At 720p, average throughput rose about 8% and more frames met the 60 FPS budget. The fraction meeting the 30 FPS budget was slightly higher at 1080p. Forest averaged 532.9–538.0 indexed draws per frame across the six runs. A 20-second sample recorded 58.6% system-wide CPU use and 2,946–5,864 MiB of available memory. The earlier busy-workstation resolution test covered only Port Calder, so the effect of closing applications on Forest remains unmeasured.

### Repeat of the Forest resolution test

The second pass repeated all six runs on the same Forest 0.10.0 snapshot and Direct3D 12 walking route, using the same resolution order, warmup, and frame counts.

| Drawable size | Previous → repeat combined FPS | Repeat FPS by run | Median frame time by run (ms) | P95 by run (ms) | Frames within 33.33 ms | Frames within 16.67 ms |
| --- | ---: | --- | --- | --- | ---: | ---: |
| 1920 × 1080 | 42.2 → 67.4 | 67.8 / 65.4 / 69.0 | 14.54 / 14.82 / 14.03 | 19.17 / 21.97 / 20.51 | 270/270 | 219/270 |
| 1280 × 720 | 45.6 → 95.6 | 95.0 / 96.4 / 95.3 | 10.24 / 10.02 / 10.10 | 15.20 / 14.42 / 15.85 | 270/270 | 266/270 |

All three runs at both resolutions averaged above 60 submitted FPS. Four frames missed the 60 FPS budget at 720p and 51 missed it at 1080p. A 20-second sample of system-wide CPU use averaged 32.2%, down from 58.6% in the previous pass. Available memory ranged from 4,577 to 5,755 MiB. Indexed draws also varied slightly, averaging 523.2–533.2 per frame across the six runs versus 532.9–538.0 previously. The comparison captures run-to-run variation under different workstation load.

## Forest and Port Calder in engine 0.10.0

At 1920 × 1080, Port Calder averaged 555.7 indexed draws per frame before the migration and 555.6 afterward. Forest averaged 520–524 before and 533–538 afterward. Forest's Vulkan median improved in both trials. For the other three sample and driver combinations, reversing the run order also reversed which build had the lower median. These runs establish draw counts and a range of frame times. They do not isolate Python time or establish an overall speedup.

Each cell below reads **before → after**. Trial 1 ran the baseline first, and trial 2 ran the migrated sample first. The numbers are milliseconds between completed frame submissions. P95 is the 95th percentile.

| Sample | Backend | Trial 1 median | Trial 1 P95 | Trial 2 median | Trial 2 P95 |
| --- | --- | ---: | ---: | ---: | ---: |
| Forest | Direct3D 12 | 17.5 → 31.4 | 24.4 → 40.7 | 18.2 → 17.6 | 24.9 → 23.1 |
| Forest | Vulkan | 33.1 → 21.6 | 47.5 → 38.8 | 19.4 → 18.8 | 31.9 → 29.0 |
| Port Calder | Direct3D 12 | 30.6 → 25.6 | 46.9 → 41.8 | 27.1 → 40.2 | 33.4 → 72.9 |
| Port Calder | Vulkan | 35.1 → 28.6 | 46.6 → 36.8 | 32.2 → 46.6 | 46.2 → 82.9 |

Each run used a source snapshot taken during the migration. It started a fresh process on the same Windows Intel Iris Xe machine, walked forward with the same mouse turn at a fixed 1/60-second simulation step, discarded 30 frames, and measured the next 90. The counter includes indexed draws from the world, HUD, and offscreen passes. Wall-clock measurements include presentation waits and varied with other desktop activity. Forest used the same seed and core scenery in both builds. Its background terrain streaming and renderer also changed during development, which limits attribution of its draw-count increase.

The captures show the Forest trail, the open field map, and the Port Calder street on both backends. The map retained its original 918-pixel width at 1080p after a correction to its layout. [Before-and-after screenshots](render-comparison.jpg)

To repeat the routes from the project root, run the following in PowerShell. [Benchmark source](example_route.py)

```powershell
foreach ($sample in 'forest', 'gtaclone') {
    foreach ($driver in 'direct3d12', 'vulkan') {
        .\.venv\Scripts\python.exe -m profiling.example_route $sample --driver $driver
    }
}
```

## Textured room on Windows

On November 23, 2026, the moving room with the imported door handle and two textured signs ran at 960 × 540 on Windows 11 Pro build 26200, an Intel Core i5-1235U and Intel Iris Xe Graphics. Each driver ran in three fresh Python 3.12.0 processes with SDL 3.4.20, 90 warmup frames and 600 measured frames per process. The profiler exercised the room's movement and turning code. Times below are wall-clock intervals between successful frame submissions.

| SDL GPU driver | Average FPS per run | Median interval per run (ms) | 95th percentile per run (ms) | Intervals over 16.67 ms |
| --- | --- | --- | --- | ---: |
| Direct3D 12 | 139.6 / 139.6 / 137.2 | 6.98 / 6.98 / 6.93 | 10.66 / 10.38 / 11.34 | 0 / 1,800 |
| Vulkan | 140.1 / 112.8 / 137.8 | 6.95 / 6.94 / 6.94 | 8.52 / 9.00 / 8.53 | 10 / 1,800 |

The second Vulkan run accounted for eight of the ten over-budget intervals and had a 26.58 ms 99th percentile. The measurements cover CPU submission and swapchain waits. Physical presentation and GPU execution would require separate measurements. [Full results](textured-room-results.txt)

The run used a fresh source-only copy of the workspace, which had no Git metadata. Following the root README, the copy used a new Python environment, a checksum-verified SDL download and a fresh build of the C collision library. Strict type checking and all 41 unit tests passed there. [Setup instructions](../README.md)

To reproduce the timings in PowerShell, run this from the project root.

```powershell
foreach ($driver in 'direct3d12', 'vulkan') {
    $env:SDL_GPU_DRIVER = $driver
    1..3 | ForEach-Object {
        .\.venv\Scripts\python.exe -m profiling.profile_engine room --warmup 90 --frames 600
    }
}
Remove-Item Env:SDL_GPU_DRIVER
```

### Live movement and focus replay

The replay held W for two seconds to reach the north wall, added A for one second to slide left, then transferred desktop focus to a second window with both keys still held. It checked the player's bounds against the native collision world on every update. The player stayed still while the other window had focus and after returning to the room. A fresh D press then moved the player right. The keyboard events were queued through SDL and the engine used its normal wall clock.

| Driver | Measured FPS at 30 / 120 caps | Wall contact Z (m) | Final X at both caps (m) | Endpoint difference (m) |
| --- | --- | ---: | ---: | ---: |
| Direct3D 12 | 29.98 / 119.97 | 3.250 | −1.414214 | 0.000000 |
| Vulkan | 30.00 / 120.01 | 3.250 | −1.414214 | 0.000000 |

The allowed difference is one 1/64-second simulation step at 2 m/s, or 0.03125 m. To repeat the replay, run the command below on an interactive desktop with Tk and a display that can sustain 120 FPS. Click the room's title bar if prompted and leave movement controls idle. Set `SDL_GPU_DRIVER` to select a backend. [Replay code](verify_room_movement.py)

```powershell
.\.venv\Scripts\python.exe -m profiling.verify_room_movement
```

## Original cube room and grid

Measured November 23, 2026 on Windows 11 with an Intel Core i5-1235U, Intel Iris Xe Graphics, Direct3D 12, SDL 3.4.20 and Python 3.12.0. All scenes rendered at 960 × 540.

The playable room met a 60 FPS frame budget on **99.2% of measured frames**. Its median frame interval was about 6.94 ms across all three runs, close to the empty window. The 1,024-cube scene exceeded the 16.67 ms budget on **31.2% of frames**.

| Workload | Submitted FPS, run averages | 95th percentile frame time, by run | Frames over 16.67 ms |
| --- | ---: | ---: | ---: |
| Empty window | 140.8–143.5 | 8.42–11.33 ms | 2 / 1,800 |
| Moving room, 81 cubes and 32 collision walls | 116.2–143.7 | 7.72–12.78 ms | 15 / 1,800 |
| 256 visible cubes | 130.2–143.5 | 9.50–12.19 ms | 4 / 1,800 |
| 1,024 visible cubes | 58.7–75.6 | 23.31–25.10 ms | 562 / 1,800 |

## Where the frame time goes

**Room.** The median movement and input update took 0.047–0.059 ms per frame across runs. The median time waiting for a swapchain image was 5.79–6.17 ms. Most typical frames spent more time waiting for the next image than updating and drawing the room. All 15 over-budget frames occurred in one run, whose 99th percentile reached 29.58 ms. The cause of those occasional stalls is unresolved.

**1,024 cubes.** The scene draw loop consumed 95.7–96.2% of average frame time, while acquiring an image averaged under 0.04 ms. Each cube shares the same mesh, but the renderer binds its buffers, builds and uploads a transform and tint, and issues an indexed draw for each object. In a separate instrumented run, building those per-object uniforms took 1.018 of the 1.711 seconds spent in the draw loop across 150 frames. That makes instanced drawing for repeated meshes a concrete first optimization to test. [Renderer](../engine/scene.py)

## Measurement and reproduction

Each workload ran three times in a fresh process, with 90 warmup frames and 600 timed frames per run. FPS is the reciprocal of the mean wall-clock interval between successful frame submissions. This includes event handling, simulation, draw submission and waits. GPU execution time and physical display presentation were not measured. The recorded baseline includes the room update in the scene draw timer. The current profiler reports update and draw times separately. The FPS and percentile columns show the range of the three runs. [Raw timing output](baseline.txt)

The room uses the example's update code with constant scripted movement and turning. Both grid workloads use one shared cube mesh and a fixed camera. To repeat a run from the repository root, use the project virtual environment with its SDL runtime and native collision library installed. [Runtime setup](../README.md#run-the-window-demo)

```powershell
.\.venv\Scripts\python.exe -m profiling.profile_engine clear --warmup 90 --frames 600
.\.venv\Scripts\python.exe -m profiling.profile_engine room --warmup 90 --frames 600
.\.venv\Scripts\python.exe -m profiling.profile_engine grid --cubes 256 --warmup 90 --frames 600
.\.venv\Scripts\python.exe -m profiling.profile_engine grid --cubes 1024 --warmup 90 --frames 600
```

For the separate Python function profile, run the following command. Profiler overhead affects timing, so the table uses the runs above.

```powershell
.\.venv\Scripts\python.exe -m cProfile -s cumulative -m profiling.profile_engine grid --cubes 1024 --warmup 30 --frames 120
```

## Static batching experiment

The experiment combines compatible objects into a mesh at load time, baking local placement and tint into its vertices. It preserves submission order, keeps objects with different live parents in separate batches, and splits before exceeding the 16-bit index limit. The existing renderer and movement update run normally.

| Workload and mode | Draws per frame | Mean scene draw, ms | Submitted FPS | Frames over 16.67 ms |
| --- | ---: | ---: | ---: | ---: |
| Updated room, original | 88 | 0.84–0.92 | 138.9–139.7 | 0 / 900 |
| Updated room, batched | 2 | 0.15–0.16 | 140.4–142.7 | 0 / 900 |
| 1,024 cubes, original | 1,024 | 11.66–16.71 | 57.1–82.0 | 128 / 900 |
| 1,024 cubes, batched | 1 | 0.08–0.12 | 127.7–137.8 | 14 / 900 |

Each mode ran twice for 450 frames after 60 warmup frames, reversing order for the second comparison. The room changed from 81 to 88 objects during the experiment. The table compares the two runs of each mode using the updated scene. The earlier room runs are also labeled by object count in the [raw measurements](batching-results.txt).

Batching gives the room CPU time for additional gameplay work. The larger grid also gains frame rate. For 1,024 cubes, merging took a median 48 ms before upload across seven timed builds, and the packed vertex and index data grew from 648 bytes for one shared cube to 648 KiB. For fixed room geometry, that tradeoff makes load-time batching worth considering. For many copies of one mesh, GPU instancing would preserve shared geometry and send one placement and tint per instance. Its speed will need a separate benchmark.

To reproduce the comparison, run each workload with both modes from the repository root.

```powershell
foreach ($workload in 'room', 'grid') {
    foreach ($mode in 'original', 'merged') {
        .\.venv\Scripts\python.exe -m profiling.compare_batches $workload $mode --warmup 60 --frames 450 --cubes 1024
    }
}
```

## Python render-loop cost

### Forest terrain workers on the 0.17.0 checkout

On the i5-1235U workstation with CPython 3.12, each job generated and packed the ground and water meshes for one 48 m terrain tile. A batch contained four level-of-detail 1 tiles from seed 0 at (2, −1), (3, −1), (4, 0), and (5, 1). Each job constructed a fresh world. The parent and worker processes warmed the terrain code caches before measurement. [Terrain generator](../engine/example/forest/wilderness_stream.py) and [mesh packing](../engine/example/forest/stream_mesh.py)

| Execution mode | Batch time in three sweeps (ms) | Median (ms) |
| --- | --- | ---: |
| Inline on one thread | 234.78 / 226.13 / 215.20 | 226.13 |
| One worker thread | 246.02 / 202.61 / 206.01 | 206.01 |
| Two worker threads | 208.14 / 203.96 / 216.39 | 208.14 |
| One worker process | 242.87 / 232.99 / 197.32 | 232.99 |
| Two worker processes | 109.11 / 166.05 / 93.58 | 109.11 |

The three sweeps varied the execution order and reused the pools. Timing included job submission and delivery of all 76,160 bytes of packed vertices and indices to the parent. Every run produced identical bytes. Two worker processes completed the batch about 2.1 times as fast as inline execution. The experiment excluded pool startup, the live streamer's deliberate worker sleeps, vegetation, GPU uploads, and competition with a running game. Gameplay frame times and total memory across the parent and child processes would need to be measured on [the chunk-crossing route](wilderness_walk.py).

#### Scaling the terrain process pool

The follow-up used 24 distinct tiles so pools larger than four had enough independent jobs. Each run generated and packed seed-zero LOD1 ground and water meshes, returning 404,016 bytes equal to the serial reference. One pool was active at a time. Each pool received an untimed warmup batch and then three timed batches. A second sweep reversed the pool-size order. [Reproduce the worker-count benchmark](compare_terrain_processes.py)

| Worker processes | Median time for 24 tiles | Range across six timed batches |
| ---: | ---: | ---: |
| 1 | 1,131 ms | 953–1,962 ms |
| 2 | 574 ms | 532–666 ms |
| 4 | 352 ms | 292–471 ms |
| 6 | 262 ms | 233–321 ms |
| 8 | 255 ms | 220–354 ms |
| 10 | 344 ms | 204–447 ms |
| 12 | 424 ms | 278–514 ms |

On this i5-1235U, eight workers had the lowest median. Six finished within 3% of that time, and the run ranges overlapped. These CPU-only measurements include result transfer and exclude pool startup and live rendering. During ordinary walking, Forest currently keeps one tile future in flight. Comparing larger pools during play requires feeding them multiple tiles, then measuring frame times, tile readiness and memory together. Run the benchmark from the project root with `python -m profiling.compare_terrain_processes`.

### Native visibility test

On November 24, 2026, a CPU-only experiment compared the engine's Python frustum test with an equivalent C loop called once per pass through `ctypes`. Both tested the same 1,024 synthetic world-space boxes against the same six planes, used double precision, and wrote one visibility byte per box. The complete masks matched on every pass at all four camera headings. [Engine visibility test](../engine/_visibility.py)

| Median time per 1,024-box pass | Run 1 | Run 2 |
| --- | ---: | ---: |
| Python loop | 2.307 ms | 1.385 ms |
| Native C loop and one Python-to-C call | 0.022 ms | 0.013 ms |
| Time saved | 2.285 ms | 1.372 ms |

Each run used two warmup batches and 15 measured batches per implementation, alternating the order. Each batch timed 64 passes and checked every mask outside the timer. Both loops reused their input and output allocations. The C compiler used `-O2`. The figures exclude building or updating the bounds, packing the initial arrays, issuing draw commands, and GPU work. They estimate the benefit of keeping this particular data in native memory across frames.

A separate function profile of the Port Calder 0.10.0 snapshot covered the game update on the 1080p Direct3D 12 walking route. Across 90 measured frames it recorded 23,670 calls to synchronize model instances and 62,760 ray-versus-box checks from 523 raycasts. Model synchronization accounted for 2.28 seconds of the 4.85 seconds inside the instrumented update, and raycasts accounted for 1.25 seconds. Profiling adds overhead, so these numbers identify candidates for batching. An end-to-end comparison would include the cost of transferring changes to C and waiting for the GPU. [Game update and raycasts](../engine/example/gtaclone/engine_bridge.py)

### Existing Python renderer measurements

Two fresh runs of the moving room and the 1,024-cube grid used Direct3D 12 at 960 × 540 with 60 warmup frames and 300 measured frames per run. The room averaged 83–95 submitted FPS. Its median gameplay update took 0.11–0.16 ms, although 50 of 600 total frame intervals exceeded 16.67 ms. The source of those spikes is unresolved. The grid averaged 57–58 submitted FPS, with mean scene draw times of 16.48–16.98 ms.

In a separate grid run, cProfile attributed 1.667 of 2.979 seconds in the draw loop to 153,600 calls to `_object_uniform`, which computes the object-to-clip matrix and packs it with the tint in a ctypes array.

A second experiment kept the camera and grid fixed and retained every buffer bind, uniform upload and draw call. After 60 warmup frames, it alternated 20-frame blocks in original/reuse/reuse/original order for 640 frames. The reuse variant looked up the precomputed uniform by object identity. Across 320 frames per variant, the median time inside the scene draw method fell from **19.91 ms to 8.43 ms**. This measures CPU-side elapsed time in the renderer, including native calls. The cached values depended on the fixed camera, placements, tints and aspect ratio.

## Materials and distance rendering

Run `python -m engine.example.distance_workshop` for the checkerboard path, pixel-art sign and two rows of firs. The camera replay uses the same 24 poses at 384 x 216 on Direct3D 12 and Vulkan. The initial checkout and the changed renderer produced these results on the Intel Iris Xe.

| Main-pass measurement | Initial checkout | Distance features enabled |
| --- | ---: | ---: |
| Draws per frame | 44-46 | 5 |
| Triangles per frame | 2,608-2,752 | 900-1,044 |
| Distant checkerboard shimmer, green levels/frame | 50.2411 | 0.0000 |

Shimmer is the mean absolute change between consecutive GPU readbacks over a fixed 36 x 6 pixel strip of the distant path. The filtered strip averaged 128/255. Replaying with base-level sampling on the changed renderer gave 50.2409. The magnified sign reproduced its two source intensities, 16 and 240. [Initial replay](group5-route-before.txt) and [changed replay](group5-route-after.txt).

Both drivers submitted a single 36-index draw with 500 instances. Moving and tinting one crate changed 162 pixels in its region and preserved the other 499. A Python red pane and imported green GLB pane over an opaque black wall produced red/green channels of 128/38 from one side and 89/77 from the other. The blue object behind the wall contributed zero. Seven camera samples around a tree threshold drew 72, 72, 72, 6, 6, 6 and 72 triangles. [D3D12 acceptance](group5-acceptance-direct3d12.txt) and [Vulkan acceptance](group5-acceptance-vulkan.txt).

`Material(sampling="mipmap")` selects trilinear sampling. `"sharp"` uses nearest texels at the base level and `"linear"` filters the base level. The default `"auto"` honors imported GLB sampler settings and retains existing sampling for Python materials. `Material(blend=True, opacity=.5)` uses source-over blending after opaque draws, with depth testing and back-to-front sorting by placement bounds center. GLB BLEND multiplies base-color factor, vertex and texture alpha. Blended placements do not cast shadow maps. Intersecting translucent geometry may need to be split into separately sorted placements.

`SceneObject.lods` accepts a descending tuple of `engine.MeshLOD(below_fraction, mesh)` entries. The threshold measures the bounding-box diagonal projected at its center as a fraction of viewport height, with a 5% hysteresis band. File-backed `Model.lods` accepts `engine.ModelLOD(below_fraction, path)` for a single unskinned base primitive. Alternates must load as flat meshes and share the base material. Direct-model records in scene version 12 serialize these paths under `models[].lods[].path`, relative to the asset root. Shadow maps use the base mesh. Instancing groups adjacent compatible opaque draws sharing mesh, sampler, texture and material. Skinning, alpha cutouts, transparent materials, local lighting and shadow reception retain individual draws.

Run the replay and acceptance checks separately from timing, since readback waits for the GPU.

```powershell
foreach ($driver in 'direct3d12', 'vulkan') {
    $env:SDL_GPU_DRIVER = $driver
    python -m profiling.distance_route
    python -m profiling.distance_route --time
    python -m tests.verify_distance
}
```

For an earlier checkout, use the same workshop and profiling module and add `--reference`. This uses base-level sampling and full-detail trees. The timing mode repeats the 24 poses, warms up for 96 submitted frames and measures the next 600 intervals between successful submissions without pixel downloads.

The historical moving room at 960 x 540 had median frame-submission times of 6.93-6.98 ms on Direct3D 12 and 6.94-6.95 ms on Vulkan. During concurrent rollout work, fresh baseline P95 ranges across three runs were 10.25-16.26 ms on D3D12 and 10.22-28.43 ms on Vulkan. The first changed runs gave 36.69-69.77 ms and 23.43-84.16 ms, respectively. Six owner workspaces, a WSL build and release QA were active, and a CPU spot check at the end reported 68% load. [Initial room samples](group5-room-before.txt) and [first changed room samples](group5-room-after.txt).

### Interleaved comparison after release verification

With the release tests finished and WSL compilation paused, each driver ran the pristine renderer and the changed renderer in fresh processes. Trial 2 reversed both backend and revision order. The workshop repeated the same frame-indexed camera poses. The room used its historical movement script, which advances simulation according to elapsed time. Each cell gives the pristine and changed frame-submission intervals in milliseconds.

| Workload | Backend | Trial 1 median, before / after | Trial 1 P95, before / after | Trial 2 median, before / after | Trial 2 P95, before / after |
| --- | --- | ---: | ---: | ---: | ---: |
| Moving room | Direct3D 12 | 9.54 / 9.85 | 32.20 / 23.42 | 8.48 / 7.26 | 16.20 / 15.25 |
| Moving room | Vulkan | 8.24 / 9.95 | 15.25 / 18.97 | 8.19 / 7.68 | 16.88 / 14.24 |
| Distance workshop | Direct3D 12 | 8.09 / 7.18 | 16.56 / 14.16 | 7.88 / 7.51 | 15.57 / 14.88 |
| Distance workshop | Vulkan | 8.99 / 7.64 | 14.84 / 14.01 | 8.27 / 7.57 | 15.91 / 13.70 |

The workshop median and P95 decreased in all four pairs. The Vulkan room P95 increased in the first trial and decreased in the second. CPU utilization sampled before each process ranged from 2% to 100%, with Codex, remote desktop, WebView and Python activity observed. These paired samples do not establish an isolated GPU execution-time change. [Raw timings, CPU samples and run order](group5-paired-timing.txt).
