# Liquidation Studio — Novice-First Reimagination Assessment

> **Scope:** Assessment only (no code or UI changes made).  
> **Perspective:** A complete novice game developer/designer—creative, motivated, with a clear picture of the game they want to make, but with **no prior engine/HLSL/frame-data/bitmask/TDD/JSON background**.  
> **Evaluation Rubric (applied to every surface, setting, and workflow):**
> 1. **Q1 — Comprehension:** Would a novice game developer/designer understand this?
> 2. **Q2 — Simplicity:** Does this workflow or function express itself in the simplest way possible?
> 3. **Q3 — Intuitiveness:** Is this intuitive?
> 4. **Q4 — Cognitive Progression:** Does this model normal cognitive progression?
> 5. **Q5 — Goal Speed:** Does this UI quickly accomplish the dev/designer's goal?
> 6. **Cross-Process Cohesion:** Are related creative steps connected smoothly, or siloed across disconnected panels?

---

## 1. Executive Diagnosis: The Core Root Cause

Liquidation Studio already has **serious engine power**, a **calm, handsome visual design**, and several **genuinely strong novice safeguards** (reference-checked deletion, undoable AI proposals, live gamepad visualizers, drag-and-drop HUD layout, onion-skinned sprite preview, one-click auto-saving Playtest).

Yet from a novice's seat, the Studio feels far harder than it needs to be because of **one root architectural flaw**:

> **Novice game developers think in creative goals and game objects** (*"make my hero"*, *"frame this room"*, *"make this NPC talk and open a gate"*).  
> **Liquidation Studio's UI is partitioned around internal engine files and subsystems** (`game.json`, `world2d`, `story.json`, `rules.json`, `rendering`, `tilesets`, `materials`, `rigs`, `controllers`).

This produces four systemic symptoms across the entire application:
1. **Severe Cross-Process Siloing:** Finishing one simple creative task regularly forces a novice to bounce across **4 to 7 disconnected workspaces, drawers, and hidden dock buttons**.
2. **Terminology Collisions & Label Drift:** Identical words mean wildly different things (**6 meanings of "Scene"**, **3 meanings of "Controller"**—with a skeleton/rig icon on Gamepads!—**3 meanings of "Assets"**, **3 meanings of "Action"**), while top tabs (`Scene`, `Assets`), the gear menu (`Room tools`, `Art`), notifications (`Build → Assets`), and Command Finder disagree on what sections are called.
3. **Engine Internals & Raw Syntax Leaking Into Forms:** Novices are confronted with raw collision bitmask integers (`layer: 1, mask: 6`), HLSL shader code and unnamed `X/Y/Z/W` boxes, raw `JSON.stringify` diffs, semicolon-delimited waypoint mini-languages (`0,0,.5,2/3;112,0,.5,1`), unexplained 64-Hz `ticks`, `Literal true = Literal true` rule conditions, and raw SVG `d` path strings.
4. **Blind Numeric Editing Where Visual Manipulation Is Expected:** Cropping PNGs, placing/aiming 2D lights and shadow walls, posing rig bones, drawing walkable navigation polygons, capturing tile stamps, positioning combat hitboxes, and setting cutscene walk destinations all require **typing coordinates blindly** instead of dragging on the canvas.

---

## 2. Master 5-Question Scorecard

| Studio Area | Q1 Understand? | Q2 Simplest? | Q3 Intuitive? | Q4 Cognitive Progression? | Q5 Fast Goal? | Siloing Severity |
|---|---|---|---|---|---|---|
| **Onboarding & New Project** | Low | Low | Low | Partial | Partial | High (`Empty 2D` top-down trap) |
| **Top Navigation & Layout** | Low | Low | Low–Med | Partial | Mixed | Critical (dual inspectors, hidden tools) |
| **Hollowmere Tutorials** | Mixed | Low | Low | High (arc) / Low (UX) | Low | High (replaces Scene Tree!) |
| **Room Building & Canvas** | Low–Med | Low | Medium | Low (4 object models) | Medium | Critical (6 `Build` sub-tabs) |
| **Camera, Movement & Physics** | Low | Low | Low | Very Low | Low | Critical (split across 5+ places) |
| **Tiles, Polygons & Nav Regions** | Very Low | Very Low | Very Low | Very Low | Very Low | High (numeric-only sub-editors) |
| **Art & Batch Generation** | Low–Med | Low | Low–Med | Low | Medium | High (sheet grid lost on handoff) |
| **Animation, Rigs & Timelines** | Low | Low | Low | Low | Low–Med | Critical (4 disjoint anim systems) |
| **HUD Editor** | Med–High | Med–High | Med–High | Medium | High *(once found)* | High (buried in `Project Assets`) |
| **2D Rendering & Shaders** | Very Low | Very Low | Very Low | Low | Very Low | Critical (buried in `Project Assets`) |
| **Story (Dialogue & Sequences)** | Low–Med | Low–Med | Medium | Low–Med | Low–Med | Critical (6-tab NPC workflow) |
| **Combat & Weapons** | Low *(moves)* / High *(weapons)* | Low / High | Medium / High | Low / High | Low–Med / High | High (Anim ↔ Combat ↔ Arena) |
| **Mechanics & Rules** | Med *(mechanics)* / Low *(rules)* | Low | Low–Med | Low–Med | Med / Low | High (flags vs bool variables) |
| **Playtest, Scenarios & Debug** | Low *(scenarios)* / High *(Play)* | Low | Mixed | Low–Med | High *(Play)* / Low *(Debug)* | High (5 separate check/debug tools) |
| **Continuous Adventure Editor** | Low–Med | Low | Low–Med | Low | Medium | High (domain-hardcoded HUD, raw JSON) |

---

## 3. The 12 Biggest Cross-Process Silos (Related Work Split Unintuitively)

These are the exact places where a novice's single mental task shatters across disconnected parts of the Studio.

### Silo 1: One Selected Sprite / Character Lives in 6 Disconnected Places
When a novice clicks a sprite in the Scene Viewport and asks *"How do I make this look and behave the way I want?"*, its properties are scattered across **6 silos**:

| What the Novice Wants to Change | Where Studio Forces Them to Go | Evidence |
|---|---|---|
| Position, size, rotation, draw order, movement override | Right Dock → **Scene Inspector** | `SceneProperties.tsx:119-165` |
| **Material / Shader** (outline, hit flash, tint) | Left Dock (`Project Assets`) → bottom **`Shaders`** → compile material → **`Assign to sprite`** | `EditorLayout.tsx:260`, `ShaderMaterials.tsx:318` |
| **Normal map** (2D lighting depth) | Left Dock (`Project Assets`) → bottom **`Rendering`** → **`Selected sprite normal map`** *(vanishes when deselected)* | `RenderEnvironmentPanel.tsx:11` |
| **Canvas layer** (parallax / foreground / background) | Left Dock (`Project Assets`) → **`Rendering`** → dropdown **`Canvas layer`** → **`Selected object's canvas`** | `Rendering2DPanel.tsx:109` |
| **Image sharpness (`Texture sampling`)**, Pivot X/Y, Flip X/Y | **`Build → Scenery`** (`ClipsPanel`) OR **`Animation → Clips & Poses`** | `Inspectors.tsx:844-865`, `RigPanel.tsx:576` |
| **Collision shape / character body** | Right Dock → collapsed **`Collision`** disclosure → `Add collider` / `Edit character body` | `main.tsx:2416-2437` |

