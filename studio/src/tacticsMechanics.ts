import type {Level} from "./data";
import type {MechanicField} from "./advancedMechanics";
import type {PlacedDefinition} from "./placedMechanics";
import type {MechanicSetup} from "./ruleData";

const number = (id: string, label: string, initial: number, min: number, max: number, step: number): MechanicField =>
  ({id, label, initial, min, max, step, whole: step === 1});
const combat = "Health & combat";
const tactics = "Tactics & board games";
const opponent:MechanicSetup={kind:"setup",text:"Place a hostile room enemy with positive contact damage to test this defense."};

export function tacticsMechanics(doc: Level, _topDown: boolean): PlacedDefinition[] {
  return [
    {kind: "guard", name: "Block incoming attacks", group: combat, singleton: true,
      help: "Hold L to block attacks from room enemies. Each blocked point of damage consumes one point of guard.",
      setup:[opponent,{kind:"controls",text:"Hold L through an incoming hit. Release L to recover guard."},
        {kind:"optional",text:"Combine with Guard Break and Recovery to set the maximum guard and break timing."}],
      fields: [number("reduction", "Damage absorbed (0–1)", 1, 0, 1, .05)]},
    {kind: "timed-parry", name: "Timed parry", group: combat, singleton: true,
      help: "Press L just before impact to deflect one incoming attack without spending guard.",
      setup:[opponent,{kind:"controls",text:"Tap L just before impact. Set Parry Window to tune the timing."},
        {kind:"optional",text:"Add Telegraphed Enemy Attacks to give players a windup cue."}],
      fields: [number("parryWindow", "Parry window (seconds)", .16, 0, 10, .01)]},
    {kind: "guard-break", name: "Guard break and recovery", group: combat, singleton: true,
      help: "Exhausting guard prevents another block until the break timer ends. Release L to recharge before it breaks.",
      setup:[opponent,{kind:"controls",text:"Hold L to block repeated hits until guard runs out. Release L before it breaks to recharge."},
        {kind:"optional",text:"Guard strength and recovery use the built-in combat HUD."}],
      fields: [number("guardCapacity", "Guard capacity", 3, .1, 1000, .1),
        number("guardRecovery", "Points recovered per second", 1, 0, 1000, .1),
        number("breakDuration", "Break duration (seconds)", .8, .01, 60, .01)]},
    {kind: "attack-telegraph", name: "Telegraphed enemy attacks", group: combat, singleton: true,
      help: "Apply attack timing to this room’s hostile NPCs. A gold marker warns during windup and turns red during the hit window.",
      setup:[{kind:"setup",text:"Place a hostile room NPC with positive damage. Walk within its attack reach in Playtest to see the windup and active hit."},
        {kind:"optional",text:"Built-in gold and red markers show windup and the active window."}],
      fields: [number("windup", "Windup (seconds)", .45, 0, 60, .01),
        number("active", "Active window (seconds)", .12, .01, 60, .01),
        number("recovery", "Recovery (seconds)", .6, 0, 60, .01),
        number("reach", "Attack reach (pixels)", 32, 1, 1000, 1)]},
    {kind: "tactics-board", name: "Turn-based tactics board", group: tactics, singleton: true,
      width: Math.min(144, doc.width), height: Math.min(96, doc.height),
      help: "Place a local two-side board. Move or strike until AP runs out, undo pending actions, then commit the turn with Enter. Tab opens the board.",
      setup:[{kind:"controls",text:"Approach the board and press Tab to open it. Click or use arrows to move, Space to strike, Backspace to undo, and Enter to commit."},
        {kind:"optional",text:"The board supplies opposing units in free cells. Add authored Unit and Initiative markers or movement-cost zones to customize it."},
        {kind:"optional",text:"The grid, pieces, and turn HUD use built-in visuals."}],
      fields: [number("columns", "Columns", 6, 2, 16, 1), number("rows", "Rows", 4, 2, 16, 1),
        number("actionPoints", "Action points per turn", 3, 1, 100, 1), number("moveCost", "Default move cost", 1, 1, 100, 1),
        number("attackCost", "Strike cost", 1, 1, 100, 1), number("undoLimit", "Actions available to undo", 8, 0, 100, 1)]},
    {kind: "tactics-unit", name: "Unit and initiative", group: tactics, width: 12, height: 12,
      help: "Center a unit on a free board cell. Higher initiative moves first. Matching sides take allied turns.",
      setup:[{kind:"setup",text:"Place a Tactics Board first. Center this unit on its own walkable cell and assign its side and initiative."},
        {kind:"optional",text:"The board draws a built-in unit marker with the side’s color."}],
      fields: [{id: "side", label: "Side", initial: "blue"}, number("initiative", "Initiative", 10, -1000, 1000, 1),
        number("health", "Health", 3, 1, 1000, 1), number("actionPoints", "AP override (0 uses board)", 0, 0, 100, 1)]},
    {kind: "movement-cost", name: "Grid movement cost", group: tactics, width: 24, height: 24,
      help: "Cover board cell centers to change their entry cost. A cost of zero blocks the cells.",
      setup:[{kind:"setup",text:"Place a Tactics Board first. Cover the centers of the cells you want to modify. Use cost 0 on unoccupied cells to block them."},
        {kind:"optional",text:"The board marks movement-cost terrain using its built-in grid visuals."}],
      fields: [number("cost", "Entry cost (AP)", 2, 0, 100, 1)]},
  ];
}
