import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { errorText, invoke, type StudioAppearance } from "./data";
import "./appearance.css";

type Mode = StudioAppearance["mode"];
const AppearanceContext = createContext<() => void>(() => {});
export function useAppearance() { return useContext(AppearanceContext); }

function applyColors(state: StudioAppearance) { document.documentElement.dataset.theme = state.resolved; }
export async function initializeAppearance() {
  document.documentElement.dataset.theme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  if (window.studio) {
    window.studio.onAppearance?.(applyColors);
    applyColors(await invoke<StudioAppearance>("getAppearance"));
  }
}

function AppearanceDialog({ close }: { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<Mode>();
  const latestChange = useRef(0);
  const [error, setError] = useState("");
  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    let mounted = true;
    invoke<StudioAppearance>("getAppearance").then(stored => {
      if (mounted) setMode(stored.mode);
    }).catch(reason => { if (mounted) setError(errorText(reason)); });
    return () => { mounted = false; };
  }, []);

  async function change(next: Mode) {
    const changeId = ++latestChange.current;
    setMode(next);
    setError("");
    try {
      const saved = await invoke<StudioAppearance>("setAppearance", { mode: next });
      if (changeId === latestChange.current) applyColors(saved);
    }
    catch (reason) {
      const saved = await invoke<StudioAppearance>("getAppearance").then(state => state.mode).catch(() => mode);
      if (changeId === latestChange.current) { setMode(saved); setError(errorText(reason)); }
    }
  }
  return <dialog ref={dialog} aria-labelledby="appearance-title" className="appearance-dialog" data-studio-overlay="appearance"
    onCancel={event => { event.preventDefault(); close(); }}
    onKeyDown={event => {
      if (event.key === "BrowserBack" || (event.altKey && event.key === "ArrowLeft")) {
        event.preventDefault(); close();
      }
    }}>
    <h2 id="appearance-title">Appearance</h2>
    <fieldset disabled={!mode}>
      <legend>Studio theme</legend>
      <div className="appearance-choices">{(["system", "light", "dark"] as const).map(value =>
        <label key={value}>
          <input type="radio" name="studio-theme" checked={mode === value} onChange={() => void change(value)}/>
          {{ system: "System", light: "Light", dark: "Dark" }[value]}
        </label>
      )}</div>
    </fieldset>
    <p>System follows your Windows appearance.</p>
    {error && <p role="alert">{error}</p>}
    <div className="appearance-done"><button type="button" onClick={close}>Done</button></div>
  </dialog>;
}

export function AppearanceProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLElement | null>(null);
  function close() {
    setOpen(false);
    requestAnimationFrame(() => { if (trigger.current?.isConnected) trigger.current.focus({ preventScroll: true }); });
  }
  useEffect(() => {
    if (!open) return;
    window.addEventListener("studio-dismiss-overlay", close);
    return () => window.removeEventListener("studio-dismiss-overlay", close);
  }, [open]);
  return <AppearanceContext.Provider value={() => {
    trigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setOpen(true);
  }}>
    {children}
    {open && <AppearanceDialog close={close}/>}
  </AppearanceContext.Provider>;
}