*Why this fails:* Everything that belongs to **one object** should be reachable directly from **that object's Inspector**.

---

### Silo 2: Framing a Room (Size + Camera + Art Scale + Lighting + Parallax) — 6 Locations & Two Parallel Systems
To answer *"Why does my room look zoomed-in, dark, or the wrong scale?"*, a novice has to stitch together **6 separate views**:
1. **Room dimensions (`Width × Height`):** Only editable when *creating* a room (`main.tsx:3171-3185`). Afterward, `Room inspector` (`main.tsx:2694`) shows **read-only text** (`Room size W × H`) with no resize controls—even though `mechanics.ts:159` tells users *"Set the room's width and height in Scene."*
2. **Global camera framing (`Camera view height`, `Camera follow`, `Camera bounds`):** Buried under **`Gameplay → Settings → Camera`** (`MovementPanel.tsx:40-88`)—inside *Gameplay*, completely away from the visual `Scene` viewport.
3. **Per-room camera, shot zones, weather, story lighting & parallax (`Camera mode`, `Zoom`, `Follow view height`, `Rain`, `Parallax X/Y`):** Inside **`Room tools → Scene settings`** (`StoryRoom.tsx:35-155`).
4. **Viewport camera selection:** Clicking the blue Camera outline in `Scene` (`SceneProperties.tsx:321-330`) lets you edit `Zoom` and `View height`, **omitting `Camera mode`** (Fixed vs Follow), forcing another hop to `Scene settings`.
5. **2D Rendering layers, dynamic lights, shadow occluders & particles:** Hidden behind **`Project Assets → Rendering`** (`Rendering2DPanel.tsx`). Story rooms therefore have **two completely separate lighting and parallax systems** (`Scene settings` vs `Rendering`) with zero explanation of how they interact!
6. **Art profile & placement scale:** `Art profile` (which silently applies a `1/4` scale multiplier for `hand-painted` in `main.tsx:890`) lives in **`Gameplay → Settings → Project`**.

---

### Silo 3: Turning Art into a Playable, Animated Character — 7-Step Obstacle Course
1. **Generate a sprite sheet** in `Assets` (`Art.tsx:672`) with `Atlas layout: "16 × 16 px cells, four columns"`.
2. Click `Use in game` → **the grid layout metadata is thrown away.** There is no *"Slice into clips"* or *"Create animated sprite"* handoff.
3. Place the uncut sprite sheet in `Scene`.
4. Click `Edit animation` → **the Scene viewport disappears** (`EditorLayout.tsx:129`); manually re-enter frame regions in `Clips & Poses`. *(Or to make a cutout rig, discover `"Place a rig"` hidden as the final `<option>` of the `Actor` dropdown at `main.tsx:2523`!)*
5. Switch to `Animation → Controller` → manually create a state for every clip you just made (and if you later rename a clip in `ClipWorkbench.tsx:62-64`, Studio **blocks the rename** instead of updating the controller!).
6. Return to `Scene` → open `Collision` → configure character collider (or wrestle with raw `layer`/`mask` bitmasks).
7. Jump to **`Gameplay → Settings → Movement`** to tune run/jump/gravity — AND in story starters, also remember to visit **`Build → Scene settings`** to tick **`Allow jumping in this room`** (`StoryRoom.tsx:101`, which **defaults to `false`**!).

---

### Silo 4: Creating an Interactive NPC Who Talks, Sets a Quest Flag & Unlocks a Door — 6 Locations + 1 Secret Link
1. **`Scene`:** Place the NPC artwork + place a `Door` and destination `Arrival`.
2. **`Gameplay → Conversations` (`StoryConversations.tsx`):** Write dialogue nodes and choices. *(Limitation: choices can only **check** flags—they cannot **set** a flag!)*
3. **`Gameplay → Sequences` (`StorySequences.tsx`):** Chain dialogue + camera/light/battle cues. *(Limitation: sequences cannot set flags or unlock doors, and have no Preview button!)*
4. **`Build → Scene settings` (`StoryRoom.tsx:156`):** Attach an Interaction hotspot to the NPC—**not** editable on the NPC itself in the right-hand Inspector, and selecting a `Conversation` silently wipes `Sequence` (and vice versa).
5. **`Gameplay → Rules → State → Variables` (`RuleLibrary.tsx:226`):** Create a variable **and know the secret rule** that Story/Combat `"Flags"` are actually `bool` Rules variables (`main.tsx:1884`)—while `New variable` defaults to `int`, so newly created variables silently fail to appear in Story flag dropdowns!
6. **`Gameplay → Rules → Event sheet` (`RulesWorkspace.tsx`):** Create a rule listening to `cutscene.finished` or conversation choice → set flag → `door.unlock`.

---

### Silo 5: Authoring a Combat Attack & Boss Encounter — 5 Locations + Two Time Units
1. **`Assets`:** Create sprite/rig art.
2. **`Animation → Clips & Poses`:** Draw/slice attack frames. *(Once wired to a combat timeline, editing the clip is locked out: `"This clip drives a combat timeline. Duplicate it to change the frame sequence."` at `Inspectors.tsx:984`.)*
3. **`Gameplay → Combat` (`StoryCombat.tsx`, `CombatTimeline.tsx`):** Tune `Wind-up / Active / Recovery` in **seconds** — OR open `Drawn move timeline`, where the phase name silently changes from **`Wind-up`** to **`Startup`** and units switch to unexplained **64-Hz `ticks`**! Meanwhile, exploration enemies can *also* be added via **`Gameplay → Mechanics`**, creating two unrelated combat systems.
4. **`Scene` (`Build → Objects`):** Manually place an `Arrival` marker to act as the rival's spawn point (if forgotten, `Playtest fight` silently disables).
5. **`Playtest → Run`:** Pick the encounter or match preset to test. *(Bonus inconsistency: the handy `"Back to combat move"` / `"Train this move"` banner in `Animation` at `main.tsx:2525` ONLY appears if you entered Animation from Combat, never if you opened Animation directly.)*

---

### Silo 6: Painting Tiles vs. Setting Tile Collision — Dual Competing Inspectors
- Select a tile layer in `Scene` → right-hand **Scene Inspector** lets you pick swatches and paint (`main.tsx:2386-2398`), **but cannot set tile solidity (`Solid` / `One-way top`), collision shapes, stamps, or terrain connections**.
- Clicking `Edit TileSet` slides up a **second `Tile inspector` in the bottom `Room tools` drawer** (`Inspectors.tsx:48-175`), duplicating the tile palette while shifting controls to the bottom of the screen.

---

### Silo 7: Building a HUD Tied to Gameplay & Post-Processing — 4 Locations
1. Place collectible / mechanic in `Scene` or `Gameplay → Mechanics`.
2. Create variable + increment rule in `Gameplay → Rules`.
3. **Leave Gameplay entirely** and find the tiny **`HUD`** button at the bottom of the **`Project Assets` file browser** (`EditorLayout.tsx:260`) to add a counter.
4. To control whether a screen shader applies **`Before HUD`** or **`After HUD`**, leave `HUD` and open **`Project Assets → Shaders`** (`ShaderMaterials.tsx:34`). Meanwhile, **`Rendering`** lists `HUD graphic` inside its object dropdown, which unexpectedly teleports you out of Rendering into HUD (`Rendering2DPanel.tsx:90-94`).

---

