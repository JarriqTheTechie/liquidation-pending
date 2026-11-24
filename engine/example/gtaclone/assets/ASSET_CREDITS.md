# Port Calder asset credits

These credits accompany the GLBs in this directory. Paths beginning with `models/` refer to the rebuild inputs in the example's `third_party/` directory.

# District buildings and streetlights

The GLBs in the table adapt meshes and textures from **Buildings | PS1 Asset Pack** by McPato. Summer Engine distributes the pieces individually in its Shooter · Retro PSX collection. The source pack and the adapted files are licensed under Creative Commons Attribution 4.0 International. [McPato](https://sketchfab.com/McPato) · [Original pack](https://sketchfab.com/3d-models/buildings-ps1-asset-pack-ce7ff457a9d649d886feec1ba955dd48) · [Summer collection](https://www.summerengine.com/asset-store/c/shooter-retro-psx) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

| Bundled model | Source mesh | Use in the district | Original Summer download SHA-256 |
| --- | --- | --- | --- |
| `building_brick.glb` | [Condo.001](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-condo-001) | Five-storey red-brick apartments | `2923a1688974f45dece593a0eb3b3dd83bc80d0505ed5b6483917749b597fb35` |
| `building_concrete.glb` | [Plane.017](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-plane-017) | Street-facing bakery and café with awnings | `bd61e33881db41294bbb7c99601bf6115521e71b252a802712a925c97c737c07` |
| `building_pizzeria.glb` | [Pizzeria](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-pizzeria) | Pizza shop with wraparound windows and sign bands | `3a3c8ff1d105286d1d08cb57ea7af526c480304ed4330c54ee3757a94cdd68f6` |
| `building_diner.glb` | [burguer](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-burguer) | Wood-clad burger diner with an awning | `fcbccc7aea6594858721ae28c1930a556ddd562513f21e7db25974311dcf1553` |
| `building_tower.glb` | [Plane.018](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-plane-018) | Apartment tower with cornices | `68e0c2bfc68b659973c3ff5b7f1c393385296bca21a6afa8d5e1f81bfd1d303d` |
| `streetlamp.glb` | [Circle.012](https://www.summerengine.com/asset-store/library-buildings-ps1-asset-pack-circle-012) | Single-arm streetlight | `0d4a00921e0997874fb2c7cc6c954fcf20be1d30cbf48c0da956249b6ebfd0c8` |

The adaptations bake each source node hierarchy into a grounded, meter-scale mesh. Building widths, heights, and depths match their district colliders. All three shop entrances face local +Z in engine coordinates. The lamp rotates to align its arm over the road, anchors at the middle of its pole base, and uses a warm base color for the bulb. Each model retains the original embedded base-color PNG and texture coordinates.

# Vehicle models

Kenney created the four vehicle meshes and their color-map texture for **Car Kit 3.1**. The originals came from the creator's free download. The archive includes `License.txt`, which identifies Kenney as the author and dedicates the pack to the public domain under CC0 1.0. This permits copying, modifying and redistributing the original and adapted assets, including commercially. [Kenney Car Kit](https://kenney.nl/assets/car-kit) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

The pack was identified in Summer Engine's indexed catalog. Its pack URL returned HTTP 404 during integration. The assets included here come directly from Kenney. [Summer Engine Car Kit catalog entry](https://www.summerengine.com/asset-store/pack/car-kit)

| Game model | Kenney GLB | Width × length × height in meters | Adaptation |
| --- | --- | --- | --- |
| `models/car.glb` | `sedan.glb` | 1.72 × 3.85 × 1.45 | Sedan body and four wheels |
| `models/coupe.glb` | `sedan-sports.glb` | 1.70 × 3.60 × 1.29 | Sports model with its rear spoiler |
| `models/van.glb` | `van.glb` | 1.94 × 4.55 × 1.83 | Panel van body and four wheels |
| `models/cruiser.glb` | `police.glb` | 1.76 × 4.06 × 1.62 | Patrol body with grille, four wheels and two independently animated lightbar lenses |

The adapted GLBs in `models/` are the rebuild inputs. Each contains a dedicated 1024 by 1024 Port Calder paint and trim atlas. The conversion turned the meshes to face engine +Z, centered the chassis at ground level and fitted its footprint to the corresponding driving controller. The original tire geometry has a 0.33 m radius in game. The wheel openings follow the resized tires. Wheel nodes use hub-centered origins and the animation names `wheel_fl`, `wheel_fr`, `wheel_rl`, and `wheel_rr`. The cruiser lenses use `beacon_l` and `beacon_r`. The window glass and plated trim occupy separate `glass` and `chrome` nodes so the renderer can light those surfaces independently. Each wheel carries its own tire sidewall, inset rim, and lug detail.

## Port Calder finishes

The sedan carries petrol-green paint, the coupe garnet enamel, the van blue-gray transport livery and the cruiser navy patrol paint with ivory door panels. The converted surfaces have directional highlights, pane reflections, window seals, door seams and textured headlamps. A crowned hood and roof, contoured rear fascia, inset tail lamps, metal mouldings, door handles and plate frames give the finishes depth. Baked reflections remain visible in a plain glTF viewer. The four models range from 4,397 to 4,733 triangles, including the wheel-mounted details.

## File fingerprints

The source meshes below are under `Models/GLB format/` in the Kenney download. SHA-256 values identify the exact input files and shipped adaptations.

| File | Original SHA-256 | Adapted SHA-256 |
| --- | --- | --- |
| Sedan | `b532ea7d2c59f7f6b22b138cf1955218a2c1898f1cea932af4d3fd563c3959b7` | `439a783004805a73e6c7210e299cfaaf0f70246ca8affbde93e02cf5475fe4f1` |
| Sedan Sports | `2889c428ca1dd9c975c3ff760eb8757883490410555ab60b818f712f583826d6` | `18790d6096a7c7b60aea893a9456da3cb44239d8fd0f861cd633593709752353` |
| Van | `ed4ed56e8e5ed98db050af09ed2062b3b6bb7b93eab1e563cb6774b387b233a1` | `c04847e3783dd22c246ee27ce61104ecd9ecea118dda516c339b012918c5376c` |
| Police | `a617b880594f56239b7ac4cf6fd4d74ebdae3ba6c5d842e77c76a5906eff352a` | `9db6d6072bee4cc05714558056027214a11763cf4f223d1ac44057aecdd60576` |

The source archive SHA-256 is `fac7dacac5c7874348cf19729af3ef205f3d366493edaf0a827d93f4fdf3d0c4`. The original Kenney `Textures/colormap.png` SHA-256 is `f3622a03a20c6696065cae9cbe391351be873508af190c2ebd1d420c055787a5`.

# Park planting

J. Prinsloo (Free3D handle `jprinsloo`, Reddit handle `Sonicay`) created the **Free Low Poly Nature Pack**. The artist released the pack under CC0 and linked a public download in their announcement. The same CC0 grant appears in the artist's description on Free3D, where the listing also displays a generic Personal Use License badge. These adaptations use the archive linked directly by the artist. [Artist's release and license](https://www.reddit.com/r/gamedev/comments/7gx3a8/free_low_poly_nature_pack_great_for_ludumdare_use/) · [Free3D listing](https://free3d.com/3d-model/free-low-poly-nature-pack-16603.html) · [Original archive](https://www.mediafire.com/file/h9shh0qtd0p9ctg/Low_Poly_Forest_Decoration_Pack.rar/file) · [CC0 terms](https://creativecommons.org/publicdomain/zero/1.0/)

| Adapted GLB | Source FBX in Low Poly Forest Decoration Pack | Width × height × depth | Triangles |
| --- | --- | --- | --- |
| `models/street_tree.glb` | `Trees/FBX Files/Tree 1.1/Tree1.1.fbx` | 3.951 × 5.400 × 4.189 m | 1,468 |
| `models/park_shrub.glb` | `Bush/FBX Files/Bush2.3/Bush2.3.fbx` | 1.597 × 0.910 × 2.002 m | 196 |

The Port Calder versions bake the source transforms, retain the faceted normals, scale the meshes uniformly to meters, and place each origin at ground level. The tree pivots around the base of the trunk. The source foliage, bark and petal colors were muted for dusk and packed as normalized vertex colors. Each model uses a single indexed triangle primitive with 16-bit indices.

SHA-256 of the creator's RAR archive is `625f86de040c24b19b48a4ab1915994e413b943df7963bf83979fa5509fb0274`.

# Waterfront and alley props

Tomitos created the **PSX Industrial Pack**. Port Calder uses its corrugated CargoContainer for the loads on the east pier's three cranes and its open Dumpster in the service alleys. Both meshes and their baked textures are distributed under Creative Commons Attribution 4.0 International. [Original pack by Tomitos](https://sketchfab.com/3d-models/psx-industrial-pack-12cb749961974f94a4063e67dafb2d76) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

| Port Calder file | Summer Engine download listing | Original GLB SHA-256 |
| --- | --- | --- |
| `cargo_container.glb` | [CargoContainer](https://www.summerengine.com/asset-store/library-psx-industrial-pack-cargo-container) | `54fe2256f46d921e2ae7d518c220ed3c383e2ccc3d29ec377283a4d4cb0b2b43` |
| `dumpster.glb` | [Dumpster](https://www.summerengine.com/asset-store/library-psx-industrial-pack-dumpster) | `786656f335c6067ace33a3e44ce7f6b65976bf2bb44f318b376731d5c8f0fee2` |

The example removes the FBX wrapper nodes and the offsets from the original pack layout. Each GLB has a grounded origin, metre units, its original triangle geometry, embedded PNGs and author metadata. The Dumpster retains its articulated lids.
