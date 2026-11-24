# FPS Example · Bay 01

Clear eight targets across five marked stations in a single indoor practice bay. Each hit moves the target to the next station in the sequence. A miss costs one shot, so a perfect run takes eight. The drill uses horizontal aim, with every target face at eye height.

From the repository root, after the [engine runtime setup](../../../README.md#run-the-window-demo), run

```powershell
py -3.12 -m engine.example.fps_example
```

| Action | Keyboard and mouse | Gamepad |
| --- | --- | --- |
| Walk and strafe | W, A, S, D | Left stick |
| Turn | Click to capture the mouse, then move it horizontally, or use the left and right arrows | Right stick |
| Fire | Left click while captured, or Space | South button |
| Restart | R | North button |
| Release the mouse | Esc | |

The crosshair gives immediate hit or miss feedback. The readout tracks progress and shows accuracy at the end of the run. Close the window to exit.

The crosshair and readouts use screen-space atlas images. The fixtures use the engine mesh builder.

## Features that could move into the engine

| Built in this example | Possible engine feature |
| --- | --- |
| The player moves relative to camera yaw, normalizes diagonal input, and slides along the limits of the room and firing rail. | A configurable first-person movement controller with pluggable collision handling. |
| Each shot intersects the camera centerline with the target face and checks the impact against the scoring disc. | A camera aim-ray helper and reusable ray intersection queries. |
| The blaster follows the camera with a grip offset and a brief recoil motion. Its mesh is scaled down to fit between the camera and nearby walls. | Camera attachments with local scale and an optional first-person rendering layer. |

The target sequence, scoring, models, and textures belong to this example.