### Silo 8: Animating a Shader Effect & Previewing It — 4 Locations
1. Open **`Project Assets → Shaders`** → create & compile a material with unnamed **`X, Y, Z, W`** floats → `Assign to sprite`.
2. Leave `Shaders` → open **`Animation`** → scroll down to the collapsed **`Scene property timeline`** (`PropertyTimeline.tsx:17`) → guess whether your shader value is **`parameter.0`, `parameter.1`, `parameter.2`, or `parameter.3`** (it never reads uniform names, has no playhead/preview, and hides all other animated tracks!).
3. Leave `Animation` → open **`Rendering` or `Shaders`** → click **`Preview camera in viewport`** at a single typed `Preview time (s)`.

---

### Silo 9: Input & Gamepad Controls — 3 Disconnected Locations
1. Keyboard/mouse/gamepad action mappings: **`Gameplay → Settings → Controls`** (`MechanicBindings.tsx`).
2. Physical gamepad tester, Xbox/PlayStation/Nintendo button icons, Player 1/2 assignment: **`Project name dropdown → Controllers`** (`ControllerSettings.tsx`), which uses a **skeleton/rig icon** (`WorkflowShell.tsx:249`)!
3. Enabling/disabling Sprint & Dodge keys: collapsed **`Sprint and dodge`** inside **`Gameplay → Settings → Movement`** (`MovementPanel.tsx:25-37`, where `Dodge speed = 0` silently disables dodge).

---

### Silo 10: Checking, Debugging & Shipping a Game — 6 Disconnected Entry Points
1. `Project actions → Validate project` (status-bar toast only).
2. `Playtest → Run → Run checks` (`DraftChecks.tsx` — structured checklist with jump links).
3. `Playtest → Issues` (rule problems with raw JSON paths `rules[0].then[0]`).
4. `Playtest → Scenarios` (headless JSON unit tests).
5. `Playtest → Live Trace` (split into `Rules` vs `Animation` traces) + `Scene Inspector → Collision → Play with contact overlay`.
6. `Project actions → Export Windows game` (fires immediately with no pre-export checklist dialog and no "Open exported folder" button).

---

### Silo 11: Cutscenes & Trigger Zones Are Disconnected (No `sequence.play` in Rules)
- Cutscene building blocks live in **5 places**: shots/lights/weather in `Build → Scene settings`, clips in `Animation`, dialogue in `Conversations`, fights in `Combat`, and choreography in `Sequences` (which has no room preview and blind `Destination X/Y` numbers).
- **Dead-end trigger silo:** Sequences can ONLY be started from **`Build → Scene settings → NPCs and inspections`** (`StoryRoom.tsx:171`). Because `Rules` (`ruleData.ts:295-325`) has **no `sequence.play` action**, a novice who places a room trigger `zone` and opens `SceneEvents` **cannot trigger their cutscene when the player enters the room**.

---

### Silo 12: Shooting Rooms & Applied Mechanics Scatter Across 4 Panels Each
- **Shooting rooms:** Weapons live in `Gameplay → Combat → Weapons` (`StoryWeapons.tsx`), while **Targets & Ammo pickups** live inside `Build → Scene settings → Targets and pickups` (`RoomPaths.tsx:100-145`) rather than `Combat` or `Objects`, custom art binds via `Build → Scenery`, and reactions live in `Rules`.
- **Applied mechanics:** Applying one mechanic from `Gameplay → Mechanics` scatters artifacts across **4 places** (`Scene/Objects`, `Rules → Event sheet`, `Rules → State → Hooks`, and `Settings → Controls`) with **no unified "Inspect or remove applied mechanic"** view afterward.

---

## 4. Terminology Collisions & Jargon Audit

### 4.1 Critical Naming Collisions

| Overloaded Word | Conflicting Meanings in Current UI | Recommended Resolution |
|---|---|---|
| **"Scene"** *(6 meanings!)* | 1. Top-bar tab (`Scene`)<br>2. Left dock (`Scene tree`)<br>3. Multi-project catalog (`Game scenes`)<br>4. Story room tab (`Scene settings`)<br>5. Prefab branch (`Reusable scene`)<br>6. Tab inside `Room tools` that closes `Room tools` | Use **`Room`** (or **`Level`**) for playable spaces, **`Room Settings`** for camera/weather/lighting, **`Prefab`** (or **`Blueprint`**) for reusable branches, and **`Multi-Game Links`** (advanced) for `SceneCatalog`. |
| **"Controller"** *(3 meanings!)* | 1. **`Controllers`** in Project menu = USB/BT Gamepads *(uses **`rig` icon**!)*<br>2. **`Animation controller`** = Animation state machine<br>3. **`Movement controller`** = Per-entity top-down/platformer physics | Rename to **`Gamepads & Input`** *(gamepad icon)*, **`Animation Rules`** (or **`State Machine`**), and **`Movement Behavior`**. |
| **"Assets" / "Art"** *(3+ names)* | Top bar says **`Assets`** (but opens AI batch queue!), left dock says **`Project Assets`** (hosts `Shaders`, `HUD`, `Rendering`), gear menu says **`Art`**, notifications say **`Build → Assets`**, Adventure says **`Art / Adjust`**. | Top bar: **`Art`** (opens art studio & library); Left dock: **`Files & Sprites`**; move `HUD`, `Lighting`, and `Effects` out of the file dock entirely. |
| **"Build" / "Room tools"** | Top bar renamed `Build` → `Scene`, yet gear menu (`Studio tools`), Command Finder (`Build · Tiles`), and toasts still say `Build`, `Room tools`, `Gameplay tools`, `Playtest tools`. | Eliminate stale `"Build"` and `"* tools"` labels everywhere; replace the redundant gear `Tools` drawer with true **Project Settings**. |
| **"Action"** *(3 meanings)* | 1. Rule `Then` effect (`Action type`)<br>2. Python hook (`Hook kind: action`)<br>3. Keybind (`Project action name`) | Use **`Effect`** (or **`Do`**) in Rules, **`Code Hook`** in Advanced Hooks, and **`Input Control`** in Controls. |
| **"Delete event"** | Button inside `Rules → Event sheet` (`RulesWorkspace.tsx:492`) and `Event catalog` (`RuleLibrary.tsx:126`) actually deletes a **Rule**. | Rename to **`Delete rule`**. |
| **"Preset" / "Template"** | `Story playtest presets`, `Match presets`, `Movement presets`, `Mechanic presets` (browser `localStorage` only!), `Rule templates` (file on disk). | Clarify scope & persistence (`Test Setup`, `Match Rules`, `Movement Style`, `Saved Mechanic Blueprint`). |

### 4.2 High-Impact Jargon → Plain-English Map

