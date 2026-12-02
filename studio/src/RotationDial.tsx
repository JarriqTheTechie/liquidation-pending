import type {XY} from "./data";

export type RotationDialGeometry = {
  center: XY;
  radius: number;
  degrees: number;
  parent: DOMMatrix;
};

const tickAngles = Array.from({length: 24}, (_, index) => index * 15);

function dialPoint({center, parent}: RotationDialGeometry, degrees: number, radius: number): XY {
  const radians = degrees * Math.PI / 180;
  const x = Math.sin(radians), y = -Math.cos(radians);
  const dx = parent.a * x + parent.c * y, dy = parent.b * x + parent.d * y;
  const length = Math.hypot(dx, dy);
  return {x: center.x + dx * radius / length, y: center.y + dy * radius / length};
}

export function RotationDial({dial, viewport, dragging}: {
  dial: RotationDialGeometry;
  viewport: {w: number; h: number};
  dragging: boolean;
}) {
  const {center, radius, degrees, parent} = dial;
  if (center.x < -radius || center.y < -radius ||
      center.x > viewport.w + radius || center.y > viewport.h + radius) return null;
  const zero = dialPoint(dial, 0, radius);
  const handle = dialPoint(dial, degrees, radius);
  const sweep = degrees % 360;
  const reflected = parent.a * parent.d - parent.b * parent.c < 0;
  const clockwise = (sweep > 0) !== reflected;
  const arc = `M ${zero.x} ${zero.y} A ${radius} ${radius} 0 ${Math.abs(sweep) > 180 ? 1 : 0} ${clockwise ? 1 : 0} ${handle.x} ${handle.y}`;
  const x = Math.max(45, Math.min(viewport.w - 45, center.x));
  const y = Math.max(15, Math.min(viewport.h - 15, center.y - radius - 20));
  return <div className="scene-rotation-dial" data-rotation-dial data-dragging={dragging || undefined}>
    <svg aria-hidden="true"><g>
      <circle className="scene-dial-track" data-rotation-ring cx={center.x} cy={center.y} r={radius}/>
      {tickAngles.map(angle => {
        const length = angle === 0 ? 10 : angle % 90 === 0 ? 7 : 4;
        const start = dialPoint(dial, angle, radius - length);
        const end = dialPoint(dial, angle, radius);
        return <line key={angle} className={angle === 0 ? "scene-dial-zero" : undefined}
          x1={start.x} y1={start.y} x2={end.x} y2={end.y}/>;
      })}
      {Math.abs(sweep) > .05 && <path className="scene-dial-sweep" d={arc}/>}
      <line className="scene-dial-ray" x1={center.x} y1={center.y} x2={handle.x} y2={handle.y}/>
      <circle className="scene-dial-pivot" cx={center.x} cy={center.y} r={2.5}/>
      <circle className="scene-dial-handle" data-rotation-handle cx={handle.x} cy={handle.y} r={4.5}/>
    </g></svg>
    <output aria-label="Rotation angle" aria-live="off" data-rotation-angle style={{left: x, top: y}}>
      {Math.round(degrees * 10) / 10}°
    </output>
  </div>;
}
