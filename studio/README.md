# Studio workspace conventions

Open or create a game in Projects. Every starter opens in Scene inside the standard Windows window. Use the Windows title bar to move, snap, minimize, maximize, or close Studio.

Choose **Projects > New > Empty 2D project** to start with one empty scene. Name the project, choose an art profile, and select the parent folder. To add a controllable actor, import your artwork, place it in the scene, and set **Inspector > Movement controller** to **Top-down** or **Platformer** with **Driven by** set to **Player**.

The Scene Tree sits above Project Assets on the left, with the Inspector on the right. Open **Animation** for a full-height workbench. Choose **Clips & Poses** to edit an actor, **Controller** to connect states and order transitions, or **Simulate** to test playback and inputs. **Return to Scene** brings back the viewport. Other tasks open below the viewport with a resizable divider.

Use the pop-out arrow in a panel header to open a movable Windows window, or drag the header outside Studio. You can move Animation or just its preview onto a second monitor and continue working on the scene, HUD or shaders in the main window. Click **Dock back** or close the floating window to return the panel. Studio remembers its last position. Choose **Project > Reset layout** to bring all panels back. At smaller window sizes, use **Tree & Assets** and **Inspector** to open the side drawers.

| Task | Where to start |
| --- | --- |
| Design an on-screen display | Click **HUD** beside **Shaders** in Project Assets. **Add element** places artwork, text, or a supported live counter. Drag it on the preview and use the Inspector fields to set its size and screen anchor. In a room with player health, **Customize player health** edits the existing readout. **Preview camera in viewport** shows the layout over the game. |
| Move, rename, or copy scene objects | **Scene**. Pick the item in the tree or on the canvas. Press **F2** to give it a name, such as **Bike Rack**. Rules and scripts keep using its original ID. To copy the selection, press **Ctrl+C**, then **Ctrl+V** for each copy. **Ctrl+D** duplicates it immediately. |
| Lay out a continuous map, edit districts, or place an instance | **Scene**. Choose a district, route, prefab, or instance in the Scene Tree and edit it in the Inspector. |
| Bring in art, place it, or revise its source | **Assets**. Import saves a project asset. Place creates an instance. Edit source opens the shared artwork. The Project Assets dock supports dragging artwork directly to the viewport. |
| Change a sprite, import drawn frames, or edit a rig | **Animation**. Select an actor and clip, or choose **Edit animation** from the Scene Inspector. Click a numbered frame to preview it. Clip FPS adjusts the playback speed while preserving relative frame timings. Import individual PNG frames in filename order, or enter the cell width and height to import a sprite sheet in row order. |
| Change behavior | **Gameplay**. Use Mechanics for reusable behavior, Rules for triggers and actions, and Settings for project values. |
| Fade a building when the player walks behind it | In **Scene**, select the building’s trigger shape and open **Inspector → Events**. Add **Player enters trigger → Fade to opacity** at 70% over 0.2 seconds with **Draw above player while faded** checked. Add **Player exits trigger → Fade to opacity** at 100% over 0.2 seconds. Use **Delete event** to remove a selected event and **Undo** to restore it. |
| Run and check a game | **Playtest**. Check the run target before pressing Play. Use Scenarios, Live Trace, and Issues to investigate behavior. |
| Combine game types | **Game scenes**. Add a continuous world, side-view room, or arena. Pick the starting scene and connect destinations with travel portals. **Edit scene** opens the selected scene in the same viewport. |
| Reuse an enemy or prop | In the Scene Tree, select the parent and **Save branch as reusable scene**. Place the saved scene from Project Assets. **Edit source** updates its placements. **Instance overrides** changes one placement. Use **Game scenes → Shared scene sources** to use the branch in other parts of a mixed game. |
| Apply or remove a camera effect | Open **Project Assets → Shaders**. Under **Room effects**, choose **Add effect** to assign a saved material, or **Remove** beside an applied effect. Choose **Save project** to keep the room changes. |
| Create or edit a shader | Select a material in **Material library**, or choose **New material**. Adjust its parameters or choose a preset. Open **Shader source** to edit HLSL. Use **Preview shader** and **Compile & save** to finish. |
| Check the rendered result | In **Shaders** or **Rendering**, choose **Preview camera in viewport**. Use **Compare with editor** to see the difference or **Return to editing** to resume working on the scene. |

Use **Player** for the controlled actor and **Spawn** for its starting location. Asset files can be shared by several instances. Change the instance in Scene when the edit applies to that placement. Change the source in Assets when the edit applies to the shared artwork.

Use a short verb for actions. Advanced controls belong next to the relevant task in named, collapsible sections. Keep the active selection when linking from a rule, asset, animation, or playtest issue. Keep navigation history independent of editing Undo.

AI actions belong beside the task they assist and in the command finder. A draft keeps its target and opens in the existing review flow. Save and apply remain explicit actions.

These conventions draw from Godot’s [2D workspace](https://docs.godotengine.org/en/stable/tutorials/2d/introduction_to_2d.html), [project organization](https://docs.godotengine.org/en/stable/tutorials/best_practices/project_organization.html), [scene organization](https://docs.godotengine.org/en/stable/tutorials/best_practices/scene_organization.html), [sprite animation](https://docs.godotengine.org/en/stable/tutorials/2d/2d_sprite_animation.html), and [debugging tools](https://docs.godotengine.org/en/stable/tutorials/scripting/debug/overview_of_debugging_tools.html).
