import { drawRegion } from "./atlas";
import type { Pose, Rig, RigKey, XY } from "./data";

const zero = { x: 0, y: 0 },
  one = { x: 1, y: 1 };
export function poseAt(rest: Pose, keys: RigKey[], time: number): Required<Pose> {
  const pose = (k?: RigKey) => ({
    position: k?.position ?? rest.position ?? zero,
    scale: k?.scale ?? rest.scale ?? one,
    rotation_degrees: k?.rotation_degrees ?? rest.rotation_degrees ?? 0,
  });
  const end = keys.findIndex((k) => k.time >= time);
  if (end <= 0) return pose(keys[end === 0 ? 0 : keys.length - 1]);
  const a = pose(keys[end - 1]),
    b = pose(keys[end]),
    t = (time - keys[end - 1].time) / (keys[end].time - keys[end - 1].time);
  const vec = (a: XY, b: XY) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  const delta = ((((b.rotation_degrees - a.rotation_degrees + 180) % 360) + 360) % 360) - 180;
  return {
    position: vec(a.position, b.position),
    scale: vec(a.scale, b.scale),
    rotation_degrees: a.rotation_degrees + delta * t,
  };
}
export function posedParts(rig: Rig, clip: string, seconds: number) {
  const tracks = rig.clips[clip]?.tracks ?? {};
  const matrices = new Map<string, DOMMatrix>();
  const bones = new Map(rig.bones.map((b) => [b.id, b]));
  const matrix = (id: string, seen = new Set<string>()): DOMMatrix => {
    const cached = matrices.get(id);
    if (cached) return cached;
    const bone = bones.get(id);
    if (!bone || seen.has(id)) return new DOMMatrix();
    seen.add(id);
    const p = poseAt(bone, tracks[id] ?? [], seconds);
    const m = (bone.parent ? matrix(bone.parent, seen) : new DOMMatrix())
      .translate(p.position.x, p.position.y)
      .rotate(p.rotation_degrees)
      .scale(p.scale.x, p.scale.y);
    matrices.set(id, m);
    return m;
  };
  return [...rig.parts].sort((a, b) => a.layer - b.layer).map((part) => ({ part, m: matrix(part.bone) }));
}
export function drawRig(
  ctx: CanvasRenderingContext2D,
  rig: Rig,
  clip: string,
  seconds: number,
  images: Map<string, HTMLImageElement>,
) {
  for (const { part: p, m } of posedParts(rig, clip, seconds)) {
    const im = images.get(p.texture);
    if (!im) continue;
    ctx.save();
    ctx.transform(m.a, m.b, m.c, m.d, m.e, m.f);
    const r = p.region;
    drawRegion(ctx, im, r, -p.pivot.x * p.size.x, -p.pivot.y * p.size.y, p.size.x, p.size.y);
    ctx.restore();
  }
}