| Current UI Label | File Path | Why Novices Get Stuck | Novice-First Label / Pattern |
|---|---|---|---|
| `Collision layer` / `Collision mask` (`1`, `2`, `6`, `-1`) | `SceneProperties.tsx:279-283` | Raw binary bitmask math (`6 = 0b110`, `-1 = all`). Completely opaque. | Named checkboxes: **`Object is:`** (`Player`, `Ground`, `Enemy`, `Trigger`) and **`Collides with:`** checkboxes. |
| `Restitution` | `SceneProperties.tsx:300` | Physics textbook term. | **`Bounciness`** (`0%–100%`). |
| `Vertices (x, y)` textarea | `SceneProperties.tsx:224` | Manual coordinate typing for polygons. | Direct **click-and-drag handles** on canvas. |
| `Literal` / `bool` / `Field` / `Left source` / `Right type` | `RuleFields.tsx:369-486` | Compiler/AST terminology; defaults to `Literal true = Literal true`. | **`Fixed value`**, **`Yes / No`**, **`Event detail`**, auto-typed right-hand side based on left-hand choice. |
| `Action target` / `Action value` | `RuleFields.tsx:658-731` | Generic labels regardless of action (e.g., `message.show` says `Action value`). | Context-specific labels: **`Message text`**, **`Duration (seconds)`**, **`Clip to play`**, **`Door to unlock`**. |
| `Codex asset generation` | `ArtBatch.tsx:500`, `main.tsx:2104` | Internal/vendor codename. | **`Batch Art Queue`** or **`AI Art Requests`**. |
| `Reasoning effort` | `Art.tsx:729`, `Authoring.tsx`, `AnimationDraft.tsx` | LLM engineering term. | **`Generation Depth`** (`Fast` / `Balanced` / `Detailed`) inside Advanced AI settings. |
| `Atlas layout` / `ViewBox width` | `Art.tsx:672,687` | GPU texture & SVG XML spec jargon. | **`Sprite Sheet Grid`** / **`Canvas Width`**. |
| `Parameters: X, Y, Z, W` + `Fragment body · HLSL` | `ShaderMaterials.tsx:280-297` | Raw GPU vectors & shader language exposed on built-in presets (`Water`, `Outline`, `Hit flash`). | **Named sliders & color pickers** for every preset; hide HLSL inside `Advanced Shader Code`. |
| `Light occluder` / `Light height` / `Elevation` | `Rendering2DPanel.tsx:8,116,120` | 3D/2D graphics math. | **`Shadow Wall`**, **`Light Depth`**, **`Sun Angle`** (visual dial). |
| `Inset X` / `Inset Y` | `HudEditor.tsx:337` | Layout jargon whose sign flips by anchor. | **`Distance from Left/Right`** & **`Distance from Top/Bottom`** + visual anchor pin. |
| `Cutout rig` / `Rest pose` / `Scene root` | `RigPanel.tsx:213,333,379` | Technical rigging vocabulary. | **`Bone Puppet`**, **`Default Pose`**, **`Top Level`**. |
| `Wildcard (*)` / `Tick` / `Events on next tick` (`Pulse`) | `ControllerGraph.tsx:98`, `AnimationPreview.tsx:124,138` | Engine fixed-step (`64 Hz`) and regex jargon. | **`From Any State`**, **`Frame`** (show `64 ticks = 1s`), one-click **`Trigger [event]`** buttons. |
| `parameter.0..3`, `bone/root/rotation` | `PropertyTimeline.tsx:17-18` | Raw serialized paths. | Resolved uniform/bone names (**`Outline Thickness`**, **`Root Bone → Rotation`**). |
| `Wind-up (s)` vs `Startup (ticks)` / `Hitstop` / `Hurtbox` / `No hurtboxes` | `StoryCombat.tsx:31`, `CombatTimeline.tsx:10,204` | Fighting-game jargon + unit/name mismatch between panels. | Unify on **`Wind-up`**, show seconds alongside ticks, label `No hurtboxes` as **`Invincible during this segment`**. |
| `Waypoints: 0,0,.5,2/3;...` / `Weather offset (0-2)` | `routeMechanics.ts:19`, `placedMechanics.ts:33` | Raw serialized DSL strings & magic numbers. | Visual draggable waypoints on canvas + plain dropdowns (`Clear` / `Rain` / `Fog`, `Ping-pong` / `Loop` / `Once`). |
| `Given / When / Then`, `Custom action test doubles`, `Starting state (JSON)` | `RuleScenarios.tsx:322-358` | Software QA / BDD jargon + hand-written JSON. | **`Automated Rule Checks`** (in an Advanced tab) with visual variable/door pickers instead of JSON. |
| `Persistence` / `Instance prefix` | `RuleLibrary.tsx:287,725` | Database / code-gen terminology. | **`Save Behavior`** / **`Unique Name`**. |
| `This transform would shear the artwork. Use a parent with uniform scale.` | `roomHierarchy.ts:43` | Linear algebra error. | **`Cannot rotate inside a stretched parent. Match the parent's X and Y scale first.`** |

---

## 5. Surface-by-Surface Audit (All 5 Rubric Questions)

### 5.1 Onboarding, Home Screen & Project Creation
*Files: `StarterBrowser.tsx`, `engine/starters.py`, `main.tsx:2900–2941, 3116–3197`, `ArtProfile.tsx`*

- **Critical Trap — `Empty 2D project` is silently Top-Down only (`engine/starters.py:41`):** Creating an `Empty 2D project` only asks for a name and `Art profile`, then silently locks the project into `topdown` (`TopDownController2D`, no gravity/jump/oneway/lifts) with **zero UI to switch to platformer**. *(Real-world impact: even building a 2D metroidvania from `Empty 2D` immediately hits this wall.)*
- **Confusing Home Screen Controls (`main.tsx:2926-2927, 2905`):** An `Open` tab sits right beside an `Open project` button (two "Open" controls with different behaviors). The top-right gear icon only changes Light/Dark theme (`Appearance`), not settings.
- **Mixed Starter Naming (`engine/starters.py:40-71`):** Fictional titles (`Bellhop on the Breeze`, `Parcel Depot`) sit side-by-side with genre labels (`Side-view Adventure`, `Platform Fighter`), forcing novices to read subtitles to recognize which one is a Platformer.
- **Unannounced Workspace Split (`rooms` vs `continuous`):** Picking `Continuous Top-down Adventure` or `The Hollowmere Ledger` boots an entirely different database-centric editor (`AdventureWorkspace.tsx`) without warning.
- **Confusing Modal Submit Label (`main.tsx:3192`):** The final creation button says **`Choose folder`** instead of **`Create project`**, with no folder path preview.
- **Hidden Art Style Selector (`StarterBrowser.tsx:112`):** `Starter` and `Art profile` are tucked inside a collapsed `Starter and art style` disclosure, and `Create from idea` silently only supports `bellhop` and `depot`.

---

### 5.2 Top-Level Navigation, Layout, Docks & Tutorials
*Files: `WorkflowShell.tsx`, `EditorLayout.tsx`, `FloatingDock.tsx`, `workflowHistory.ts`, `BuildTutorial.tsx`, `hollowmereTutorials.ts`, `SceneCatalog.tsx`, `main.tsx`*

- **The 5 Top-Level Pillars Are Good — Their Wiring Isn't:** `Scene | Assets | Animation | Gameplay | Playtest` is a solid progression *in theory*, undermined by:
  - **`Assets` opens an AI batch queue (`Asset generation`)** instead of browsing/importing your project's artwork (`main.tsx:148`).
  - **The top-bar Gear icon (`Tools`) duplicates the top bar** under stale names (`Room tools`, `Art`, `Gameplay tools`, `Playtest tools`) instead of opening Project Settings (`WorkflowShell.tsx:266`).
  - **Project Settings are buried 3 clicks deep** under `Gameplay → Settings → Project | Movement | Controls | Camera | Campaign | Artwork` (`main.tsx:2676`), and `Artwork` renders a **blank panel** for starters without legacy `config.art` roles (`Inspectors.tsx:1145`).
  - **4-Level Tab Nesting** inside a 44%-height bottom tray (`Gameplay → Rules → State → Hooks`).
