import type { Level } from "./data";
import type { MechanicField } from "./advancedMechanics";
import type { PlacedDefinition } from "./placedMechanics";
import type { MechanicSetup } from "./ruleData";

const numeric=(id:string,label:string,initial:number,min:number,max:number,step=1):MechanicField=>
  ({id,label,initial,min,max,step});
const text=(id:string,label:string,initial:string):MechanicField=>({id,label,initial});
const powerLink:MechanicSetup={kind:"optional",text:"Add a Circuit Switch or Light Receiver and use its scene ID in Power Input IDs. You can also Shift-click the source from the selected piece in Scene."};
const motionArt:MechanicSetup={kind:"optional",text:"A built-in solid platform and any connecting cable are visible during play."};
const interact:MechanicSetup={kind:"controls",text:"With manual power, stand beside the piece and press E or the gamepad West button."};

export function puzzleMechanics(doc: Level, topDown: boolean): PlacedDefinition[] {
  const stages=doc.mechanics?.stages??[];
  const switchId=stages.find(row=>row.kind==="puzzle-switch")?.id??"manual";
  const receiverId=stages.find(row=>row.kind==="puzzle-receiver")?.id;
  const input=(initial= switchId)=>[
    text("powerInput","Power input IDs",initial),
    text("signalMode","Power input mode","all"),
  ];
  const angle=(id:string,label:string,initial:number)=>numeric(id,label,initial,-180,180);
  const time=(initial:number)=>numeric("duration","Travel time (s)",initial,.05,20,.05);
  const swing=(length:number,arc:number,period:number)=>[
    numeric("length","Rope length (px)",length,8,800),
    numeric("arc","Swing angle (°)",arc,1,85),
    numeric("period","Swing period (s)",period,.25,30,.1),
    ...input(),
  ];
  const spawnY=doc.objects.find(row=>row.kind==="spawn")?.y??doc.height*.5;
  const pulleyTravel=spawnY>76?-64:Math.max(0,Math.min(64,doc.height-spawnY-14));
  return [
    {kind:"puzzle-hinge",name:"Hinge",width:46,height:8,group:"Physics puzzles",
      help:"Pivot a solid arm around its left edge. Press Interact for manual operation or connect a power source by ID.",
      setup:[{kind:"setup",text:"Put the marker’s left edge at the pivot. Leave the arm enough room to sweep between its rest and powered angles."},
        interact,powerLink,motionArt],
      fields:[angle("restAngle","Rest angle (°)",0),angle("activeAngle","Powered angle (°)",-75),time(.6),...input()]},
    {kind:"puzzle-rope",name:"Rope and suspended platform",width:22,height:8,group:"Physics puzzles",
      help:"Hang a small platform from a swinging rope. Add a switch ID to control when it swings.",
      setup:[{kind:"setup",text:"Place the marker at the bottom of the swing. Rope Length sets the anchor above it. Leave clearance through the configured swing arc."},
        powerLink,motionArt],
      fields:swing(56,35,2.4)},
    {kind:"puzzle-spring",name:"Spring",width:28,height:12,group:"Physics puzzles",
      help:topDown?"Launch the player in the specified direction on contact.":"Launch the player upward on contact.",
      setup:[{kind:"setup",text:topDown?"Place the spring on a walkable route and set the launch angle toward a clear landing.":
        "Place the spring where the player’s feet will touch it. Leave overhead clearance for the launch."},
        {kind:"optional",text:"A built-in spring marker appears in play. To add a sound, import audio and play it from a spring activation rule."}],
      fields:[numeric("strength","Launch speed (px/s)",360,1,2000),...(topDown?[angle("launchAngle","Launch angle (°)",0)]:[])]},
    {kind:"puzzle-bridge",name:"Drawbridge",width:72,height:8,group:"Physics puzzles",
      help:"Lower a raised bridge to make a walkable crossing. Add a switch and use its ID as the power input.",
      setup:[{kind:"setup",text:"Align the bridge’s left edge with one bank and its lowered end with the other. Leave room for it to rise."},
        interact,powerLink,motionArt],
      fields:[angle("restAngle","Raised angle (°)",-65),angle("activeAngle","Lowered angle (°)",0),time(1),...input()]},
    {kind:"puzzle-swing",name:"Swinging platform",width:54,height:10,group:"Physics puzzles",
      help:"Cross a gap on a suspended platform that swings. Connect a switch to stop and start it.",
      setup:[{kind:"setup",text:"Position the deck below its anchor. Choose a rope length and swing arc that reach both landings without hitting solid terrain."},
        powerLink,motionArt],
      fields:swing(76,42,3)},
    {kind:"puzzle-pulley",name:"Pulley platform",width:38,height:10,group:"Physics puzzles",
      help:"Move a platform between two positions with a cable. Keep both endpoints inside the room.",
      setup:[{kind:"setup",text:"Position the platform at its starting landing and drag its endpoint to another landing. Keep the entire path inside the room and clear of solids."},
        interact,powerLink,motionArt],
      fields:[numeric("travelX","Travel X (px)",0,-2000,2000),numeric("travelY","Travel Y (px)",pulleyTravel,-2000,2000),
        time(1.5),...input()]},
    {kind:"puzzle-switch",name:"Circuit switch",width:18,height:18,group:"Physics puzzles",
      help:"Use Interact to toggle power. Use this switch's ID in the power inputs of another puzzle piece.",
      setup:[{kind:"setup",text:"Add a powered gate, drawbridge, or other device. Enter this switch’s scene ID in the device’s Power Input IDs or connect the pieces by Shift-clicking in Scene."},
        {kind:"controls",text:"Use E or the gamepad West button beside the switch."},
        {kind:"optional",text:"The built-in switch marker changes appearance when powered."}]},
    {kind:"puzzle-device",name:"Powered gate",width:16,height:48,group:"Physics puzzles",
      help:"Open a gate when it receives power. Separate multiple input IDs with commas and set the mode to all or any.",
      setup:[{kind:"setup",text:"Place the gate across an existing passage. Connect a Circuit Switch or Light Receiver by scene ID, or set Power Input IDs to manual to operate the gate with Interact."},
        {kind:"optional",text:"Use comma-separated source IDs and choose all or any to combine signals."},
        {kind:"optional",text:"The built-in gate becomes translucent when it opens."}],
      fields:input(receiverId??switchId)},
    {kind:"puzzle-emitter",name:"Light emitter",width:16,height:16,group:"Physics puzzles",
      help:"Send a beam toward a mirror or receiver. Use manual power to start the emitter on.",
      setup:[{kind:"setup",text:"Place a Light Receiver where the beam should land. Set the beam direction and range, then clear walls from its path."},
        {kind:"optional",text:"Place a Rotatable Mirror to bend the beam around obstructions, or link a Circuit Switch to control the emitter."},
        {kind:"optional",text:"The marker and emitted beam use built-in visuals."}],
      fields:[angle("angle","Beam angle (°)",0),numeric("beamRange","Beam range (px)",480,8,4000),...input("manual")]},
    {kind:"puzzle-mirror",name:"Rotatable mirror",width:28,height:6,group:"Physics puzzles",
      help:"Use Interact to rotate the mirror and redirect a beam toward a receiver.",
      setup:[{kind:"setup",text:"Place the mirror in a Light Emitter’s beam. Put a Light Receiver along the intended reflection and keep that route clear."},
        {kind:"controls",text:"Press E or the gamepad West button beside the mirror to rotate it."},
        {kind:"optional",text:"The built-in mirror marker rotates with the reflective angle."}],
      fields:[angle("angle","Mirror angle (°)",45),numeric("turn","Turn per interaction (°)",45,1,180)]},
    {kind:"puzzle-receiver",name:"Light receiver",width:18,height:18,group:"Physics puzzles",
      help:"Turn a beam into a power signal. Use this receiver's ID as the power input on a gate or platform.",
      setup:[{kind:"setup",text:"Place a Light Emitter and aim its direct or reflected beam at this receiver. Use the receiver’s scene ID as the Power Input of the gate or platform it should control."},
        {kind:"optional",text:"The built-in receiver marker changes appearance when illuminated."}]},
  ];
}
