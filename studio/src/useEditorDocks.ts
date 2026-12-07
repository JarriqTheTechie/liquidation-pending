import { useEffect, useState, useSyncExternalStore } from "react";

type Dock = "browse" | "inspect";

const key = "studio.docks.editor";
function initialDocks() {
  for (const previous of [key, "studio.docks.scene", "studio.docks.world"]) {
    try {
      const saved = JSON.parse(localStorage.getItem(previous) ?? "null");
      if (saved) return {browse:saved.browse !== false, inspect:saved.inspect !== false};
    } catch { /* Try the next saved layout. */ }
  }
  return {browse:true, inspect:true};
}
let current = initialDocks();
const listeners = new Set<() => void>();
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function resetEditorDocks(){
  current={browse:true,inspect:true};
  listeners.forEach(listener=>listener());
}

export function useEditorDocks() {
  const docks = useSyncExternalStore(subscribe, () => current);
  const [compact, setCompact] = useState(() => matchMedia("(max-width:1099px)").matches);
  useEffect(() => {
    const media = matchMedia("(max-width:1099px)");
    const update = () => setCompact(media.matches);
    media.addEventListener("change",update);
    return () => media.removeEventListener("change",update);
  }, []);
  useEffect(() => {
    try { localStorage.setItem(key,JSON.stringify(docks)); } catch { /* Layout preferences are optional. */ }
  }, [docks]);
  function toggle(dock: Dock) {
    current = {...current,[dock]:!current[dock]};
    listeners.forEach(listener => listener());
  }
  return { compact, docks, toggle };
}