- **Hidden Feature Graveyard (`EditorLayout.tsx:259-261`):** `Shaders`, `HUD`, and `Rendering` are tiny buttons at the bottom of the **`Project Assets` file browser**.
- **Two Competing Inspectors (`main.tsx:2359` vs `main.tsx:2689`):** Right-hand `Scene inspector` vs. bottom-drawer `Room tools` inspector split sprite, tile, object, and room-story editing across two places. Even **deleting a room** is only inside `Room tools → Rooms`, not in the Scene Tree!
- **Dangerous `Escape` Key (`workflowHistory.ts:61-73`):** Pressing `Escape` on the Scene canvas (which novices expect to deselect an object) can exit the project back to the `Projects` home screen!
- **Tutorial Breaks Its Own Steps (`EditorLayout.tsx:121`, `hollowmereTutorials.ts:47,117`):** `BuildTutorial` renders via `{tutorial ?? tree}`, **replacing the Scene Tree** even while lessons instruct *"Use the Scene Tree to add..."*, and steps read like raw QA specs (`"Set X 295, Y 391... listen for cutscene.finished"`).
- **Pop-Out Dock Trap (`FloatingDock.tsx:157-186`):** Accidentally dragging a dock header past the window edge pops it into an external OS window that persists across sessions; clicking tabs later silently focuses the off-screen window.
- **`Game scenes` (`SceneCatalog.tsx`) Clashes With `Rooms`:** A power-user multi-project portal linker (with blind `Portal X/Y` & `Arrival X/Y` numbers) sits right at the bottom of the primary `Scene tree` dock (`EditorLayout.tsx:122`).

---

### 5.3 Room Building, Canvas Gizmos, Tiles & Sub-Editors
*Files: `MapCanvas.tsx`, `SceneProperties.tsx`, `Inspectors.tsx`, `TileTools.tsx`, `PolygonEditor.tsx`, `NavigationRegions.tsx`, `VectorLayers.tsx`, `stageViewport.ts`, `viewportItems.ts`*

- **4 Parallel Object Systems in One Room:** `Artwork` (`world2d.entities`), `Gameplay objects` (`doc.objects`), `Collision shapes` (`world2d.colliders`), and `Placed mechanics` / `Story markers` (`doc.mechanics` / `story.rooms`) all live in separate menus, lists, and inspectors—and `+ Add → Mechanics` navigates *out* of the Scene to a numeric coordinate form!
- **Inconsistent Direct Manipulation on Canvas (`MapCanvas.tsx:1102-1140`):**
  - Can drag & resize: Sprites, Objects.
  - Can drag only (no resize): Colliders, Placed Mechanics.
  - **Cannot drag OR resize at all:** Story `Camera`, `Shot`, `Light`, `Interaction`, `Crossing`, `Target`, `Pickup`, `Navigation`! Clicking a yellow Light or purple NPC circle selects it, then dragging does nothing.
- **Toolbar & Interaction Papercuts:**
  - Same `rectangle` icon reused for `Marquee select`, `Resize`, `Collision layer`, and `Rectangle paint` (`MapCanvas.tsx:1276-1319`).
  - Icon-only `Art / Logic / Collision` visibility toggles make it easy to accidentally hide half your room.
  - **`Shift-click` is overloaded:** Multi-select (`ViewportSelectionTools.tsx:85`) collides with `stageViewport.ts` adding route stops or wiring puzzle power links.
  - Clicking **`Cancel`** during placement/painting puts the user in **`Pan`** mode instead of **`Select`** (`MapCanvas.tsx:1326`).
  - Right-click menu (`MapCanvas.tsx:1356`) is missing `Delete`, `Bring forward / Send backward`, and `Add collider`.
  - Bare mouse wheel pans instead of zooming (`StudioViewport.tsx:89`), surprising desktop mouse users.
- **Raw Lowercase/Internal Field Labels (`Inspectors.tsx:277,343,844`):** `ObjectPanel` shows `x`, `y`, `width`, `height`, `travelX`, `travelY`, `oneway`, `beetle`, `chime`. `Add Tile Layer` has **no visual grid slicing preview** and no re-slice after creation.
- **4 Programmer-Grade Sub-Editors:**
  - `NavigationRegions.tsx`: **100% numeric-only** polygon vertex entry (`Vertex 1 X/Y`, `Vertex 2 X/Y`) with zero canvas dragging.
  - `TileTools.tsx`: `StampTools` forces counting grid columns/rows manually (`Start column`, `Start row`, `Columns`, `Rows`); `TileCollisionPolygon` silently disables `Apply outline` if vertices aren't convex with no error message.
  - `PolygonEditor.tsx`: Exposes `Textured polygon`, `UV`, `Texture U/V`, `Subdivide triangles`, `Weights` on **every PNG sprite** in the default inspector.
  - `VectorLayers.tsx`: Exposes raw SVG DOM tags (`path`, `g`, `stop`), raw `Path data` (`d="M..."`), and CSS `Layer transform` strings.
- **Hidden Empty-Selection Panels (`main.tsx:2399-2415`):** Room-wide Combat, Waves, Stamina/Shield/Healing, Difficulty, and Walkable Regions **only appear when nothing is selected**—with no cue telling novices to deselect to find them.

---

### 5.4 Camera, Movement & Physics
*Files: `MovementPanel.tsx`, `movement.ts`, `StoryRoom.tsx`, `SceneProperties.tsx`, `roomPhysics.ts`*

- **Camera Confusion:** Four different names for vertical framing (`Camera view height (px)`, `Follow view height (px)`, `View height`, `Camera height`), competing `Zoom` vs `View height` sliders, no live camera-frame overlay on the canvas (only outer room bounds), `"Starter default"` hiding the actual active setting, and Shot Zones having two near-identical `X/Y/Width/Height` rectangles (trigger zone vs camera target) that novices easily swap.
- **Movement Presets (`MovementPanel.tsx`):** Splitting `Run/Jump/Gravity` from `Fine movement settings` is great, **but**:
  - Selecting a preset in the dropdown does **not** activate it until you click **`Use preset`** (`MovementPanel.tsx:213-218`)—classic silent trap.
  - No calculated readout translating `Jump speed` + `Gravity` into **jump height in pixels/tiles** (e.g., `~200 px / 3.1 tiles`).
  - No Delete Preset button.
  - Per-entity `Movement controller` (`SceneProperties.tsx:150`) has no explanation of how it interacts with project-wide movement presets.
- **Physics Colliders (`SceneProperties.tsx:244-312`):**
  - Raw integer `Collision layer` / `Collision mask` bitmasks (with silent auto-rewriting when toggling `Dynamic body` at line 294).
  - `Circle` and `Capsule` silently disable on non-uniformly scaled sprites with no tooltip explaining why.
  - `Vertices (x, y)` raw textarea instead of visual handles; `Restitution` instead of `Bounciness`.
  - Inconsistent pivot units: `Pivot x/y` is `0..1` in `ClipsPanel` (`Inspectors.tsx:844`), called `Anchor X/Y` in `Frame registration` (`Inspectors.tsx:1007`), and is **pixels** (`Pivot X (px)`) in `StoryRoom.tsx:66`!

---

### 5.5 Art Creation, Batch Queue, Cropping & Styles
*Files: `Art.tsx`, `ArtGeneration.tsx`, `ArtBatch.tsx`, `ArtProfile.tsx`, `ArtImageViewport.tsx`*

