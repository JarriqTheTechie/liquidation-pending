# FPS2 · Velvet Voltage

Clear six jackal-masked sentinels and reach the green backstage exit. The 28 × 32 meter nightclub connects the lobby, dance floor, VIP lounge, and backstage through two extraction routes. The game renders its architecture in 3D and uses illustrated camera-facing sprites for the sentinels and crystal caster.

![Velvet Voltage running at 1920 by 1080](preview.png)

## Play

Complete the repository's [SDL runtime setup](../../../README.md#run-the-window-demo) and [native collision build](../../../README.md#build-the-c-library-and-walk-through-the-room). From the repository root, run

```powershell
py -3.12 -m engine.example.fps2
```

The default window is **1920 × 1080**. On a 1080p display, use `py -3.12 -m engine.example.fps2 --fullscreen` to use all of the screen. Fullscreen follows the display resolution. The HUD scales with the window height.

An original [sixteen-bar synth track](assets/velvet-groove.wav) plays during the encounter. Add `--mute` for silent play.

| Action | Mouse and keyboard | Gamepad |
| --- | --- | --- |
| Enter or resume | Click or Space | South button |
| Move | WASD | Left stick |
| Aim horizontally | Mouse or left/right arrows | Right stick |
| Fire the caster | Click or hold left mouse, or Space | Tap or hold south button |
| Pause and release pointer | Esc | |
| Restart at the entrance | R | North button |

The first press dismisses the briefing. Release and press again to fire. Each sentinel takes two hits. When it raises both hands and forms a pink energy sphere, its aim is locked. Move sideways or break line of sight behind solid cover to avoid the incoming pulse. Each pulse costs 12 of your 100 health. After clearing security, follow the backstage signs to the green door.

## Engine additions used here

- `engine.run(window_size=(1920, 1080), fullscreen=False)` sets the starting window dimensions and supports desktop fullscreen. Existing callers default to 960 × 540.
- `Ray.box_distance(bounds, at=center)` in `engine.raycast` finds the first contact with an actor's hit box. `CollisionWorld.raycast` traces the same ray against level geometry to find cover.
- `Transform.visible` controls whether attached objects draw. Enemy hit flashes and projectiles use it to switch states.
- `Controls.focused` lets the encounter pause when the player switches windows.

The HUD uses anchored atlas images on a 1080p reference layout. The soundtrack loops on the music channel while the encounter is playing. Level construction uses the shared static mesh builder.

## Candidates for future engine work

| Candidate | What FPS2 built and why another game could use it |
| --- | --- |
| Camera-facing sprites (billboards) | Each sentinel turns an upright textured panel toward the camera and switches its image when charging or hurt. A billboard with selectable frames could also draw NPCs, pickups, and world markers. |
| Health and damage | Both players and enemies lose health, clamp at zero, and trigger feedback on a hit. A small health component could report damage and the first transition to zero. Each game would choose the damage amounts and what happens on defeat. |
| Projectile travel and impact | Each pulse advances by speed × elapsed time and checks the whole distance traveled that update. A projectile helper built on the existing ray queries could report the first impact even when a fast object crosses a target between frames. |
| Patrol and visibility checks | Sentinels reverse at their patrol limit or an obstruction, then use distance and line of sight to detect the player. A guard, civilian, or companion could reuse those checks with its own reaction to seeing someone. |
| Static level geometry and collision | The level uses the same dimensions to draw solid fixtures and produce their collision boxes, then groups surfaces by texture. Reusing this workflow would keep visible cover aligned with collision in other maps. |

## Art

The built-in image generator produced the [stage mural](assets/mural.png), [VIP skyline](assets/skyline.png), [sentinel](assets/sentinel.png), and [crystal caster](assets/caster.png). The example also uses original, procedurally generated [surface finishes](assets/club-finishes.png), [marquees](assets/club-marquees.png), and [HUD graphics](assets/hud.png). The room, fixtures, chandeliers, and energy crystals are meshes built in Python.

<details>
<summary>Image generation prompts</summary>

