import { useEffect, useRef } from "react";
import {drawRegion} from "./atlas";
import {drawPolygon} from "./polygonArt";
import {drawRig} from "./rig";
import { transform, smooth, tilePalette,type ArtProfile,type Rig,type Level } from "./data";
import { viewportOverlays } from "./viewportItems";

const paint: Record<string, string> = {
  door: "#7ecaf0",
  arrival: "#f0d38b",
  pickup: "#fbba89",
  spawn: "#c4f4a6",
  goal: "#ffd578",
  hazard: "#ff8769",
  zone: "#83c6ae",
  switch: "#a9a4d1",
  plate: "#98b2d9",
  checkpoint: "#77cbe5",
  solid: "#9b8576",
  oneway: "#aabbb6",
  lift: "#9bd9b7",
  chime: "#ffd87b",
  beetle: "#f4a288",
};

export function MiniMap({
  doc,
  urls,
  highlights,profile,rigs,objectFillOpacity = 1,
  allowed,
  pick,
}: {
  doc?: Level;
  urls?: Record<string, string>;
  highlights?: string[];
  objectFillOpacity?: number;
  profile?:ArtProfile;rigs?:Record<string,Rig>;
  allowed?: string[];
  pick?: (id: string) => void;
}) {
  const el = useRef<HTMLCanvasElement>(null);
  function markers(level: Level) {
    return viewportOverlays(level, undefined, {logic:true,art:false,collision:false}).flatMap(({item,shape,color}) =>
      "id" in item && shape.kind!=="polygon" ? [{id:item.id,color,...(shape.kind==="rect" ? shape.frame : {
        x:shape.center.x-shape.radius, y:shape.center.y-shape.radius, width:shape.radius*2, height:shape.radius*2,
      })}] : []);
  }
  useEffect(() => {
    const canvas = el.current,
      ctx = canvas?.getContext("2d");
    if (!canvas || !ctx || !doc) return;
    let active = true;
    const map = doc,
      assetImages = new Map<string, HTMLImageElement>();
    function render() {
      if (!ctx || !canvas || !active) return;
      const s = Math.min((canvas.width - 16) / map.width, (canvas.height - 16) / map.height);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.setTransform(s, 0, 0, s, (canvas.width - map.width * s) / 2, (canvas.height - map.height * s) / 2);
      ctx.imageSmoothingEnabled = smooth(profile);
      ctx.fillStyle = "#365054";
      ctx.fillRect(0, 0, map.width, map.height);
      for (const n of [...map.world2d.entities].sort((a, b) => (a.layer ?? 0) - (b.layer ?? 0))) {
        if (n.visible === false) continue;
        const m = transform(map, n.transform);
        ctx.save();
        ctx.imageSmoothingEnabled=smooth(profile,n.sampling);
        ctx.globalAlpha=n.opacity??1;
        ctx.transform(m.a, m.b, m.c, m.d, m.e, m.f);
        if (n.tileset && n.rows) {
          const ts = n.tileset,
            im = assetImages.get(ts.texture),palette=tilePalette(ts.tiles);
          for (const [y, row] of n.rows.entries())
            for (const [x, id] of row.entries()) {
              const tile = palette.get(id);
              if (!tile) continue;
              const { region: r } = tile,
                dx = x * ts.tile_width,
                dy = y * ts.tile_height;
              if (im) drawRegion(ctx,im,r,dx,dy,ts.tile_width,ts.tile_height);
              else {
                ctx.fillStyle =
                  tile.collision === "empty" ? "#4d6765" : tile.collision === "top" ? "#beaa83" : "#94ab91";
                ctx.fillRect(dx, dy, ts.tile_width, ts.tile_height);
              }
            }
        } else if(n.kind==="rig" && n.rig && rigs?.[n.rig]) {
          ctx.scale(n.flip_x ? -1 : 1,n.flip_y ? -1 : 1);
          drawRig(ctx,rigs[n.rig],n.initial_clip??"",0,assetImages);
        } else if (n.kind === "sprite" && n.texture) {
          const im = assetImages.get(n.texture),
            r = n.clips?.[n.initial_clip ?? ""]?.frames[0]?.region??n.region;
          if (im) {
            const w = n.size?.x ?? r?.width ?? im.width,
              h = n.size?.y ?? r?.height ?? im.height;
            ctx.translate(-w*(n.pivot?.x??.5),-h*(n.pivot?.y??.5));
            if(n.polygon)drawPolygon(ctx,im,r,n.polygon,w,h);
            else drawRegion(
              ctx,im,r,
              0,0,
              w,
              h,
            );
          }
        }
        if (n.kind === "sprite" && n.name && highlights?.includes(n.name)) {
          const w = n.size?.x ?? n.region?.width ?? 12,
            h = n.size?.y ?? n.region?.height ?? 12;
          ctx.strokeStyle = "#d1ffe0";
          ctx.lineWidth = 2 / s;
          ctx.strokeRect(-w * (n.pivot?.x ?? 0.5), -h * (n.pivot?.y ?? 0.5), w, h);
        }
        ctx.restore();
      }
      for (const o of map.objects) {
        ctx.globalAlpha = o.width && o.height ? objectFillOpacity : 1;
        ctx.fillStyle = paint[o.kind] ?? "#e2e6d0";
        if (o.width && o.height) ctx.fillRect(o.x, o.y, o.width, o.height);
        else {
          ctx.beginPath();
          ctx.arc(o.x, o.y, Math.max(4, 2 / s), 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.globalAlpha = 1;
        if (highlights?.includes(o.id)) {
          const x = o.width ? o.x : o.x - 5,
            y = o.height ? o.y : o.y - 5;
          ctx.strokeStyle = "#d1ffe0";
          ctx.lineWidth = 2.5 / s;
          ctx.strokeRect(x - 3 / s, y - 3 / s, (o.width ?? 10) + 6 / s, (o.height ?? 10) + 6 / s);
        }
      }
      for (const marker of markers(map)) {
        ctx.strokeStyle = highlights?.includes(marker.id) ? "#d1ffe0" : marker.color;
        ctx.lineWidth = (highlights?.includes(marker.id) ? 2 : 1) / s;
        ctx.strokeRect(marker.x, marker.y, marker.width, marker.height);
      }
    }
    render();
    const needed = new Set(
      doc.world2d.entities.flatMap((n) => [n.texture, n.tileset?.texture,...(rigs?.[n.rig??""]?.parts.map(p=>p.texture)??[])]).filter((v): v is string => !!v),
    );
    for (const key of needed) {
      if (!urls?.[key]) continue;
      const im = new Image();
      im.onload = () => {
        assetImages.set(key, im);
        render();
      };
      im.src = urls[key];
    }
    return () => {
      active = false;
    };
  }, [doc, urls, highlights,profile,rigs,objectFillOpacity]);
  return doc ? (
    <figure>
      <canvas
        ref={el}
        width={520}
        height={240}
        style={{ imageRendering: smooth(profile) ? "auto" : "pixelated" }}
        aria-label={"Map preview of " + doc.name}
        onClick={
          pick
            ? (evt) => {
                const box = evt.currentTarget.getBoundingClientRect(),
                  s = Math.min(504 / doc.width, 224 / doc.height);
                const x = (((evt.clientX - box.left) * 520) / box.width - (520 - doc.width * s) / 2) / s;
                const y = (((evt.clientY - box.top) * 240) / box.height - (240 - doc.height * s) / 2) / s;
                const sprites = doc.world2d.entities.flatMap((n) => {
                  if (!n.name || !["sprite","rig"].includes(n.kind)) return [];
                  const world = transform(doc, n.transform);
                  return [{ id: n.name, x: world.e, y: world.f, width: 0, height: 0 }];
                });
                const ranked = [...doc.objects, ...sprites, ...markers(doc)]
                  .filter((o) => !allowed || allowed.includes(o.id))
                  .map((o) => {
                    const dx = o.width ? Math.max(o.x - x, 0, x - o.x - o.width) : x - o.x,
                      dy = o.height ? Math.max(o.y - y, 0, y - o.y - o.height) : y - o.y;
                    return { id: o.id, dist: Math.hypot(dx, dy), area: (o.width ?? 1) * (o.height ?? 1) };
                  })
                  .filter((o) => o.dist * s <= 9)
                  .sort((a, b) => a.dist - b.dist || a.area - b.area);
                if (ranked[0]) pick(ranked[0].id);
              }
            : undefined
        }
      />
      <figcaption>
        {doc.width} × {doc.height} px · {doc.objects.length} objects
      </figcaption>
    </figure>
  ) : (
    <div className="no-map">New room</div>
  );
}
