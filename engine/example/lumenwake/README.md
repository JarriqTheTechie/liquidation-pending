# Lumenwake

A seed keeper has picked up a signal from a dormant orbital conservatory. Explore three connected rooms, open the intake iris, and carry the signal to the Lens Crown.

| Action | Keyboard | Gamepad |
| --- | --- | --- |
| Move | A / D or left / right arrows | Left stick or D-pad |
| Jump, hold to jump higher | Space | A |
| Air Bloom, once per jump after reaching the arboretum | X while airborne | B while airborne |
| Operate a switch or enter a door | E | X |
| Pause | P | Y |
| Start a fresh run | R | Start |

Run `Launch.cmd` in the standalone Windows folder. To edit the game, open **Lumenwake-Studio-Project** in Studio.

In **Animation**, choose **courier** and select **land-walking** under **Transitions**. Clear **Wait for clip to finish** to let the keeper resume walking on the tick after touchdown. The same controller drives every room. **Apply to another project** lets you carry that edit across to the Orbital Deco keeper. Both editions store the controller in `controllers/seedkeeper.json`.

In any room, select **courier** and open **Clips**. Scrub **walk** to see eight ink-and-watercolor drawings in sequence. Turn on **Onion skin** to compare foot positions. The keeper uses 24 drawings across idle, walk, jump, fall, land, and Air Bloom. Each 192 × 256 frame appears in a 32 × 42 world-unit rectangle. The platforms use 64-pixel artwork on a 16-unit collision grid.

In **Lens Crown**, select **crown-mechanism** and open **Rigs**. Scrub the **open** clip to watch six hinged brass leaves uncover the painted glass. The **shutter-mechanism** in **Hanging Arboretum** uses the same rig at a smaller scale. In **Rules**, inspect the shutter switch, its six-second timer, and the focus plate to see which game events play each clip.

In **Game**, compare Lumenwake’s **Hand Painted** rendering profile with **Pixel Art** in the Bellhop project. In **Art**, select a target PNG to inspect its revisions and references. The editable project includes the generator prompts, source files, and the original Lumenwake artwork used as references for the remake. [Painted asset records](.studio/painted-sources.json)

The conservatory artwork, characters, and rooms were created for this concept. The eight visual references come from the official *MIO: Memories in Orbit* screenshot gallery for the game by Douze Dixièmes and Focus Entertainment. The editable project records the source URL, checksum, and Studio reference ID for each image. [Official gallery](https://store.steampowered.com/app/1672810/MIO_Memories_in_Orbit/) · [Reference records](.studio/reference-sources.json)
