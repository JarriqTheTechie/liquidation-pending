import { transform, type Level, type Obj, type SceneName, type XY } from "./data";
import type { Frame, StoryRoom } from "./storyData";
import {colliderLabel} from "./roomPhysics";

const mechanicKinds = ["enemy","prop","physical-object","socket","surface","feature","power-up","stage"] as const;
export type MechanicSelection = { kind: typeof mechanicKinds[number]; id: string };
export type ViewportSelection =
  | { kind: "object"; id: string }
  | { kind: "entity"; index: number }
  | { kind: "collider"; index: number }
  | { kind: "render-light"; index: number }
  | { kind: "camera" }
  | { kind: "shot" | "light" | "interaction" | "crossing" | "target" | "pickup"; id: string }
  | MechanicSelection;

export function mechanicRows(level: Level, kind: MechanicSelection["kind"]) {
  const mechanics=level.mechanics;
  if(!mechanics) return;
  return {enemy:mechanics.enemies,prop:mechanics.props,"physical-object":mechanics.objects,
    socket:mechanics.sockets,surface:mechanics.surfaces,feature:mechanics.features,
    "power-up":mechanics.player?.powerUps,stage:mechanics.stages}[kind];
}

export function mechanicTarget(level: Level, item: MechanicSelection) {
  return mechanicRows(level,item.kind)?.find(row=>row.id===item.id);
}

export function isMechanicItem(item: ViewportSelection | null | undefined): item is MechanicSelection {
  return !!item && (mechanicKinds as readonly string[]).includes(item.kind);
}

function sceneItemRecord(level: Level, item: ViewportSelection, story?: StoryRoom): SceneName | undefined {
  if (isMechanicItem(item)) return mechanicTarget(level,item);
  switch (item.kind) {
    case "entity": return level.world2d.entities[item.index];
    case "collider": return level.world2d.colliders?.[item.index];
    case "object": return level.objects.find(row=>row.id===item.id);
    case "shot": return story?.camera?.shots?.find(row=>row.id===item.id);
    case "light": return story?.lighting?.lights?.find(row=>row.id===item.id);
    case "interaction": return story?.interactions?.find(row=>row.id===item.id);
    case "crossing": return story?.depth?.crossings?.find(row=>row.id===item.id);
    case "target": return story?.shooting?.targets?.find(row=>row.id===item.id);
    case "pickup": return story?.shooting?.pickups?.find(row=>row.id===item.id);
    case "camera": return undefined;
  }
}

export function sceneItemDisplayName(level: Level, item: ViewportSelection, story?: StoryRoom) {
  if(item.kind==="render-light")return level.world2d.rendering?.lights?.[item.index]?.name;
  return sceneItemRecord(level,item,story)?.displayName;
}

export const canRenameViewportItem=(item:ViewportSelection)=>item.kind!=="camera"&&item.kind!=="render-light";

export function setSceneItemDisplayName(level: Level, item: ViewportSelection, name: string, story?: StoryRoom) {
  const row=sceneItemRecord(level,item,story);
  if (!row) throw Error("Select a placed object to rename.");
  const trimmed=name.trim();
  if (trimmed) row.displayName=trimmed;
  else delete row.displayName;
}

export type ViewportLayers = { art: boolean; logic: boolean; collision: boolean };
export type ViewportCamera = { center: XY; z: number };
export type ViewportTransform = "move" | "rotate" | "scale";
export const VIEWPORT_ASSET_TYPE = "application/x-liquidation-asset";

export function sameViewportItem(a: ViewportSelection | null | undefined, b: ViewportSelection) {
  return a?.kind === b.kind && ("id" in a && "id" in b ? a.id === b.id :
    "index" in a && "index" in b ? a.index === b.index : b.kind === "camera");
}

const rectangularKinds = new Set(["solid", "oneway", "hazard", "lift", "door", "zone", "switch", "plate"]);
const blockingKinds = new Set(["solid", "oneway", "hazard", "lift", "door"]);

