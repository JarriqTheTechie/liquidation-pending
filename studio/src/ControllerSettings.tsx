import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { errorText, invoke } from "./data";
import { Icon } from "./Icon";
import "./controller-settings.css";

const layouts = {
  auto: "Automatic",
  xbox: "Xbox",
  playstation: "PlayStation",
  nintendo: "Nintendo",
  generic: "Generic",
} as const;
type Layout = keyof typeof layouts;
type XboxStyle = "colored" | "monochrome";
type StickPosition = { x: number; y: number };
type Device = { id: string | null; instanceId: number; name: string; family: string; buttons: string[];
  left: StickPosition; right: StickPosition };
type DeviceStatus = { devices: Device[]; error?: string };
type Settings = { layout: Layout; xboxStyle: XboxStyle; player1: string; player2: string };

const ControllerSettingsContext = createContext<() => void>(() => {});
export function useControllerSettings() { return useContext(ControllerSettingsContext); }

const faceCells = { xbox: [0, 1, 2, 3], playstation: [8, 9, 10, 11], nintendo: [1, 0, 3, 2], generic: [12, 13, 14, 15] };
const sheet = new URL("../../engine/control_art/default.svg", import.meta.url).href;

function family(value: string): Exclude<Layout, "auto"> {
  return value === "xbox" || value === "playstation" || value === "nintendo" ? value : "generic";
}

function FaceButtons({ layout, style }: { layout: Exclude<Layout,"auto">; style: XboxStyle }) {
  const cells = layout === "xbox" && style === "colored" ? [4, 5, 6, 7] : faceCells[layout];
  return <div className="controller-face-preview" aria-label={`${layouts[layout]} face button preview`} role="img">
    {cells.map(index => <svg key={index} width="26" height="26" viewBox={`${index % 8 * 18 + 1} ${Math.floor(index/8) * 14 + 1} 12 12`}
      aria-hidden="true"><image href={sheet} width="144" height="84" /></svg>)}
  </div>;
}

function StickMeter({label, value}: {label: string; value: StickPosition}) {
  const x = Math.max(-1, Math.min(1, value.x)), y = Math.max(-1, Math.min(1, value.y));
  const percent = (n: number) => `${Math.round(n * 100)}%`;
  return <div className="controller-stick">
    <div className="controller-stick-scope" aria-hidden="true">
      <span style={{ transform: `translate(${x * 15}px, ${-y * 15}px)` }} />
    </div>
    <div><strong>{label}</strong><small aria-label={`Horizontal ${percent(x)}, vertical ${percent(y)}`}>{percent(x)} · {percent(y)}</small></div>
  </div>;
}

function DevicePicker({name, value, other, devices, names, change}: {
  name: string; value: string; other: string; devices: Device[]; names: Map<string, string>;
  change: (id: string) => void;
}) {
  const options = new Map<string,string>();
  for (const device of devices) if (device.id) options.set(device.id, device.name);
  const missing = value !== "auto" && value !== "keyboard" && !options.has(value);
  return <label className="field">{name}
    <select aria-label={name} value={value} onChange={event => change(event.target.value)}>
      <option value="auto">Automatic</option>
      <option value="keyboard" disabled={other === "keyboard" && value !== "keyboard"}>Keyboard</option>
      {[...options].map(([id, label], index) => <option key={id} value={id} disabled={id === other && id !== value}>
        {[...options.values()].filter(candidate => candidate === label).length > 1 ? `${label} (${index + 1})` : label}
      </option>)}
      {missing && <option value={value}>{names.get(value) ?? "Saved controller"} (disconnected)</option>}
    </select>
  </label>;
}

