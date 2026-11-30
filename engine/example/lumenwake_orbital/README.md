# Lumenwake: Orbital Deco

Three halls aboard an orbital conservatory are waiting for their keeper. Recover five lumen seeds, learn Air Bloom in the Hanging Arboretum, then operate the sun dial in the Lens Crown.

| Action | Keyboard | Gamepad |
| --- | --- | --- |
| Move | A / D or left / right | Left stick or D-pad |
| Jump, hold to jump higher | Space | A |
| Air Bloom after learning it | X while airborne | B while airborne |
| Enter a door or operate a switch | E | X |
| Pause | P | Y |
| Restart | R | Start |

Run **Launch.cmd** in the Windows game folder. In Studio, open **Lumenwake: Orbital Deco** from **Editable showcases**. The painted edition has its own save.

Select **courier** in any room and open **Rigs**. Scrub **walk** to inspect the brass knee hinges, segmented scarf, and hood. In **Art**, open `art/keeper-hood.svg` and select **hood-shell** to recolor the enamel. The intake turbine, arboretum glass fans and crown sun dial use original SVG sources. The iris in the crown and the pollen shutter in the arboretum share `rigs/observatory-iris.json`.

The vector and watercolor editions share movement, collisions, progression, sound and scenarios. Each exported project contains its own copy of these game files and can be edited and exported independently.

In **Animation**, choose **courier** to see how ground contact, speed and Air Bloom select the rig's poses. Open **Transitions** and select **land-walking** to change when the keeper leaves its landing pose. Use **Apply to another project** to send the saved controller to the painted edition. Both editions use `controllers/seedkeeper.json`.