export function objectFrame(object: Obj): Frame {
  const width = object.width ?? (object.kind === "goal" ? 64 : object.kind === "checkpoint" ? 16 : object.kind === "beetle" ? 24 : 20);
  const height = object.height ?? (object.kind === "goal" ? 96 : object.kind === "checkpoint" ? 50 : object.kind === "spawn" ? 32 : 24);
  const x = rectangularKinds.has(object.kind) ? object.x : object.x - width / 2;
  const y = rectangularKinds.has(object.kind) ? object.y : object.y -
    (["goal", "checkpoint"].includes(object.kind) ? height : height / 2);
  return {x, y, width, height};
}

export function objectLayer(object: Obj): "logic" | "collision" {
  return blockingKinds.has(object.kind) && object.kind !== "door" ? "collision" : "logic";
}

export function containsFrame(frame: Frame, point: XY, padding = 0) {
  return point.x >= frame.x - padding && point.y >= frame.y - padding &&
    point.x <= frame.x + frame.width + padding && point.y <= frame.y + frame.height + padding;
}

type OverlayShape =
  | {kind:"polygon";points:XY[]}
  | { kind: "rect"; frame: Frame; edge?: boolean }
  | { kind: "circle"; center: XY; radius: number; marker?: boolean };

export type ViewportOverlay = {
  item: ViewportSelection;
  shape: OverlayShape;
  label: string;
  color: string;
  matrix?: DOMMatrix;
};

export function viewportOverlays(level: Level, story: StoryRoom | undefined, layers: ViewportLayers): ViewportOverlay[] {
  const result: ViewportOverlay[] = [];
  if (layers.collision) {
    const colliders = level.world2d.colliders ?? [];
    for (const [index,collider] of colliders.entries()) {
      const { shape } = collider;
      const outline=shape.kind==="capsule"?Array.from({length:34},(_,n)=>{
        const top=n<17,angle=top?Math.PI+n*Math.PI/16:(n-17)*Math.PI/16;
        return {x:Math.cos(angle)*shape.radius,y:(top?-1:1)*(shape.height/2-shape.radius)+Math.sin(angle)*shape.radius};
      }):"points" in shape?shape.points:undefined;
      result.push({item: {kind: "collider", index}, label: colliderLabel(level,index),
        color: collider.sensor ? "#87dbbf" : "#f6b480", matrix: transform(level, collider.transform),
        shape: outline?{kind:"polygon",points:outline}:shape.kind === "box"
          ? {kind: "rect", frame: {x: -shape.width / 2, y: -shape.height / 2, width: shape.width, height: shape.height}}
          : {kind: "circle", center: {x: 0, y: 0}, radius: "radius" in shape?shape.radius:0}});
    }
  }
  if (!layers.logic) return result;
  function rectangle(item: ViewportSelection, frame: Frame, color: string, label: string, edge = false) {
    result.push({item, shape: {kind: "rect", frame, edge}, color, label});
  }
  function marker(item: ViewportSelection, center: XY, radius: number, color: string, label: string) {
    result.push({item, shape: {kind: "circle", center, radius, marker: true}, color, label});
  }
  for(const [index,light] of (level.world2d.rendering?.lights??[]).entries())
    marker({kind:"render-light",index},light.position,light.radius,"#ffdf97",light.name);
  for (const enemy of level.mechanics?.enemies ?? []) rectangle({kind:"enemy", id:enemy.id},
    {x:enemy.x-10,y:enemy.y-10,width:20,height:20}, enemy.behavior==="follow"||enemy.behavior==="escort"?"#88d9a8":"#e49184", enemy.displayName??enemy.id);
  for (const prop of level.mechanics?.props ?? []) rectangle({kind:"prop", id:prop.id},
    prop, "#ffd184", prop.displayName??prop.id);
  for(const prop of level.mechanics?.objects??[]) rectangle({kind:"physical-object",id:prop.id},prop,"#ffd184",prop.displayName??prop.id);
  for(const socket of level.mechanics?.sockets??[]) rectangle({kind:"socket",id:socket.id},socket,"#e9a8ff",socket.displayName??socket.id);
  for(const surface of level.mechanics?.surfaces??[]) rectangle({kind:"surface",id:surface.id},surface,"#79cee4",surface.displayName??surface.id);
  for(const feature of level.mechanics?.features??[]) rectangle({kind:"feature",id:feature.id},feature,"#a9d890",feature.displayName??feature.label??feature.id);
  for(const stage of level.mechanics?.stages??[]) rectangle({kind:"stage",id:stage.id},stage,"#8dbdff",stage.displayName??stage.label??stage.id);
  for(const powerUp of level.mechanics?.player?.powerUps??[]) marker({kind:"power-up",id:powerUp.id},powerUp,powerUp.radius??20,"#a9ed8a",powerUp.displayName??powerUp.id);
  if (!story) return result;
  const { camera, lighting, interactions, depth, shooting } = story;
  if (camera) rectangle({kind: "camera"}, {
    x: camera.x ?? 0, y: camera.y ?? 0, width: camera.width ?? level.width-(camera.x??0), height: camera.height ?? level.height-(camera.y??0),
  }, "#92c3ff", "Camera", true);
  for (const shot of camera?.shots ?? []) rectangle({kind: "shot", id: shot.id}, shot, "#93e0e2", shot.displayName??shot.id, true);
  for (const light of lighting?.lights ?? []) marker({kind: "light", id: light.id}, light, light.radius, "#f7cd73", light.displayName??light.id);
  for (const interaction of interactions ?? []) {
    const path = depth?.interactions?.[interaction.id];
    marker({kind: "interaction", id: interaction.id}, interaction, interaction.radius ?? 40, "#e2a3ff",
      (interaction.displayName ?? interaction.label ?? interaction.id) + (path ? ` · ${path}` : ""));
  }
  for (const crossing of depth?.crossings ?? []) {
    const item = {kind: "crossing", id: crossing.id} as const;
    marker(item, crossing.near, crossing.radius ?? 40, "#ffe386", `Near · ${crossing.displayName || crossing.label || crossing.id}`);
    marker(item, crossing.far, crossing.radius ?? 40, "#84e9ed", `Far · ${crossing.displayName || crossing.label || crossing.id}`);
  }
  for (const target of shooting?.targets ?? []) rectangle({kind: "target", id: target.id}, {
    ...target, x: target.x - target.width / 2, y: target.y - target.height / 2,
  }, "#ffb19c", `${target.displayName??target.id} · ${target.path ?? "both"}`);
  for (const pickup of shooting?.pickups ?? []) marker({kind: "pickup", id: pickup.id}, pickup, pickup.radius ?? 32,
    "#b2fa83", `${pickup.displayName??pickup.id} · ${pickup.path ?? "both"}`);
  return result;
}

