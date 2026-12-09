import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import type { Config, Level, Obj } from "./data";
import { Icon } from "./Icon";

export type WorldMapGraphProps = {
  projectPath: string;
  config: Config;
  documents: Record<string, Level>;
  activeRoomId: string;
  assetURLs: Record<string, string>;
  onSelectRoom: (roomId: string) => void;
  onNewRoom: () => void;
  onSetStartRoom?: (roomId: string) => void;
};

type Point = { x: number; y: number };
type Positions = Record<string, Point>;

type DoorTargetInfo = {
  targetRoom: string;
  targetArrival: string;
};

type DoorEdge = {
  id: string;
  from: string;
  to: string;
  label: string;
  brokenArrival: boolean;
  active: boolean;
  related: boolean;
};

type BrokenLink = {
  id: string;
  fromRoomId: string;
  fromRoomName: string;
  doorLabel: string;
  reason: string;
};

const NODE_W = 212;
const NODE_H = 98;
const COL_GAP = 84;
const ROW_GAP = 38;
const PAD = 28;

function doorTarget(obj: Obj): DoorTargetInfo {
  const raw = obj as Obj & { targetRoom?: string; room?: string; arrival?: string; target?: string };
  const targetRoom = (obj.targetLevel ?? raw.targetRoom ?? raw.room ?? "").trim();
  const targetArrival = (obj.targetArrival ?? raw.arrival ?? raw.target ?? "").trim();
  return { targetRoom, targetArrival };
}

function storageKey(projectPath: string) {
  return "studio:worldmap-layout:" + projectPath;
}

function loadPositions(key: string): Positions {
  try {
    const parsed = JSON.parse(localStorage.getItem(key) ?? "{}") as Positions;
    return Object.fromEntries(
      Object.entries(parsed).filter(
        ([, p]) => p && Number.isFinite(p.x) && Number.isFinite(p.y) && p.x >= 0 && p.y >= 0,
      ),
    );
  } catch {
    return {};
  }
}

function roomThumbnail(doc: Level | undefined, assetURLs: Record<string, string>): string | undefined {
  if (!doc) return undefined;
  const entities = doc.world2d?.entities ?? [];
  const bg = entities.find(
    (e) => e.visible !== false && e.kind === "background" && e.texture && assetURLs[e.texture],
  );
  if (bg?.texture) return assetURLs[bg.texture];
  const anySprite = entities.find((e) => e.visible !== false && e.texture && assetURLs[e.texture]);
  return anySprite?.texture ? assetURLs[anySprite.texture] : undefined;
}

function autoLayout(roomIds: string[], startRoomId: string, edges: { from: string; to: string }[]): Positions {
  const depth = new Map<string, number>();
  const adjacency = new Map<string, string[]>();
  for (const id of roomIds) adjacency.set(id, []);
  for (const edge of edges) {
    if (edge.from === edge.to) continue;
    const list = adjacency.get(edge.from);
    if (list && !list.includes(edge.to)) list.push(edge.to);
  }

  const queue: string[] = [];
  const root = roomIds.includes(startRoomId) ? startRoomId : roomIds[0];
  if (root) {
    depth.set(root, 0);
    queue.push(root);
  }

  while (queue.length > 0) {
    const current = queue.shift()!;
    const d = depth.get(current) ?? 0;
    for (const next of adjacency.get(current) ?? []) {
      if (!depth.has(next)) {
        depth.set(next, d + 1);
        queue.push(next);
      }
    }
  }

  const maxDepth = depth.size > 0 ? Math.max(...depth.values()) : 0;
  for (const id of roomIds) {
    if (!depth.has(id)) {
      depth.set(id, depth.size > 0 ? maxDepth + 1 : 0);
    }
  }

  const columns = new Map<number, string[]>();
  for (const id of roomIds) {
    const col = depth.get(id) ?? 0;
    const list = columns.get(col) ?? [];
    list.push(id);
    columns.set(col, list);
  }

  const out: Positions = {};
  for (const [col, list] of columns.entries()) {
    list.forEach((id, row) => {
      out[id] = {
        x: PAD + col * (NODE_W + COL_GAP),
        y: PAD + row * (NODE_H + ROW_GAP),
      };
    });
  }
  return out;
}

