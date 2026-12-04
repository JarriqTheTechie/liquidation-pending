# Studio workspace conventions

Open or create a game in Projects. Every starter opens in Scene inside the standard Windows window. Use the Windows title bar to move, snap, minimize, maximize, or close Studio.

The Scene Tree sits above Project Assets on the left. The active room, arena, or world stays in the central viewport. The Inspector on the right names the selected instance or record. Assets, Animation, Gameplay, and Playtest open below the viewport. Drag the divider, or focus it and use the arrow keys, to resize the task. Click Scene to collapse it. At smaller window sizes, use Tree & Assets and Inspector to open the side drawers.

| Task | Where to start |
| --- | --- |
| Lay out a room, move the spawn, or clone an object | **Scene**. Pick the item in the tree or on the canvas and edit its properties in the Inspector. |
| Lay out a continuous map, edit districts, or place an instance | **Scene**. Choose a district, route, prefab, or instance in the Scene Tree and edit it in the Inspector. |
| Bring in art, place it, or revise its source | **Assets**. Import saves a project asset. Place creates an instance. Edit source opens the shared artwork. The Project Assets dock supports dragging artwork directly to the viewport. |
| Change a sprite, import drawn frames, or edit a rig | **Animation**. Select an actor and clip, or choose **Edit animation** from the Scene Inspector. Click a numbered frame to preview it. Clip FPS adjusts the playback speed while preserving relative frame timings. Import individual PNG frames in filename order, or enter the cell width and height to import a sprite sheet in row order. |
| Change behavior | **Gameplay**. Use Mechanics for reusable behavior, Rules for triggers and actions, and Settings for project values. |
| Run and check a game | **Playtest**. Check the run target before pressing Play. Use Scenarios, Live Trace, and Issues to investigate behavior. |
| Combine game types | **Game scenes**. Add a continuous world, side-view room, or arena. Pick the starting scene and connect destinations with travel portals. **Edit scene** opens the selected scene in the same viewport. |
| Reuse an enemy or prop | In the Scene Tree, select the parent and **Save branch as reusable scene**. Place the saved scene from Project Assets. **Edit source** updates its placements. **Instance overrides** changes one placement. Use **Game scenes → Shared scene sources** to use the branch in other parts of a mixed game. |
| Apply a shader | **Project Assets → Shaders**. Choose a preset or write an HLSL fragment, then **Preview shader** and **Compile & save**. Assign the material to artwork or add it to a camera. Choose **After HUD** when the effect should include interface graphics. |
| Check the rendered result | In **Shaders** or **Rendering**, set the preview time and choose **Preview camera in viewport**. **Return to editing** restores the interactive scene. |

Use **Player** for the controlled actor and **Spawn** for its starting location. Asset files can be shared by several instances. Change the instance in Scene when the edit applies to that placement. Change the source in Assets when the edit applies to the shared artwork.

Use a short verb for actions. Advanced controls belong next to the relevant task in named, collapsible sections. Keep the active selection when linking from a rule, asset, animation, or playtest issue. Keep navigation history independent of editing Undo.

AI actions belong beside the task they assist and in the command finder. A draft keeps its target and opens in the existing review flow. Save and apply remain explicit actions.

These conventions draw from Godot’s [2D workspace](https://docs.godotengine.org/en/stable/tutorials/2d/introduction_to_2d.html), [project organization](https://docs.godotengine.org/en/stable/tutorials/best_practices/project_organization.html), [scene organization](https://docs.godotengine.org/en/stable/tutorials/best_practices/scene_organization.html), [sprite animation](https://docs.godotengine.org/en/stable/tutorials/2d/2d_sprite_animation.html), and [debugging tools](https://docs.godotengine.org/en/stable/tutorials/scripting/debug/overview_of_debugging_tools.html).