export function overlayHit(overlay: ViewportOverlay, world: XY, zoom: number) {
  const { shape, matrix } = overlay;
  const point = matrix ? matrix.inverse().transformPoint(world) : world;
  const padding = 6 / zoom;
  if(shape.kind==="polygon"){
    let inside=false;
    for(let i=0,j=shape.points.length-1;i<shape.points.length;j=i++){
      const a=shape.points[i],b=shape.points[j];
      if((a.y>point.y)!==(b.y>point.y) && point.x < (b.x-a.x)*(point.y-a.y)/(b.y-a.y)+a.x)inside=!inside;
    }
    return inside;
  }
  if (shape.kind === "circle") {
    const distance = Math.hypot(point.x - shape.center.x, point.y - shape.center.y);
    return shape.marker ? distance <= padding * 1.5 || Math.abs(distance - shape.radius) <= padding : distance <= shape.radius;
  }
  const { frame } = shape;
  if (!shape.edge) return containsFrame(frame, point);
  return containsFrame(frame, point, padding) && !containsFrame(frame, point, -padding);
}

export function overlayCorners(overlay: ViewportOverlay): XY[] {
  const { shape, matrix } = overlay;
  if(shape.kind==="polygon")return matrix?shape.points.map(p=>matrix.transformPoint(p)):shape.points;
  const box = shape.kind === "rect" ? shape.frame : {
    x: shape.center.x - shape.radius, y: shape.center.y - shape.radius, width: 2 * shape.radius, height: 2 * shape.radius,
  };
  const corners = [{x: box.x, y: box.y}, {x: box.x + box.width, y: box.y},
    {x: box.x + box.width, y: box.y + box.height}, {x: box.x, y: box.y + box.height}];
  return matrix ? corners.map(corner => matrix.transformPoint(corner)) : corners;
}
