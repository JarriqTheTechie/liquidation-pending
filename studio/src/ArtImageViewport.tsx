import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import "./art-image-viewport.css";

type View = { scale: number | null; x: number; y: number };
const framed: View = { scale: null, x: 0, y: 0 };
const frameInset = 12;

// Keep enough of the image visible to pick it up again, even after a resize.
function visibleOffset(offset: number, pane: number, image: number) {
  const limit = (pane + image) / 2 - Math.min(24, pane / 2, image / 2);
  return Math.max(-limit, Math.min(limit, offset));
}

export function ArtImageViewport({ src, alt, children, fitLabel = "Frame", showDimensions = false }: {
  src?: string; alt: string; children?: ReactNode; fitLabel?: string; showDimensions?: boolean;
}) {
  const surface = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; startX: number; startY: number; x: number; y: number } | null>(null);
  const [pane, setPane] = useState({ width: 0, height: 0 });
  const [image, setImage] = useState<{ src: string; width: number; height: number; ratio: number }>();
  const [view, setView] = useState(framed);

  useLayoutEffect(() => {
    const node = surface.current!;
    function measure() {
      const width = node.clientWidth, height = node.clientHeight;
      setPane(previous => previous.width === width && previous.height === height ? previous : { width, height });
    }
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const loaded = image?.src === src ? image : undefined;
  const usable = !!loaded?.ratio && pane.width > 0 && pane.height > 0;
  const ratio = loaded?.ratio || 1;
  const fittedWidth = Math.min(Math.max(1, pane.width - 2 * frameInset), Math.max(1, pane.height - 2 * frameInset) * ratio);
  const originalWidth = loaded?.width || 1;
  const fittedScale = fittedWidth / originalWidth;
  const scale = view.scale ?? fittedScale;
  const width = originalWidth * scale, height = width / ratio;
  const x = visibleOffset(view.x, pane.width, width), y = visibleOffset(view.y, pane.height, height);
  const minScale = Math.min(1, fittedScale) / 8, maxScale = Math.max(1, fittedScale) * 16;
  const percent = (scale * 100).toLocaleString(undefined, { maximumFractionDigits: scale < 0.01 ? 2 : 0 });

  function zoomTo(requested: number) {
    const next = Math.max(minScale, Math.min(maxScale, requested));
    const change = next / scale;
    setView({ scale: next, x: visibleOffset(x * change, pane.width, width * change), y: visibleOffset(y * change, pane.height, height * change) });
  }
  function pan(nextX: number, nextY: number) {
    setView({ ...view, x: visibleOffset(nextX, pane.width, width), y: visibleOffset(nextY, pane.height, height) });
  }

  return (
    <div className="art-image-viewport">
      <div className="art-image-surface checker" ref={surface}
        tabIndex={usable ? 0 : undefined} role={usable ? "group" : undefined}
        aria-label={usable ? alt + " preview" : undefined}
        aria-description={usable ? "Use the arrow keys to pan." : undefined}
        title={usable ? "Drag or use the arrow keys to pan" : undefined}
        data-pannable={usable || undefined}
        onPointerDown={event => {
          if (!usable || !event.isPrimary || event.button !== 0) return;
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { pointer: event.pointerId, startX: event.clientX, startY: event.clientY, x, y };
        }}
        onPointerMove={event => {
          const start = drag.current;
          if (start?.pointer === event.pointerId) pan(start.x + event.clientX - start.startX, start.y + event.clientY - start.startY);
        }}
        onLostPointerCapture={() => { drag.current = null; }}
        onKeyDown={event => {
          if (!usable || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
          switch (event.key) {
            case "ArrowLeft": pan(x - 24, y); break;
            case "ArrowRight": pan(x + 24, y); break;
            case "ArrowUp": pan(x, y - 24); break;
            case "ArrowDown": pan(x, y + 24); break;
            default: return;
          }
          event.preventDefault();
          event.stopPropagation();
        }}
      >
        {src && <img key={src} src={src} alt={alt} draggable={false}
          style={usable ? { width, height, transform: `translate(-50%, -50%) translate(${x}px, ${y}px)` }
            : { visibility: "hidden", width: 1024, height: "auto" }}
          onLoad={event => {
            const node = event.currentTarget;
            // SVGs with only a viewBox can have rounded natural dimensions. The browser
            // lays out height:auto at the exact intrinsic aspect ratio.
            const box = node.getBoundingClientRect();
            const ratio = box.height && box.width ? box.width / box.height : node.naturalWidth / node.naturalHeight;
            setImage({ src, width: node.naturalWidth, height: node.naturalHeight, ratio });
          }}
          onError={() => setImage({ src, width: 0, height: 0, ratio: 0 })}
        />}
        {!src ? children : loaded?.ratio === 0 && <span className="art-empty">Couldn’t display this image.</span>}
      </div>
      {src && <div className="art-view-controls" role="group" aria-label={alt + " view controls"}>
        <div className="art-view-actions">
          <button type="button" disabled={!usable} onClick={() => setView(framed)} title="Fit the whole image in this pane">
            <Icon name="fit" size={14} />{fitLabel}
          </button>
          <button type="button" disabled={!usable} onClick={() => setView({ ...view, x: 0, y: 0 })} title="Center at the current zoom">Center</button>
        </div>
        {showDimensions && usable && <span className="quiet" aria-label="Image dimensions">{loaded.width} × {loaded.height} px</span>}
        <div className="art-view-actions">
          <button type="button" aria-label="Zoom out" title="Zoom out" disabled={!usable || scale <= minScale} onClick={() => zoomTo(scale / 1.25)}><Icon name="minus" size={14} /></button>
          <button type="button" className="art-view-scale" aria-label="Actual size" aria-description={usable ? "Current zoom " + percent + "%" : undefined}
            title="View at actual size (100%)" disabled={!usable} onClick={() => zoomTo(1)}>
            {usable ? percent + "%" : "—"}
          </button>
          <button type="button" aria-label="Zoom in" title="Zoom in" disabled={!usable || scale >= maxScale} onClick={() => zoomTo(scale * 1.25)}><Icon name="plus" size={14} /></button>
        </div>
      </div>}
    </div>
  );
}
