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
