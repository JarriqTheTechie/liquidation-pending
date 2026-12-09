import type { HollowmereStarter } from "./data";
import type { Workflow } from "./WorkflowShell";

export interface TutorialLesson {
  title: string;
  workflow: Workflow;
  steps: string[];
  check: string;
  exercise?: string;
}

export interface BuildGuide {
  title: string;
  intro: string;
  lessons: TutorialLesson[];
}

const guides: Record<HollowmereStarter, BuildGuide> = {
  "hollowmere-lantern-post": {
    title: "The Lantern Post",
    intro: "Build a hilltop delivery route. Use the Finished game to compare the climb and its timing.",
    lessons: [
      { title: "Compose the hill at night", workflow: "Art", steps: [
        "Set the room to 1280 × 512. Place backdrop.png from Files & Sprites and keep its draw order below the player and floor.",
        "Place foreground.png at an edge of the room. Keep the distant wash and foreground reeds on separate canvas layers.",
      ], check: "The courier and ground remain readable against the wash.", exercise: "Open Lighting & Particles and compare a stationary background layer with one that scrolls more slowly than the camera." },
      { title: "Build the climb", workflow: "Build", steps: [
        "Use Room → Add to place the wind-step one-way platform. Set X 295, Y 391, width 216, and height 18 in the Inspector.",
        "Place bell-lift at (680, 376), 123 × 16, with 104 units of upward travel and speed 54. Set ledges near the lower and upper stops.",
        "Place the reed-shrine checkpoint at (385, 391) and a floodwash hazard beneath missed jumps.",
      ], check: "Jump up through the platform, ride the lift, then land on the checkpoint before testing a fall." },
      { title: "Animate and bind the courier", workflow: "Animation", steps: [
        "Select the courier and open its Idle, Walk, and Jump clips. Preview the 2 × 2 hero atlas. Each cell is 627 × 627 pixels.",
        "In Project Settings, inspect the keyboard and controller bindings for movement and jump.",
      ], check: "Walk with the arrows or A and D, then jump with Space. Watch the courier’s feet on landing." },
      { title: "Deliver the lantern", workflow: "Gameplay", steps: [
        "Place the hill-lantern pickup at (399, 375) and the bell goal at (1200, 270). In Rules, enable the bell when pickup.collected fires for bell-post/hill-lantern.",
        "Review how pickup, checkpoint, and finish sounds confirm different events. Enable audio before playing the complete run.",
      ], check: "The bell completes the route after the delivery. A fall returns you to the last checkpoint.", exercise: "Add a second, optional lantern to a side ledge and test both paths." },
    ],
  },
  "hollowmere-underbriar": {
    title: "Underbriar",
    intro: "Build a return route that opens after the player gains a new movement ability.",
    lessons: [
      { title: "Paint two connected rooms", workflow: "Build", steps: [
        "Keep the starting room as The Crossroads. Add The Rootwell, with its own painted backdrop and readable floor silhouette.",
        "Place an arrival marker at each doorway. In the door Inspector, set the destination room and arrival marker for the other side.",
      ], check: "Use Interact at both doors to cross in each direction and appear at the intended arrival." },
      { title: "Teach the blocked crossing", workflow: "Build", steps: [
        "At The Crossroads, end the left floor at X 507, start the right floor at X 716, and set both surfaces to Y 326. Try the gap before enabling dodge.",
        "Frame the far ledge so the player can see where the route continues.",
      ], check: "The player can see the seal but cannot reach it with a normal jump.", exercise: "Use an alternate camera framing around the gap and check that the landing remains visible." },
      { title: "Grant the Gloamstep", workflow: "Gameplay", steps: [
        "Make a climb from ledges at Y 310, 266, and 218. Put the take-gloamstep interaction at (596, 194) and have it play the learn-gloamstep sequence.",
        "In Rules, listen for cutscene.finished from learn-gloamstep. Set can-gloamstep, enable dodge, and unlock the return door.",
      ], check: "Interact with the ward. Dodge is now available and the return route opens. Save and reopen to check that progress persists." },
      { title: "Cross on the return trip", workflow: "Playtest", steps: [
        "Use E to take the ward and Enter to close its dialogue. Return to The Crossroads, jump near X 490, and press Ctrl in the air to dodge over the chasm.",
        "Place the wake-seal zone on the far bank. Require can-gloamstep and run the win action when the player enters.",
      ], check: "The same gap that stopped the player before the ward can now be crossed.", exercise: "Add a shortcut arrival that rewards the new movement ability and compare the round-trip time." },
    ],
  },
  "hollowmere-ashwake": {
    title: "Ashwake",
    intro: "Build a shrine and a boss encounter around stamina, readable telegraphs, and a fair retry.",
    lessons: [
      { title: "Stage the shrine and chapel", workflow: "Build", steps: [
        "Set the first room in Cinder Shrine and create Warden’s Chapel. Link them with a door and a chapel arrival.",
        "Place the shrine where the player can see it before the door. Give the doorway and shrine clear silhouettes against the background.",
      ], check: "The shrine reads as an interaction point while the route to the chapel remains clear." },
      { title: "Attune the checkpoint", workflow: "Gameplay", steps: [
        "Put bank-the-embers at (238, 444). Set up a shrine sequence that saves the checkpoint and unlocks the door to chapel-threshold.",
        "Give the attunement a short message and a sound so the player knows the save succeeded.",
      ], check: "Interact at the shrine, enter the chapel, and verify that a failed attempt restores a usable starting point." },
      { title: "Read the warden's tells", workflow: "Gameplay", steps: [
        "Add the warden to the chapel. Give it 116 health, reach 51, windup 0.59 seconds, active time 0.16 seconds, and recovery 0.64 seconds.",
        "Give the player 56 stamina, regenerating 16 per second, with a cost of 17 per attack. Try J to strike, L to guard, Ctrl to dodge, and H to heal.",
        "In Animation, check the silhouettes of the windup and the strike at gameplay scale.",
      ], check: "A patient player can avoid or time a guard against the attack, then strike during recovery.",
      exercise: "Try the shrine’s optional Cinder Echo. Change the windup duration and compare how much reaction time it gives." },
      { title: "Finish the encounter", workflow: "Playtest", steps: [
        "Enter the chapel, test one death and retry, then fight again using stamina and recovery windows.",
        "Give victory a clear presentation cue and make the seal interaction available after the boss falls.",
      ], check: "Defeat the warden and interact at the seal to finish the game." },
    ],
  },
  "hollowmere-crooked-ferry": {
    title: "The Crooked Ferry",
    intro: "Build a side-view adventure that moves from dialogue to a mixed-range fight and a rescue.",
    lessons: [
      { title: "Lay out the landing and boathouse", workflow: "Build", steps: [
        "Use Silt Landing as the starting room. Add Widow’s Boathouse and link the rooms with a door and a matching arrival.",
        "Place separate foreground beams and boat props. Keep the actors readable across both rooms.",
      ], check: "The entrances, walkable deck, and meeting point stand apart from the painted background." },
      { title: "Write the ferryman's warning", workflow: "Gameplay", steps: [
        "In Conversations, write a warning with a player choice. Put the hear-the-warning interaction at (254, 444) on the landing.",
        "In Sequences, connect the warning to the next gameplay objective.",
      ], check: "Interact at the landing, choose a response, and receive a clear reason to enter the boathouse." },
      { title: "Build a mixed-range encounter", workflow: "Gameplay", steps: [
        "In Combat, define the reed-shot projectile using startup 0.12 seconds, active time 0.11 seconds, recovery 0.34 seconds, and speed 430.",
        "Assign moves and a spawn to The Taker, then attach the encounter to confront-the-taker at (328, 444).",
        "Use Animation to review the pose and timing for both attacks. Put the rival far enough away to test the projectile before closing to melee.",
      ], check: "Use J for melee, K for the projectile, Shift to guard, and Q to evade. Both attacks give visible hit feedback.",
      exercise: "Adjust the boathouse camera reveal or a projectile’s recovery timing, then compare the pacing." },
      { title: "Resolve the rescue", workflow: "Playtest", steps: [
        "Start at the landing and play through the warning, door, and boathouse encounter.",
        "Link victory to free-the-ferryman at (757, 444). The choice to ask its name can unlock a different rescue reply.",
      ], check: "The rescue becomes available after victory and the story resolves in the boathouse." },
    ],
  },
  "hollowmere-ledger": {
    title: "The Hollowmere Ledger",
    intro: "Build an investigation in a continuous top-down world with two connected districts.",
    lessons: [
      { title: "Lay out a continuous map", workflow: "Build", steps: [
        "Use the World tree to add two 576 × 384 districts. Set Witness Yard at X 0 and Drowned Bank at X 576. Use one painted ground plate per district.",
        "Place props from Files & Sprites as instances. Use the Inspector to give them footprints and mark solid props.",
        "Draw Bone Path between the districts. Follow it with WASD and check the camera while crossing the boundary.",
      ], check: "The player can follow the route, with solid props blocking only their intended footprints.",
      exercise: "Add a second instance of a prop and change that instance’s size without changing the source prefab." },
      { title: "Interview a contact", workflow: "Gameplay", steps: [
        "Place Mora at (145, 194) and link her instance to the mora contact. Give her a greeting and a brief request to find the missing ledger.",
        "Add an optional charcoal rubbing along the route. Use a district-entered rule and a Field notes HUD for an extra clue.",
      ], check: "Press E near Mora and verify that her dialogue gives a reason to follow Bone Path." },
      { title: "Recover the ledger", workflow: "Gameplay", steps: [
        "Place the ledger at (840, 187) near Drowned Cairn. In Missions, start Find the missing ledger at Mora and point it at the ledger.",
        "Start Bring the ledger to Mora at the ledger, set Mora as its target, and require the first mission. Offer the choice to speak the names or seal them.",
      ], check: "The turn-in stays locked until the player recovers the ledger." },
      { title: "Verify both outcomes", workflow: "Playtest", steps: [
        "Use G to save after the discovery and L to reload. Return to Mora in separate runs and try both choices.",
        "After reporting, use the Crossing stone at (1018, 132) and continue to the Far shore at (1100, 154).",
      ], check: "The choice resolves to Names Spoken or Names Sealed, and saved progress can resume.",
      exercise: "Compare the Reed hush audio and the Field notes HUD before and after entering Drowned Bank." },
    ],
  },
};

export function getBuildGuide(id?: HollowmereStarter): BuildGuide | undefined {
  return id && Object.hasOwn(guides, id) ? guides[id] : undefined;
}
