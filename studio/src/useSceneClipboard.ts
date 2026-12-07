import {useEffect, useRef} from "react";

const sceneFormat = "application/x-liquidation-studio-scene";

type SceneClipboard<T> = {
  scope: string;
  active: (target: Element) => boolean;
  copy: () => T | null;
  paste: (snapshot: T, pasteNumber: number) => void | boolean;
};

export function useSceneClipboard<T>({scope, active, copy, paste}: SceneClipboard<T>) {
  const saved = useRef<{scope: string; token: string; snapshot: T; pastes: number} | null>(null);

  useEffect(() => {
    function inScene(event: ClipboardEvent) {
      const target = event.target instanceof Element ? event.target : document.activeElement;
      return scope && target && !event.defaultPrevented &&
        !target.closest("input,textarea,select,[role=textbox],[data-hud-task]") &&
        !(target instanceof HTMLElement && target.isContentEditable) &&
        !document.querySelector("[data-studio-overlay]") && active(target);
    }
    function onCopy(event: ClipboardEvent) {
      if (!event.clipboardData || !inScene(event) || window.getSelection()?.isCollapsed === false) return;
      const item = copy();
      if (item == null) return;
      // Only the token goes on the OS clipboard. Project-relative references stay in Studio.
      const token = crypto.randomUUID();
      saved.current = {scope, token, snapshot: structuredClone(item), pastes: 0};
      event.clipboardData.setData(sceneFormat, token);
      event.preventDefault();
    }
    function onPaste(event: ClipboardEvent) {
      const item = saved.current;
      if (!item || item.scope !== scope || !inScene(event) ||
          event.clipboardData?.getData(sceneFormat) !== item.token) return;
      event.preventDefault();
      const next = item.pastes + 1;
      if (paste(item.snapshot, next) !== false) item.pastes = next;
    }
    window.addEventListener("copy", onCopy);
    window.addEventListener("paste", onPaste);
    return () => {
      window.removeEventListener("copy", onCopy);
      window.removeEventListener("paste", onPaste);
    };
  }, [scope, active, copy, paste]);
}