function wireGeometry(a: Point, b: Point, lane: number): { d: string; lx: number; ly: number } {
  if (a.x === b.x && a.y === b.y) {
    const cx = a.x + NODE_W / 2;
    const top = Math.max(8, a.y - 40 - lane * 16);
    return {
      d: `M ${cx - 26} ${a.y} C ${cx - 58} ${top}, ${cx + 58} ${top}, ${cx + 26} ${a.y}`,
      lx: cx,
      ly: top + 10,
    };
  }
  const forward = b.x >= a.x + NODE_W - 14;
  if (forward) {
    const sx = a.x + NODE_W;
    const sy = a.y + NODE_H / 2 + lane * 14;
    const tx = b.x - 4;
    const ty = b.y + NODE_H / 2 + lane * 6;
    const dx = Math.max(46, (tx - sx) * 0.48);
    return {
      d: `M ${sx} ${sy} C ${sx + dx} ${sy}, ${tx - dx} ${ty}, ${tx} ${ty}`,
      lx: (sx + tx) / 2,
      ly: (sy + ty) / 2 - 7 + lane * 12,
    };
  }
  const backward = a.x >= b.x + NODE_W - 14;
  if (backward) {
    const sx = a.x;
    const sy = a.y + NODE_H / 2 + 12 + lane * 14;
    const tx = b.x + NODE_W + 4;
    const ty = b.y + NODE_H / 2 + 12 + lane * 6;
    const dx = Math.max(46, (sx - tx) * 0.48);
    return {
      d: `M ${sx} ${sy} C ${sx - dx} ${sy}, ${tx + dx} ${ty}, ${tx} ${ty}`,
      lx: (sx + tx) / 2,
      ly: (sy + ty) / 2 + 11 + lane * 12,
    };
  }
  const down = b.y >= a.y;
  const sx = a.x + NODE_W / 2 + lane * 16;
  const sy = down ? a.y + NODE_H : a.y;
  const tx = b.x + NODE_W / 2 + lane * 16;
  const ty = down ? b.y - 4 : b.y + NODE_H + 4;
  const dy = Math.max(36, Math.abs(ty - sy) * 0.45);
  return {
    d: `M ${sx} ${sy} C ${sx} ${down ? sy + dy : sy - dy}, ${tx} ${down ? ty - dy : ty + dy}, ${tx} ${ty}`,
    lx: (sx + tx) / 2,
    ly: (sy + ty) / 2 + lane * 12,
  };
}

function truncate(text: string, max: number) {
  const clean = text.trim();
  return clean.length > max ? clean.slice(0, max - 1) + "…" : clean;
}

