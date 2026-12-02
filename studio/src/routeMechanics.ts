import type { Level } from "./data";
import type { MechanicField } from "./advancedMechanics";
import type { PlacedDefinition } from "./placedMechanics";
import type { MechanicSetup } from "./ruleData";

const units = (id: string, label: string, initial: number, min = 1): MechanicField =>
  ({id, label, initial, min, whole: true});
const text = (id: string, label: string, initial: string): MechanicField =>
  ({id, label, initial});
const routeStops: MechanicSetup = {kind:"controls",text:"Select the route in Scene to drag its numbered stops. Shift-click to add a stop. A route uses at least two waypoints."};
const routeArt: MechanicSetup = {kind:"optional",text:"A built-in platform marker follows the route. Add scenery around its travel path to match the room."};
const markerArt: MechanicSetup = {kind:"optional",text:"The built-in marker shows the traversal area. Add matching scenery for the room’s final artwork."};

export function routeMechanics(doc: Level, topDown: boolean): PlacedDefinition[] {
  const span = Math.max(12, Math.round(Math.min(112, doc.width / 4)));
  const rise = Math.max(12, Math.round(Math.min(100, doc.height / 4)));
  const travelFields = (waypoints: string, speed: number): MechanicField[] => [
    units("speed", "Travel speed", speed),
    text("waypoints", "Waypoints", waypoints),
    text("mode", "End behavior", "ping-pong"),
  ];
  const waypointHelp = "Write x,y,wait,next/alternate for each stop and separate stops with semicolons. Positions are offsets from the marker. Wait is in seconds. Destinations use stop numbers starting at 1. Modes are ping-pong, loop, and once.";
  const branch = [Math.round(span / 2), Math.round(rise / 2), ".5", "1"].join(",");
  const routes: PlacedDefinition[] = [
    {
      kind: "waypoint-route", name: "Waypoint route", group: "Routes & vehicles",
      width: 30, height: 12,
      help: "Move between timed stops. Hold Left near a branching stop to choose its alternate. " + waypointHelp,
      setup:[routeStops,{kind:"setup",text:"Keep the full platform path clear. Configure any branching destinations by stop number."},
        routeArt],
      fields: travelFields(["0,0,.5,2/3", [span, 0, ".5", "1"].join(","), branch].join(";"), 82),
    },
    {
      kind: "vehicle", name: "Boardable vehicle", group: "Routes & vehicles", width: 34, height: 16,
      help: "Use Board or exit beside the vehicle to ride or get off. " + waypointHelp,
      setup:[routeStops,{kind:"setup",text:"Put the first stop within reach of the player. Press Q next to the vehicle to board or exit."},
        {kind:"optional",text:"A built-in vehicle marker is visible during play."}],
      fields: travelFields("0,0,.8;" + [span, 0, ".8"].join(","), 88),
    },
    {
      kind: "camera-rail", name: "Camera rail", group: "Routes & vehicles",
      width: Math.min(210, doc.width), height: Math.min(110, doc.height),
      help: "Follow the player along a fixed line while they travel inside the rail area. The endpoint is relative to the center of the marker.",
      setup:[{kind:"setup",text:"Cover the walkable area that should activate the rail. Drag its endpoint away from the marker center."},
        {kind:"optional",text:"Adjust camera offsets to keep the subject framed as the player moves along the rail."},
        {kind:"optional",text:"The field and rail line have built-in guides."}],
      fields: [units("endX", "Rail offset X", span, -doc.width),
        units("endY", "Rail offset Y", 0, -doc.height),
        units("offsetX", "Camera offset X", 0, -doc.width),
        units("offsetY", "Camera offset Y", 0, -doc.height)],
    },
  ];
  if (topDown) return routes;
  return [
    ...routes,
    {
      kind: "elevator", name: "Elevator", group: "Routes & vehicles", width: 42, height: 12,
      help: "Stand on the deck or use Board or exit nearby to ride between landings. " + waypointHelp,
      setup:[routeStops,{kind:"setup",text:"Place the stops by walkable landings and leave the full shaft clear of solid terrain. Stand on the deck or press Q nearby."},routeArt],
      fields: travelFields("0,0,.8;" + [0, -rise, ".8"].join(","), 62),
    },
    {
      kind: "ladder", name: "Climbable ladder", group: "Traversal", width: 18, height: rise,
      help: "Place the ladder through an opening in the level. Hold Up or Down to climb and press Jump or Q to leave.",
      setup:[{kind:"setup",text:"Place the ladder in an opening and leave walkable access at both ends. Hold Up or Down to climb and use Jump or Q to leave."},
        {kind:"optional",text:"The built-in ladder has visible rails and rungs. Choose Graphic for custom PNG or SVG artwork."}],
      fields: [units("speed", "Climb speed", 84)],
    },
    {
      kind: "ledge", name: "Ledge grab and mantle", group: "Traversal", width: 24, height: 22,
      help: "Set the marker at the lip of a solid ledge. Use Grab ledge while airborne nearby, then move up or jump to climb.",
      setup:[{kind:"setup",text:"Add solid ledge geometry and set the top of the marker at the lip. Leave standing room above it. Press Q while airborne nearby, then Up or Jump."},
        markerArt],
      fields: [units("speed", "Mantle speed", 158)],
    },
    {
      kind: "wall-traversal", name: "Wall slide and jump", group: "Traversal", width: 24, height: rise,
      help: "Place the marker beside a solid wall. Hold toward the wall in the air to slide, then press Jump to push away.",
      setup:[{kind:"setup",text:"Put the traversal area beside an existing wall collider. Jump toward the wall, hold that direction to slide, then press Jump to push away."},
        markerArt],
      fields: [units("slideSpeed", "Slide speed", 56), units("jumpX", "Jump away speed", 180),
        units("jumpY", "Jump up speed", 300)],
    },
    {
      kind: "zipline", name: "Zipline", group: "Traversal", width: 24, height: 18,
      help: "Place the start marker at the upper end of the line. Use Ride or release zipline near the start, then repeat that action or jump to let go.",
      setup:[{kind:"setup",text:"Place the marker at an accessible takeoff point and drag the endpoint to a clear landing. Keep the line clear of solid geometry."},
        {kind:"controls",text:"Press Q near the start to ride. Use Jump or Q to release."},
        {kind:"optional",text:"A built-in line shows the route in Scene and during play."}],
      fields: [units("endX", "End offset X", span, -doc.width), units("endY", "End offset Y", Math.round(rise / 2), -doc.height),
        units("speed", "Ride speed", 170)],
    },
    {
      kind: "grapple", name: "Grappling swing", group: "Traversal", width: 18, height: 18,
      help: "Place the anchor above the player. Use Grapple to attach, move left or right to swing, and use Jump or Grapple to release.",
      setup:[{kind:"setup",text:"Put the anchor above the player’s reachable path with clearance for the swing. Set Attach Range so the player can reach it from the approach."},
      {kind:"controls",text:"Press Q or the right shoulder button to attach. Move left or right to swing, and use Jump or Grapple to release."},
        {kind:"optional",text:"Choose separate Anchor and Rope graphics or use the built-in art. The rope image stretches from the anchor to the player while attached."}],
      fields: [units("reach", "Attach range", 142), units("pump", "Swing acceleration", 840)],
    },
  ];
}