**mural.png**

Use case: stylized-concept. Asset type: a landscape 3:2 original nightclub wall mural for the 3D arcade game Velvet Voltage. Full-bleed flat artwork, absolutely no photo of a wall, frames, mockup, or text. A commanding Art Deco portrait of a female android cabaret diva with a chrome mask, violet feathers, angular black bob, glamorous gold crown, crimson lipstick, silver and purple metallic face lit pink, angular gold lightning halo and architectural fan rays, stylized magenta panthers on either side. Bold screen-printed illustration, 1930s precision meets flamboyant early-2010s neon urban arcade swagger. Dominant aubergine black and plum with luminous gold, warm cream and fuchsia ink. Huge single central face, strong readable silhouettes that hold up at a distance, visibly handcrafted ink and halftone accents. No logos.

**sentinel.png**

Use case: stylized-concept. Game asset, real transparent alpha backdrop. Isolated single full-body original arcade enemy: a flamboyant hostile casino-security android facing the player, in cropped raspberry-magenta double breasted tux jacket with huge structured shoulders, two chrome robotic gauntlets, gold art deco trim, black trousers, mirrored smooth gold jackal mask with glowing rose eyes and upright ears. Fashionably villainous and imposing. Wide balanced standing stance, arms slightly out, fists forward carrying luminous pink pulse cores in palms, no weapon. Stylized 3D rendered game character with bold graphic ink edges, deep violet midtones with gold rim light, glossy premium materials. Front elevation, head to both boots in full view, character fills almost all of the tall composition with tiny transparent margins, no scenery, floor, captions, vignette, or shadow beneath. A clean silhouette compositable directly onto a 3D nightclub floor.

**caster.png**

Use case: stylized-concept. Asset type: a finished first-person arcade game viewmodel sprite on fully transparent background. An exaggerated futuristic handheld energy projector, high-contrast plum enamel, gold brass deco inlay, exposed glowing lavender crystals, ivory lacquer armored ridges, hot fuchsia coils, clearly invented sci-fi toy styling. One gloved hand holding the grip, cropped wrist enters bottom right corner. View from the player behind the device, broad back of receiver lower right, muzzle projects diagonally toward upper left in perspective; empty transparent space on the left. Three-quarter rear view, gun pointed away from viewer, visible top and side, crisp illustrated 3D comic render. Item fills bounding box. No background, labels, text, realistic firearm parts, extra hands, or glow cast beyond silhouette. Legible as a bold ornate sci-fi player weapon in a flamboyant neon gangster nightclub arcade game.

**skyline.png**

Use case: stylized-concept. A 3:2 landscape exterior vista texture for the VIP windows of a 3D arcade nightclub. All-over image of a decadent fictional midwestern metropolis at night seen from a mid-rise VIP lounge, strongly graphic 2010s comic-book game aesthetics. A huge amber moon partially hidden by art deco towers, layer upon layer of skyline descending to a wet avenue, purple neon on blackened stone, pink glowing signage, one tall cream clock tower, occasional cyan windows; deep navy atmosphere. Sophisticated 2D painted illustration, spectral haze and gorgeous art deco silhouette composition, black linework and screen-print texture, mid-distance legibility. Exterior only, fill entire canvas, no window frame, buildings viewed straight ahead at horizon, no characters, no captions, text, brands or real-world landmarks.

**[sentinel-charge.png](assets/sentinel-charge.png)**

Use case: identity-preserve. Game animation frame for the reference jackal-masked security android. Keep the identical character, tall straight-on framing, scale, foot placement, rendered comic style, raspberry tuxedo, brass mask, and boots. Change only the attack pose: both chrome hands are now raised forward and held in front of the chest, palms facing the viewer and forming a conspicuous white-hot pink electric sphere between them, ready to release a pulse. Bright rim light on the mask and forearms. Full body from ear tips to both soles, centered and with narrow margins. Clean true transparent alpha behind the entire isolated character, including the gap between the legs. No floor, shadow, background, typography, or borders.

</details>