- **Duplicated, Contradictory Forms (`Art.tsx` vs `ArtBatch.tsx`):**
  - `Create & Revise` uses `Art direction`, `Asset kind` (7 types incl. `rig part`), `Atlas layout`, `Request references`, default `256×256`.
  - `Asset generation` (first tab!) uses `Prompt`, `Asset type` (8 different types: drops `rig part`, adds `portrait`/`effect`), `Grid or frame layout`, `Shared references`, default `1024×1024`—and shows `Width`/`Height` inputs even when `Resize illustrated PNGs` is unchecked (silently ignoring them!).
- **Blind Numeric Cropping (`Art.tsx:884-930`):** `Adjust` shows 4 raw lowercase boxes (`x`, `y`, `width`, `height`, hardcoded to `32×32` even on 1024px art!) with **no crop rectangle drawn on the image**, then boots you to `History` after clicking `Create cropped revision`.
- **Confusing Reference Hierarchy:** 3 separate reference pools (`Project art direction`, `Style preset references` pinned from `Personal style library`, and `Request / Shared references`), plus lowercase raw keys (`direction`, `palette`, `scale`, `outline`) in the preset editor with no examples.
- **Silent Disabled Buttons:** `Generate image` (`Art.tsx:583`) disables silently with no hint explaining which required field (`prompt`, `model`, `styleId`, `target`) is missing. `ArtImageViewport` lacks mouse-wheel zoom.

---

### 5.6 Animation, Cutout Rigs, State Machines & Property Timelines
*Files: `AnimationWorkspace.tsx`, `AnimationBindings.tsx`, `AnimationTransitions.tsx`, `AnimationDraft.tsx`, `AnimationPreview.tsx`, `ClipWorkbench.tsx`, `RigPanel.tsx`, `RigPreview.tsx`, `PropertyTimeline.tsx`, `ControllerGraph.tsx`*

- **Rigging Progression Backwards & Blind (`RigPanel.tsx`, `RigPreview.tsx`):**
  - Defaults to `Motion` (`Motion | Skeleton | Parts`) before a skeleton or parts exist.
  - **`RigPreview.tsx` never draws bones, joints, or rotation gizmos**—posing requires typing raw `position x/y`, `scale x/y`, `Rotation (degrees)`.
  - Dual-mode `Rest pose` vs `Pose at playhead` lacks a strong stage banner (easy to accidentally corrupt the rest pose).
  - Creating a rig is hidden inside the `Actor` dropdown (`"Place a rig"`), silently rejects spaces in names (`!/^[\w-]+$/`), and blindly grabs `project.assets[0]` as `part-1`.
  - Scale `0` or sign flips fail silently; `Remove bone` disables silently.
- **State Machine Overwhelm (`AnimationWorkspace.tsx`, `AnimationBindings.tsx`, `AnimationTransitions.tsx`, `ControllerGraph.tsx`):**
  - Novices don't understand why a `Clip` (`walk`) also needs a `State` (`walk`) inside a `Controller asset` (`controllers/player.json`).
  - `Gameplay inputs` tells novices **"Game code supplies these values every tick."** (`AnimationBindings.tsx:37`) without listing built-in engine inputs (`grounded`, `speed`, `verticalSpeed`) or events (`jumped`, `landed`)!
  - Cannot drag between nodes to connect states; `Add transition` silently creates a `* → initial` wildcard arrow; arbitrary `Transition name` IDs; raw operators (`==`, `!=`, `<=`); duplicate state management across `State graph` and `States & inputs`.
  - **`Simulate` (`AnimationPreview.tsx:72,138`):** `Events on next tick` uses checkboxes that auto-uncheck in 1/64s, feeling glitchy instead of clickable trigger buttons.
