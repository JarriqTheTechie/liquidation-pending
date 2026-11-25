# Stormbell character workshop

The courier carries a lacquered sheath at her hip and wears a swallow and bell embroidered across her traveling coat. The sentinel wears a wide shrine hat, the warden carries a spear, and the guardian wears a sculpted paired-horn helmet with a gilded mask. The guardian's mantle lifts and unfolds during the phase change.

[View the three-angle character and movement study](cast_study.jpg). The study uses the shipped GLB meshes, skin weights and clip poses under neutral inspection lighting.

| Character | Triangles | Draws | Crown height in bind pose |
| --- | ---: | ---: | ---: |
| Courier | 31,250 | 4 | 1.83 m |
| Sentinel | 27,600 | 4 | 1.90 m |
| Warden | 25,724 | 4 | 2.09 m |
| Guardian | 33,184 | 5 | 2.81 m |

Crown height includes hair, hats and horns. All four files place the ground at the local origin, face positive Z in the engine, and contain 26 joints and 20 clips. Each weapon is fitted to `Hand.R`. The `BladeBase` and `BladeTip` nodes follow its cutting surface. `BackSocket`, `Mantle.L`, `Mantle.R`, `Tail`, `TailTip`, `Sash.L` and `Sash.R` support attachments or secondary motion. The six standalone equipment meshes use the same geometry as the fitted pieces or story prop.

## Rebuilding

Run the following from the repository root with Pillow installed.

```sh
python -m engine.example.stormbell.source_assets.cast_export
```

Pass `courier`, `sentinel`, `warden`, `guardian` or `props` to limit the rebuild. The exporter writes self-contained files into the example's `assets/models/actors` and `assets/models/props`. Four painted material sets cover the courier's face, guardian's mask, patterned traveling cloth and lacquered plates. The traveling cloth combines the indigo brocade and the illustrated ivory coat panel in a single texture. [Paint masters and original prompts](cast_paint/PROMPTS.md)

The geometry profiles, fitted clothing and equipment live in `cast_costume.py` and `cast_props.py`. Their common loft, ribbon, path and skin-weight operations live in `cast_mesh.py`. To change an attack, edit the choreography in `cast_motion.py` and align its contact timing with the move in `../duel_moves.py`. Regenerate the combat blade paths after changing a weapon's length, the skeleton, contact windows or animation transforms.