export function WorldMapGraph({
  projectPath,
  config,
  documents,
  activeRoomId,
  assetURLs,
  onSelectRoom,
  onNewRoom,
  onSetStartRoom,
}: WorldMapGraphProps) {
  const key = storageKey(projectPath);
  const markerId = useId().replace(/[^a-z0-9_-]/gi, "");
  const [saved, setSaved] = useState<Positions>(() => loadPositions(key));
  const drag = useRef<{ id: string; start: Point; origin: Point; pos: Point; moved: boolean } | null>(null);
  const skipClick = useRef(false);

  useEffect(() => {
    setSaved(loadPositions(key));
  }, [key]);

  const roomIds = useMemo(() => {
    const ordered = config.levels.map((l) => l.id);
    const seen = new Set(ordered);
    for (const id of Object.keys(documents)) {
      if (!seen.has(id)) ordered.push(id);
    }
    return ordered;
  }, [config.levels, documents]);

  const { rawEdges, brokenLinks, doorCounts } = useMemo(() => {
    const roomSet = new Set(roomIds);
    const edgesList: DoorEdge[] = [];
    const broken: BrokenLink[] = [];
    const counts: Record<string, number> = {};

    for (const fromId of roomIds) {
      const doc = documents[fromId];
      const fromName = doc?.name?.trim() || fromId;
      const doors = (doc?.objects ?? []).filter((o) => o.kind === "door");
      counts[fromId] = doors.length;

      for (const door of doors) {
        const label = door.displayName?.trim() || door.id;
        const { targetRoom, targetArrival } = doorTarget(door);

        if (!targetRoom) {
          broken.push({
            id: `${fromId}:${door.id}:empty`,
            fromRoomId: fromId,
            fromRoomName: fromName,
            doorLabel: label,
            reason: "No destination room set",
          });
          continue;
        }

        if (!roomSet.has(targetRoom)) {
          broken.push({
            id: `${fromId}:${door.id}:missing-room`,
            fromRoomId: fromId,
            fromRoomName: fromName,
            doorLabel: label,
            reason: `Destination room "${targetRoom}" does not exist`,
          });
          continue;
        }

        const targetDoc = documents[targetRoom];
        const targetRoomName = targetDoc?.name?.trim() || targetRoom;
        const arrivalExists =
          !targetArrival ||
          (targetDoc?.objects ?? []).some((o) => o.kind === "arrival" && o.id === targetArrival);

        if (!arrivalExists) {
          broken.push({
            id: `${fromId}:${door.id}:missing-arrival`,
            fromRoomId: fromId,
            fromRoomName: fromName,
            doorLabel: label,
            reason: `Missing arrival "${targetArrival}" in ${targetRoomName}`,
          });
        }

        edgesList.push({
          id: `${fromId}:${door.id}->${targetRoom}`,
          from: fromId,
          to: targetRoom,
          label: truncate(label, 18),
          brokenArrival: !arrivalExists,
          active: fromId === activeRoomId || targetRoom === activeRoomId,
          related: fromId === activeRoomId || targetRoom === activeRoomId,
        });
      }
    }

    return { rawEdges: edgesList, brokenLinks: broken, doorCounts: counts };
  }, [roomIds, documents, activeRoomId]);

  const defaults = useMemo(
    () => autoLayout(roomIds, config.startLevel, rawEdges),
    [roomIds, config.startLevel, rawEdges],
  );

  const positions: Positions = useMemo(
    () =>
      Object.fromEntries(
        roomIds.map((id) => [
          id,
          Object.hasOwn(saved, id) ? saved[id] : defaults[id] ?? { x: PAD, y: PAD },
        ]),
      ),
    [roomIds, saved, defaults],
  );

  const edges = useMemo(() => {
    const pairCounts = new Map<string, number>();
    return rawEdges.map((edge) => {
      const pair = `${edge.from}->${edge.to}`;
      const lane = pairCounts.get(pair) ?? 0;
      pairCounts.set(pair, lane + 1);
      const geom = wireGeometry(positions[edge.from], positions[edge.to], lane);
      return { ...edge, ...geom };
    });
  }, [rawEdges, positions]);

  function store(next: Positions) {
    setSaved(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* ignore storage quota */
    }
  }

  function resetLayout() {
    setSaved({});
    try {
      localStorage.removeItem(key);
    } catch {
      /* ignore storage errors */
    }
  }

  function onPointerDown(e: PointerEvent<HTMLDivElement>, id: string) {
    if ((e.target as HTMLElement).closest("button")) return;
    if (e.button !== 0) return;
    const origin = positions[id] ?? { x: PAD, y: PAD };
    drag.current = {
      id,
      start: { x: e.clientX, y: e.clientY },
      origin,
      pos: origin,
      moved: false,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  }

  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current;
    if (!d || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const dx = e.clientX - d.start.x;
    const dy = e.clientY - d.start.y;
    if (!d.moved && Math.hypot(dx, dy) < 4) return;
    d.moved = true;
    d.pos = {
      x: Math.max(8, Math.round(d.origin.x + dx)),
      y: Math.max(8, Math.round(d.origin.y + dy)),
    };
    setSaved((old) => ({ ...old, [d.id]: d.pos }));
  }

  function onPointerDrop() {
    const d = drag.current;
    if (d?.moved) {
      store({ ...saved, [d.id]: d.pos });
      skipClick.current = true;
    }
    drag.current = null;
  }

  function handleNodeClick(roomId: string) {
    if (skipClick.current) {
      skipClick.current = false;
      return;
    }
    onSelectRoom(roomId);
  }

  function handleNodeKeyDown(e: KeyboardEvent<HTMLDivElement>, roomId: string) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelectRoom(roomId);
    }
  }

  const maxX = Math.max(560, ...roomIds.map((id) => (positions[id]?.x ?? 0) + NODE_W + 44));
  const maxY = Math.max(220, ...roomIds.map((id) => (positions[id]?.y ?? 0) + NODE_H + 40));

  return (
    <section className="gp-graph-wrap wm-graph-wrap" aria-label="World map room connections">
      <div className="gp-graph-bar">
        <div className="gp-graph-title">
          <Icon name="map" size={14} />
          <strong>World map</strong>
          <span>
            {roomIds.length} {roomIds.length === 1 ? "room" : "rooms"} · {edges.length}{" "}
            {edges.length === 1 ? "connection" : "connections"}
          </span>
        </div>
        <div className="gp-graph-legend">
          <span>
            <i className="gp-legend-swatch" />
            Door link
          </span>
          <span>
            <i className="gp-legend-swatch accent" />
            Active room
          </span>
          {brokenLinks.length > 0 && (
            <span>
              <i className="gp-legend-swatch dashed" />
              Broken arrival
            </span>
          )}
        </div>
        <div className="gp-graph-actions">
          <button type="button" onClick={resetLayout}>
            Reset layout
          </button>
          <button type="button" className="primary" onClick={onNewRoom}>
            + New room
          </button>
        </div>
      </div>

      <div className="gp-graph-canvas wm-graph-canvas">
        <div className="gp-graph-plane" style={{ width: maxX, height: maxY }}>
          <svg className="gp-graph-wires" width={maxX} height={maxY} aria-hidden="true">
            <defs>
              <marker
                id={`${markerId}-default`}
                viewBox="0 0 8 8"
                refX="7"
                refY="4"
                markerWidth="6"
                markerHeight="6"
                orient="auto"
              >
                <path d="M 0 1 L 7 4 L 0 7 z" fill="var(--outline)" />
              </marker>
              <marker
                id={`${markerId}-active`}
                viewBox="0 0 8 8"
                refX="7"
                refY="4"
                markerWidth="6"
                markerHeight="6"
                orient="auto"
              >
                <path d="M 0 1 L 7 4 L 0 7 z" fill="var(--teal)" />
              </marker>
            </defs>
            {edges.map((edge) => {
              const pillW = Math.max(44, edge.label.length * 6.1 + 14);
              const classes = [
                "gp-wire",
                edge.active ? "active" : "",
                edge.brokenArrival ? "dashed" : "",
              ]
                .filter(Boolean)
                .join(" ");
              return (
                <g key={edge.id}>
                  <path
                    className={classes}
                    d={edge.d}
                    markerEnd={`url(#${markerId}-${edge.active ? "active" : "default"})`}
                  />
                  {edge.label && (
                    <g>
                      <rect
                        className={`gp-wire-pill${edge.active ? " active" : ""}`}
                        x={edge.lx - pillW / 2}
                        y={edge.ly - 9}
                        width={pillW}
                        height={17}
                        rx={8}
                      />
                      <text className="gp-wire-label" x={edge.lx} y={edge.ly + 3}>
                        {edge.label}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </svg>

          {roomIds.map((roomId) => {
            const doc = documents[roomId];
            const pos = positions[roomId] ?? { x: PAD, y: PAD };
            const isStart = roomId === config.startLevel;
            const isActive = roomId === activeRoomId;
            const thumb = roomThumbnail(doc, assetURLs);
            const doorCount = doorCounts[roomId] ?? 0;
            const objCount = doc?.objects?.length ?? 0;
            const cardClass = [
              "gp-node",
              "wm-node",
              isStart ? "start" : "",
              isActive ? "selected" : "",
            ]
              .filter(Boolean)
              .join(" ");

            return (
              <div
                key={roomId}
                role="button"
                tabIndex={0}
                className={cardClass}
                style={{ left: pos.x, top: pos.y, width: NODE_W, height: NODE_H }}
                onPointerDown={(e) => onPointerDown(e, roomId)}
                onPointerMove={onPointerMove}
                onPointerUp={onPointerDrop}
                onPointerCancel={onPointerDrop}
                onClick={() => handleNodeClick(roomId)}
                onKeyDown={(e) => handleNodeKeyDown(e, roomId)}
              >
                {thumb && (
                  <img className="wm-node-thumb" src={thumb} alt="" aria-hidden="true" draggable={false} />
                )}
                <div className="wm-node-content">
                  <div className="gp-node-head">
                    <div className="wm-node-badges">
                      {isStart && <span className="wm-badge is-start">START</span>}
                      {isActive && <span className="wm-badge is-open">OPEN</span>}
                      {!isStart && !isActive && <span className="gp-node-eyebrow">{roomId}</span>}
                    </div>
                    {onSetStartRoom && !isStart && (
                      <button
                        type="button"
                        className="wm-set-start"
                        title={`Set ${doc?.name || roomId} as starting room`}
                        onClick={(e) => {
                          e.stopPropagation();
                          onSetStartRoom(roomId);
                        }}
                      >
                        Set start
                      </button>
                    )}
                  </div>
                  <div className="gp-node-title">{doc?.name || roomId}</div>
                  <div className="gp-node-chips">
                    {doc && (
                      <span className="gp-chip flag">
                        {doc.width} × {doc.height}
                      </span>
                    )}
                    <span className="gp-chip">
                      {doorCount} {doorCount === 1 ? "door" : "doors"}
                    </span>
                    <span className="gp-chip">
                      {objCount} {objCount === 1 ? "obj" : "objs"}
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {brokenLinks.length > 0 && (
        <div className="wm-broken-strip" role="status" aria-label="Broken door links">
          <div className="wm-broken-head">
            <span className="wm-broken-dot" aria-hidden="true" />
            <strong>Broken Links ({brokenLinks.length})</strong>
            <span>Doors referencing a missing room or arrival marker</span>
          </div>
          <div className="wm-broken-list">
            {brokenLinks.map((link) => (
              <div className="wm-broken-item" key={link.id}>
                <div className="wm-broken-copy">
                  <b>{link.fromRoomName}</b>
                  <code>{link.doorLabel}</code>
                  <span>{link.reason}</span>
                </div>
                <button type="button" onClick={() => onSelectRoom(link.fromRoomId)}>
                  Open room
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