- **Broken `PropertyTimeline.tsx`:** Tacked onto the bottom of `Animation` with raw paths (`parameter.0..3`, `bone/root/rotation`), **no play button, no scrubber, no preview, no multi-track overview** (you can't even see which properties have keyframes!), and shrinking `Duration (s)` below a keyframe silently fails.

---

### 5.7 2D Rendering, Lighting, Particles, Shaders & HUD
*Files: `RenderEnvironmentPanel.tsx`, `Rendering2DPanel.tsx`, `ShaderMaterials.tsx`, `ShaderAIDraft.tsx`, `ShaderIncludes.tsx`, `MaterialUniforms.tsx`, `HudEditor.tsx`*

- **2D Rendering (`Rendering2DPanel.tsx`):** Giant switchboard dropdown mixing room-global settings, selected-sprite settings (`Selected sprite normal map`, `Selected object's canvas`), parallax layers (`Scroll X/Y`, `Neighbor copies`), 3D-vector directional lights (`Direction X/Y`, `Elevation`), blind numeric `Light occluder` point lists, and 2-tier locked `Emitter resource` particle settings (`Edit shared settings` / `Save shared settings`, silent lowercase-only regex on name, no live particle preview). Adding the first light silently flips `ambient` from `#ffffff` to `#444444`. Hard limits disable `Add` silently.
- **Shaders & Materials (`ShaderMaterials.tsx`, `MaterialUniforms.tsx`, `ShaderAIDraft.tsx`):**
  - **Biggest missed opportunity:** All 13 built-in presets (`Water`, `Outline`, `Hit flash`, `Tint`, `Dissolve`, etc.) have **zero named `uniforms`**, so novices only see **`Parameters: X, Y, Z, W`** and must read HLSL code to figure out what `X` does!
  - Even when uniforms exist, the top box still shows raw floats while color pickers live buried inside `Shader source → Named uniforms`, and hitting the 4-float packing limit **silently makes `Add uniform` disappear**.
  - **`Draft shader with AI`** is buried two disclosures deep inside HLSL code (`Shader source → Draft shader with AI`) instead of front-and-center!
  - Changing any parameter wipes the preview; previewing requires clicking `Preview shader` manually for a static **`160 × 128`** thumbnail (animated effects can't play).
  - Lowercase-only filename regex silently disables `Compile & save`.
- **HUD Editor (`HudEditor.tsx`):** Much better UX overall (visual drag canvas + inline variable creation!), weakened by being buried in `Project Assets`, calling existing-asset/variable pickers **`New artwork` / `New variable`**, `Inset X/Y` lacking visual anchor pins, decimal `0..1` `Opacity`, no corner resize handles or Z-reorder, and monospace square-char text scaling with no `Font size` or alignment.

---

### 5.8 Story, Combat & Weapons
*Files: `StoryConversations.tsx`, `StorySequences.tsx`, `StoryPresets.tsx`, `StoryCombat.tsx`, `CombatTimeline.tsx`, `StoryWeapons.tsx`, `StoryRoom.tsx`*

- **Conversations (`StoryConversations.tsx`):** Un-renameable auto-IDs (`line`, `line-2`, `line-4`) make wiring branching choices guesswork; no one-click **"Add reply"** node creation; `Choice required flag` + `Flag must be set` creates double-negative confusion; pervasive `Select line for AI draft` checkboxes clutter every card; **choices cannot set flags**.
- **Sequences (`StorySequences.tsx`):** Raw weather keys (`density`, `slant`, `wind: -4..4`); `Release camera override` jargon; `Move actor` asks for blind `Destination X/Y` numbers with no map picker; `Add cue` stuck at top of list; **no Preview/Playtest button**; unlinked sequences mix actors/lights from all rooms without room labels.
- **Combat (`StoryCombat.tsx`, `CombatTimeline.tsx`):**
  - **Three competing combo systems** (`Combo step 1..N`, `Attack links`, `Grounded combat → Cancels`) with no explanation of how they differ.
  - **`Energy` vs `Meter`** both appear on grounded fighters & moves with no explanation.
  - `Fighter preview arena` sounds like an arena assignment; dropdowns (`ChoiceField`) show raw IDs instead of human names; `Move bindings` sits *before* `Moves`; `MovePreview` hitbox isn't draggable; `Training dummy` shows even in non-training match modes; `Rival start` requires placing an `"arrival"`.
  - `Drawn move timeline`: switches `Wind-up` → `Startup` and seconds → unexplained 64-Hz `ticks`; raw numeric hitbox/hurtbox boxes; **`Use move timing` permanently deletes the entire timeline without confirmation**; silently disabled for cutout rigs.
- **Story Playtest Presets (`StoryPresets.tsx`):** Raw flag IDs (`variable-2`); free-text `New item ID` silently disables `Add item` if you type a space.
- **Weapons (`StoryWeapons.tsx`):** **Model citizen!** Clear labels, human names, progressive disclosure (`Weapon tuning`). Only tiny quirk: `Remove weapon` is hidden inside `Weapon tuning`.

---

### 5.9 Room Mechanics, Rules, Controls & Playtest Debugging
*Files: `RoomMechanicsInspector.tsx`, `*Mechanics.ts`, `RulesWorkspace.tsx`, `RuleFields.tsx`, `RuleDeclarations.tsx`, `RuleLibrary.tsx`, `SceneEvents.tsx`, `MechanicBindings.tsx`, `RuleScenarios.tsx`, `RuleDebugger.tsx`*

- **Room Mechanics (`RoomMechanicsInspector.tsx`, `*Mechanics.ts`):**
  - Raw mini-languages in text boxes (`Waypoints: 0,0,.5,2/3;...`, `Power input IDs`, free-text `End behavior`, `Camera (shared or split)`, numeric `Weather offset (0–2)` instead of dropdowns, unlinked string item/NPC/station IDs).
  - Invalid edits **silently snap back on blur** with zero error text.
  - Switching an enemy to `Follow`/`Escort` silently deletes perception and room `waves` (`RoomMechanicsInspector.tsx:228`).
  - Hardcoded keybindings (`J`, `K`, `G`, `C`, `V`, `H`, `U`, `B`, `Q`, `L`, `Tab`) vanish after placement.
  - Overlapping starter objects vs mechanics (`lift` vs `Elevator`/`Pulley`, `switch` vs `Circuit switch`, `beetle` vs `Patrol enemy`).
- **Rules (`RulesWorkspace.tsx`, `RuleFields.tsx`, `RuleLibrary.tsx`, `RuleDeclarations.tsx`):**
  - `ConditionEditor` defaults to `Literal true = Literal true` and requires 8 programmer steps (operator → source → manual type → value) for simple checks like *"Player has 3 keys"*.
  - Generic `Action target` / `Action value` labels instead of action-specific labels.
  - `New rule` teleports the user away from `Event sheet` to `Event catalog`; `Delete event` mislabels deleting a rule; `Else` shows even when `If` is `Always`; broken arrow glyph (`k + " ? " + v`) in `RuleLibrary.tsx:141`.
  - **`State` sub-tabs:** `New variable` defaults to `int` (so it doesn't show in Story flags); `v.id` (`variable-2`) leaks everywhere even after naming it; `Hooks` (Python code) sits at top-level State and bizarrely hides the `Objectives, timers and inventory` browser inside it!
  - `Mechanic presets` save to volatile browser `localStorage` while `Rule templates` export to disk, with no warning.
- **Controls (`MechanicBindings.tsx`):** Dropdown scrolling through 100+ keys instead of *"Press any key/button"*; custom actions require lowercase slugs (`project.parry`) with a dead-end handoff to Rules; raw `Stick axis + Positive/Negative + Deadzone`.
- **Playtest Scenarios & Live Trace (`RuleScenarios.tsx`, `RuleDebugger.tsx`):**
  - `Scenarios` looks like a story-scenario tab to a novice, but is actually a raw BDD/JSON unit-test runner (`Given/When/Then`, `Starting state (JSON)`, `Custom action test doubles`, `Advance ticks`, `Add assertion`).
  - `Live Trace` (`RuleDebugger.tsx`) uses `Breakpoints`, `Watches`, `Step tick`, and raw `variables.variable-2` paths—partially rescued by the awesome **`Explain trace`** AI button!
  - `Issues` displays raw JSON paths (`rules[2].then[0].target`).

---

### 5.10 Continuous Adventure Workspace & AI Authoring
*Files: `AdventureWorkspace.tsx`, `AdventureViews.tsx`, `AdventureFields.tsx`, `AdventureMotion.tsx`, `AdventureSpatial.tsx`, `AdventureHUD.tsx`, `Authoring.tsx`, `ProposalReview.tsx`*

- **Continuous Adventure (`Adventure*.tsx`):**
  - `AdventureFields.tsx` leaks raw JSON schema: free-text **`AddProperty`** (`New property name`), camelCase-derived jargon (`Close at investigation`, `Min settled`, `Water overpass`, `Source region` 4-number arrays), single-entry dropdown editing for lists/routes/dialogue choices, and raw `id` suffixes (`Downtown · downtown`).
  - **Domain lock-in:** `AdventureHUD.tsx:40` hardcodes **`"LIQUIDATION PENDING"`**, `AdventureViews.tsx:53` hardcodes `Day 3 / Pursuit / After payout / $4,482,000`, `AdventureFields.tsx:43` hardcodes 22 financial/pursuit bindings, and `AdventureMotion.tsx:17` hardcodes `rigs/banker.json`.
  - Clicking `Player` in Scene Tree opens a panel titled `"Presentation"`; `Gameplay → Settings` singletons render an almost empty main pane with one `"Inspect game settings"` button; `NavigationRegions` is arbitrarily tucked under `Districts`; Animation has a separate Undo stack from Campaign edits.
- **AI Authoring (`Authoring.tsx`, `ProposalReview.tsx`):**
  - `ProposalReview.tsx:75,112,121` literally renders raw **`JSON.stringify(...)`** for rule triggers and scenario steps!
  - Technical labels (`Proposal`, `Edit scope`, `Reasoning effort`, `Staged scenario results`, `Existing scenario expectations will change`), manual tile-rectangle integer coordinates instead of canvas selection, and stale post-apply toast pointing to `Build → Assets`.

---

## 6. What Already Works Really Well (Preserve & Amplify These!)

Any reimagination should **build on** these 12 genuinely strong patterns already in Liquidation Studio:

1. **5-Pillar Top-Level Concept (`Scene`, `Art`, `Animation`, `Gameplay`, `Playtest`):** Great high-level arc once naming drift and hidden dock buttons are fixed.
2. **One-Click Auto-Saving `Play` Button (`WorkflowShell.tsx:278`):** Always visible, explicitly states what will play, saves automatically, toggles cleanly to `Stop`.
3. **Reference-Checked Safe Deletion (`RoomDeletion.tsx`, `StoryRemoval.tsx`, `AnimationDeletion.tsx`, `Art.tsx:1217`):** Prevents novices from breaking their game and gives clickable jump links to every reference, with full Undo.
4. **`StoryWeapons.tsx`:** Plain-English labels (`Time between shots (s)`), human names in dropdowns, smart defaults, clean `Weapon tuning` progressive disclosure.
5. **`MechanicGraphic.tsx` & `Mechanics` Picker (`RuleLibrary.tsx`):** Live default graphic preview, pre-filled art prompt, one-click adopt, upfront `SetupChecklist`, and inline relevant `Controls`.
6. **`HudEditor.tsx` Visual Canvas & Inline Variable Creation:** Dragging HUD elements on a live frame, clicking built-in `HP 5/5` to customize, and creating a new variable without leaving HUD.
7. **`StoryConversations.tsx` Live `Branch preview`:** Interactive play-through of dialogue + flag toggles right beside the editor.
8. **`SceneEvents.tsx` Quick-Add + Canvas Highlighting:** Contextual `When → Then` entry point on an object with map highlights and jump links.
9. **`SpriteClipPreview.tsx` Onion Skinning & Artwork/In-Scene Toggle:** Immediate visual clarity for frame-by-frame animation.
10. **`ControllerSettings.tsx` Live Gamepad Visualizer & `Appearance.tsx`:** Real-time stick scopes, face-button icon previews, and dead-simple theme selector.
11. **`ProposalReview.tsx` Before/After Room Minimaps & `RuleDebugger.tsx` `Explain trace`:** Turning AI into a visual previewer and plain-English explainer for novices.
12. **Command Finder (`Ctrl+K`) & Unsaved Draft Crash Recovery:** Fast navigation and zero lost work.

---

## 7. Cognitive Progression Blueprint (How a Reimagined Studio Should Think)

When we move from assessment to redesign, every change should enforce **5 core design laws**:

### Law 1: Model the Novice's Natural Progression
A novice builds a game in this order—the Studio's navigation, defaults, and empty states should mirror it:
1. **Start Smart (`New Project`):** Pick **Game Style** (*Side-view Platformer*, *Action Metroidvania*, *Top-Down Adventure*, *Fighter*, *Open World*) + **Art Style** (*Hand-Painted*, *Pixel Art*, *Vector*) + **Baseline Framing** (e.g., *1080p HD* or *360p Retro Pixel*) — **never** a silent top-down trap for `Empty 2D`.
2. **Build & Frame Your Room (`Room`):** Resize rooms right in the room header; see a live **Camera Frame overlay** on the canvas; place artwork, platforms, solids, doors, lights, and NPCs from **one unified `+ Add` menu**; drag/resize *everything* directly on the canvas.
3. **Select Any Object → Edit Everything About It (Unified Inspector):** Eliminate dual inspectors (`Scene Inspector` vs `Room tools`) and the 6-silo sprite split. Selecting an object shows clean, plain-English tabs/sections right there: **Look** *(art, size, sharpness, shader preset, normal map, layer)* · **Physics** *(solid/platform/character/trigger, named collision checkboxes)* · **Behavior** *(movement, animation, dialogue/interaction, combat)* · **Events** *(when/then rules)*.
4. **Seamless Forward Handoffs (Kill Dead-End Silos):**
   - Generate a sprite sheet in `Art` → **`Slice into Animation Clips`** (pre-filled with the grid!).
   - Generate a character part → **`Add to Puppet Rig`**.
   - Create a clip → auto-offer **`Add to Animation Rules`**; renaming a clip **auto-updates all references**.
   - Need a Story flag in Dialogue, Combat, or Interactions → **`+ New Story Flag`** inline (auto-creating a `bool` variable with a human display name).
   - Need a shader or particle effect → pick a **named preset with sliders/color pickers** or **AI Effect Generator** right at the top; auto-preview live!
5. **Progressive Disclosure (`Simple First`, `Advanced Tucked Away`):**
   - Keep **Basic** controls visual and jargon-free (presets, sliders, color pickers, visual handles, plain-English rule sentences, *"Press a key"* binding).
   - Keep every single power-user feature (`HLSL`, `Shader includes`, `Python Hooks`, `Polygon UV/Weights`, `64-Hz Frame Data`, `JSON Scenarios`, `Multi-Game Portals`, `Raw Bitmasks`) intact—just neatly tucked behind **`Advanced`** disclosures or an **`Advanced Tools`** drawer so novices are never intimidated and power users lose zero capability.

---

## 8. Suggested Phased Reimagination Roadmap (For Your Review)

| Phase | Theme | Highest-Leverage Changes |
|---|---|---|
| **Phase 1: Clarity & Mental Model** *(Quickest Wins, Huge Impact)* | Fix naming, navigation, & traps | • Fix `Empty 2D` to ask **Platformer / Side-view vs. Top-down**<br>• Eliminate `Build`/`Art`/`Codex`/`Delete event` drift; move **Project Settings** to the Gear icon; rename `Controllers` → **`Gamepads & Input`** (gamepad icon)<br>• Promote **`HUD`**, **`Lighting & Particles`**, and **`Effects & Shaders`** out of `Project Assets`<br>• Default `Art` tab to **Library / Create**, not batch queue<br>• Fix `Escape` leaving project; dock `BuildTutorial` beside (not replacing) `Scene tree`<br>• Add inline **`+ New Flag`** in Story/Combat; show human names (not `variable-2` / `line-4`) in all dropdowns; replace `JSON.stringify` in `ProposalReview` |
| **Phase 2: Kill the Silos** *(Unified Object-Centric UX)* | Merge fragmented panels & dual inspectors | • Merge `Room tools` (TileSet collision, Room resize/delete, Story camera/lighting/interactions, Sprite pivot/sampling/flip) into the unified **Room & Object Inspector**<br>• Move per-sprite `Material`, `Normal map`, `Canvas layer`, and `Sharpness` into `SceneProperties`<br>• Add named `uniforms` (sliders & color pickers) to all 13 shader presets + promote `AI Shader Draft` to top<br>• Auto-update references on clip rename; list built-in movement inputs/events in Animation Controller<br>• Unify `Validate` + `DraftChecks` + `Export` into one **Check & Export** flow |
| **Phase 3: Direct Visual Manipulation** *(Make It Feel Like Magic)* | Replace blind number typing with canvas tools | • Interactive **drag-to-crop box** on `ArtImageViewport`<br>• Live **camera frame rectangle** + draggable lights, interactions, shots, targets, pickups, and resizable colliders/mechanics on `MapCanvas`<br>• Visible, clickable, draggable **rig bones** on `RigPreview` (reordered `Parts → Skeleton → Motion`)<br>• Interactive **combat hitbox dragging** & unified seconds/frames view<br>• Click-to-place **Navigation polygon vertices**, **Tile stamp marquee**, and **Waypoint dragging** |
| **Phase 4: De-Jargonize Deep Systems** *(True Novice Mastery)* | Humanize Rules, Physics, Keybinds & Adventure | • Replace raw `Collision layer/mask` integers with named collision category checkboxes<br>• Humanize `ConditionEditor` & `ActionEditor` (plain-English sentences, context labels, smart defaults, no `Literal true = Literal true`)<br>• Add *"Press any key/button"* capture in `MechanicBindings` + live jump-height readout in `MovementPanel`<br>• Upgrade `PropertyTimeline` with playhead/scrubber & resolved uniform/bone names<br>• Remove hardcoded *Liquidation Pending* strings from `AdventureWorkspace` & replace `AddProperty` JSON editing with typed forms |