function ControllerDialog({ close }: {close: () => void}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const names = useRef(new Map<string, string>());
  const [draft, setDraft] = useState<Settings>();
  const [status, setStatus] = useState<DeviceStatus>();
  const [selection, setSelection] = useState<number>();
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const [reload, setReload] = useState(0);
  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    let active = true;
    invoke<Settings>("getControllerSettings").then(value => {
      if (active) setDraft(value);
    }).catch(reason => { if (active) setProblem(errorText(reason)); });
    return () => { active = false; };
  }, [reload]);
  useEffect(() => {
    let active = true;
    let update: number | undefined;
    async function poll() {
      let next: DeviceStatus;
      try {
        next = await invoke<DeviceStatus>("controllerStatus");
      } catch (reason) {
        next = { devices: [], error: errorText(reason) };
      }
      if (!active) return;
      for (const device of next.devices) if (device.id) names.current.set(device.id, device.name);
      setStatus(next);
      update = window.setTimeout(poll, next.error ? 750 : 100);
    }
    void poll();
    return () => { active = false; window.clearTimeout(update); };
  }, []);

  const devices = status?.devices ?? [];
  const tested = devices.find(device => device.instanceId === selection) ?? devices[0];
  const reportedLayout = tested ? family(tested.family) : "generic";
  const promptLayout = draft?.layout === undefined || draft.layout === "auto" ? reportedLayout : draft.layout;
  const conflict = !!draft && draft.player1 !== "auto" && draft.player1 === draft.player2;
  function change(update: Partial<Settings>) { setDraft(previous => previous && { ...previous, ...update }); setProblem(""); }
  async function save() {
    if (!draft || conflict || saving) return;
    setSaving(true);
    setProblem("");
    try {
      await invoke("setControllerSettings", draft);
      close();
    } catch (reason) {
      setProblem(errorText(reason));
      setSaving(false);
    }
  }

  return <dialog ref={dialog} aria-labelledby="controllers-title" className="appearance-dialog controller-dialog"
    data-studio-overlay="controllers" onCancel={event => { event.preventDefault(); if (!saving) close(); }}
    onKeyDown={event => {
      if (event.key === "BrowserBack" || (event.altKey && event.key === "ArrowLeft")) {
        event.preventDefault(); if (!saving) close();
      }
    }}>
    <header className="controller-header">
      <h2 id="controllers-title">Gamepads &amp; Input</h2>
      <button type="button" className="iconbtn" aria-label="Close controllers" disabled={saving} onClick={close}>
        <Icon name="close" />
      </button>
    </header>
    <p className="controller-help">Test connected controllers and choose which input each local player uses.</p>
    <div className="controller-dialog-grid">
      <section className="controller-devices" aria-labelledby="controller-devices-heading">
        <h3 id="controller-devices-heading">Connected controllers</h3>
        {!status && <p role="status">Looking for controllers…</p>}
        {status?.error && <p role="alert">{status.error}</p>}
        {status && !status.error && !devices.length && <p role="status">No controller detected. Connect one by USB or Bluetooth to test it.</p>}
        {tested && <>
          <label className="field">Test controller
            <select aria-label="Test controller" value={tested.instanceId}
              onChange={event => setSelection(Number(event.target.value))}>
              {devices.map((device,index) => <option key={device.instanceId} value={device.instanceId}>
                {devices.filter(candidate => candidate.name === device.name).length > 1 ? `${device.name} (${index + 1})` : device.name}
              </option>)}
            </select>
          </label>
          <p className="controller-device-layout">Detected layout <strong>{layouts[reportedLayout]}</strong></p>
          <div className="controller-signals">
            <StickMeter label="Left stick" value={tested.left} />
            <StickMeter label="Right stick" value={tested.right} />
          </div>
          <div className="controller-pressed" aria-label="Pressed buttons">
            {tested.buttons.length ? tested.buttons.map(button => <kbd key={button}>{button}</kbd>)
              : <span>Press a button to test it.</span>}
          </div>
          {!tested.id && <p>Available for automatic assignment.</p>}
        </>}
      </section>
      <div className="controller-options">
        {!draft && problem && <button onClick={() => { setProblem(""); setReload(value => value + 1); }}>Reload settings</button>}
        <fieldset disabled={!draft || saving}>
          <legend>Button prompts</legend>
          <label className="field">Prompt layout
            <select aria-label="Prompt layout" value={draft?.layout ?? "auto"}
              onChange={event => change({ layout: event.target.value as Layout })}>
              {Object.entries(layouts).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
          </label>
          <label className="field">Xbox glyph style
            <select aria-label="Xbox glyph style" value={draft?.xboxStyle ?? "colored"}
              onChange={event => change({ xboxStyle: event.target.value as XboxStyle })}>
              <option value="colored">Colored</option><option value="monochrome">Monochrome</option>
            </select>
          </label>
          <FaceButtons layout={promptLayout} style={draft?.xboxStyle ?? "colored"} />
        </fieldset>
        <fieldset disabled={!draft || saving}>
          <legend>Local players</legend>
          <DevicePicker name="Player 1 input" value={draft?.player1 ?? "auto"} other={draft?.player2 ?? "auto"}
            devices={devices} names={names.current} change={player1 => change({ player1 })} />
          <DevicePicker name="Player 2 input" value={draft?.player2 ?? "auto"} other={draft?.player1 ?? "auto"}
            devices={devices} names={names.current} change={player2 => change({ player2 })} />
        </fieldset>
      </div>
    </div>
    {(problem || conflict) && <p role="alert">{problem || "Choose a different input for each local player."}</p>}
    <footer className="controller-footer">
      <p>Settings apply the next time you use Play in Studio.</p>
      <div>
        <button type="button" onClick={close} disabled={saving}>Cancel</button>
        <button className="primary" type="button" disabled={!draft || conflict || saving} onClick={() => void save()}>
          {saving ? "Saving…" : "Save settings"}
        </button>
      </div>
    </footer>
  </dialog>;
}

export function ControllerSettingsProvider({ children }: {children: ReactNode}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLElement | null>(null);
  function close() {
    setOpen(false);
    requestAnimationFrame(() => { if (trigger.current?.isConnected) trigger.current.focus({preventScroll: true}); });
  }
  useEffect(() => {
    if (!open) return;
    window.addEventListener("studio-dismiss-overlay", close);
    return () => window.removeEventListener("studio-dismiss-overlay", close);
  }, [open]);
  return <ControllerSettingsContext.Provider value={() => {
    trigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setOpen(true);
  }}>
    {children}
    {open && <ControllerDialog close={close} />}
  </ControllerSettingsContext.Provider>;
}
