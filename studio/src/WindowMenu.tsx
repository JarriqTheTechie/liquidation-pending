import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { invoke } from "./data";
import "./window.css";

const edges = ["n", "s", "e", "w", "ne", "nw", "se", "sw"] as const;

export function WindowMenu() {
  const [canResize, setCanResize] = useState(true);
  const [open, setOpen] = useState(false);
  const pointer = useRef<number | null>(null),
    frame = useRef(0);
  useEffect(() => {
    let mounted = true;
    const update = (s: { canResize: boolean }) => {
      if (mounted) setCanResize(s.canResize);
    };
    const off = window.studio?.onWindowState?.(update);
    void invoke<{ canResize: boolean }>("windowState")
      .then(update)
      .catch(() => {});
    return () => {
      mounted = false;
      off?.();
      cancelAnimationFrame(frame.current);
    };
  }, []);
  function end(id: number) {
    if (pointer.current !== id) return;
    cancelAnimationFrame(frame.current);
    frame.current = 0;
    pointer.current = null;
    void invoke("windowResizeEnd");
  }
  return (
    <>
      <button
        type="button"
        className="window-menu iconbtn"
        aria-label="Window menu"
        title="Window menu"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={async (e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          setOpen(true);
          try {
            await invoke("windowMenu", { x: rect.left, y: rect.bottom });
          } finally {
            setOpen(false);
          }
        }}
      >
        <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" fill="currentColor">
          <circle cx="3" cy="9" r="1.5" />
          <circle cx="9" cy="9" r="1.5" />
          <circle cx="15" cy="9" r="1.5" />
        </svg>
      </button>
      {canResize && createPortal(
        edges.map((edge) => (
          <div
            aria-hidden="true"
            key={edge}
            data-edge={edge}
            className={"window-edge edge-" + edge}
            onPointerDown={(e) => {
              if (e.button !== 0 || pointer.current !== null) return;
              e.preventDefault();
              e.currentTarget.setPointerCapture(e.pointerId);
              pointer.current = e.pointerId;
              void invoke("windowResizeStart", { edge });
            }}
            onPointerMove={(e) => {
              if (pointer.current !== e.pointerId || frame.current) return;
              frame.current = requestAnimationFrame(() => {
                frame.current = 0;
                void invoke("windowResizeMove");
              });
            }}
            onPointerUp={(e) => end(e.pointerId)}
            onPointerCancel={(e) => end(e.pointerId)}
            onLostPointerCapture={(e) => end(e.pointerId)}
          />
        )),
        document.body,
      )}
    </>
  );
}
