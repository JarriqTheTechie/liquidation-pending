import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent,
  type ReactNode,
} from "react";
import { errorText, invoke, type Project } from "./data";
import { Icon } from "./Icon";
import { Num } from "./Num";
import { PurposeTabs } from "./WorkflowShell";
import { bakeFontInBrowser, type FontBakeInput } from "./fontBaker";
import {
  HUD_PRESETS,
  MENU_PRESETS,
  applyHudPreset,
  applyMenuPreset,
  defaultGameUi,
  type GameUiDocument,
  type HudAnchor,
  type HudBarWidget,
  type HudGraphicWidget,
  type HudLabelWidget,
  type HudPipsWidget,
  type HudWidget,
  type MenuActionKind,
  type MenuButtonItem,
  type MenuScreenConfig,
  type RoomHudMode,
  type StarterFontOption,
  type UiFontPreset,
  type UiTheme,
} from "./gameUiData";
import "./game-interface.css";

export type GameInterfaceProps = {
  project: Project;
  roomId: string;
  roomName: string;
  roomBackdropUrl?: string;
  value: GameUiDocument;
  onChange: (next: GameUiDocument) => void;
  variables: readonly { id: string; name?: string; default?: unknown }[];
  sounds: string[];
  fonts: UiFontPreset[];
  onFontsUpdated: (fonts: UiFontPreset[], assetURLs?: Record<string, string>) => void;
  onImportArtwork?: () => void;
  onImportSound?: () => Promise<string | undefined>;
  onEditVariables?: () => void;
  renderRoomHud?: () => ReactNode;
};

type InterfaceSection = "HUD" | "Menus & Screens" | "Fonts & Style";
type ScreenKey = keyof GameUiDocument["screens"];

const SECTIONS: readonly InterfaceSection[] = ["HUD", "Menus & Screens", "Fonts & Style"];

const ANCHOR_ORDER: readonly HudAnchor[] = [
  "TOP_LEFT",
  "TOP_CENTER",
  "TOP_RIGHT",
  "CENTER_LEFT",
  "CENTER",
  "CENTER_RIGHT",
  "BOTTOM_LEFT",
  "BOTTOM_CENTER",
  "BOTTOM_RIGHT",
];

const ANCHOR_META: Record<HudAnchor, { label: string; short: string; ax: number; ay: number }> = {
  TOP_LEFT: { label: "Top Left", short: "TL", ax: 0, ay: 0 },
  TOP_CENTER: { label: "Top Center", short: "TC", ax: 0.5, ay: 0 },
  TOP_RIGHT: { label: "Top Right", short: "TR", ax: 1, ay: 0 },
  CENTER_LEFT: { label: "Center Left", short: "CL", ax: 0, ay: 0.5 },
  CENTER: { label: "Center", short: "C", ax: 0.5, ay: 0.5 },
  CENTER_RIGHT: { label: "Center Right", short: "CR", ax: 1, ay: 0.5 },
  BOTTOM_LEFT: { label: "Bottom Left", short: "BL", ax: 0, ay: 1 },
  BOTTOM_CENTER: { label: "Bottom Center", short: "BC", ax: 0.5, ay: 1 },
  BOTTOM_RIGHT: { label: "Bottom Right", short: "BR", ax: 1, ay: 1 },
};

const MENU_ACTIONS: readonly { action: MenuActionKind; label: string }[] = [
  { action: "new-game", label: "New Game" },
  { action: "continue", label: "Continue" },
  { action: "controls", label: "Controls" },
  { action: "resume", label: "Resume" },
  { action: "sound", label: "Sound" },
  { action: "restart", label: "Restart" },
  { action: "title", label: "Title Screen" },
  { action: "quit", label: "Quit" },
];

const FALLBACK_STARTER_FONTS: readonly StarterFontOption[] = [
  {
    id: "clean-sans",
    name: "Clean Sans",
    description: "Crisp geometric sans-serif built for readable HUD bars and menu buttons.",
    defaultSize: 28,
    defaultOutline: 2,
    defaultShadow: true,
    available: true,
  },
  {
    id: "editorial-serif",
    name: "Editorial Serif",
    description: "Warm literary serif tailored for dialogue boxes and story titles.",
    defaultSize: 30,
    defaultOutline: 1,
    defaultShadow: true,
    available: true,
  },
  {
    id: "carved-display",
    name: "Carved Display",
    description: "Bold expressive display face for main menus and chapter banners.",
    defaultSize: 44,
    defaultOutline: 2,
    defaultShadow: true,
    available: true,
  },
  {
    id: "tactile-mono",
    name: "Tactile Mono",
    description: "Tabular monospace ideal for counters, timers, and numeric readouts.",
    defaultSize: 24,
    defaultOutline: 1,
    defaultShadow: false,
    available: true,
  },
];

const SCREEN_LABELS: Record<ScreenKey, { tag: string; title: string }> = {
  start: { tag: "START MENU", title: "Start Menu" },
  pause: { tag: "PAUSE", title: "Pause Menu" },
  victory: { tag: "VICTORY", title: "Victory Screen" },
  gameover: { tag: "GAME OVER", title: "Game Over" },
};

const WIDGET_BADGE: Record<HudWidget["kind"], string> = {
  bar: "BAR",
  pips: "PIPS",
  graphic: "ART",
  label: "TEXT",
};

const isImageAsset = (path: string) => /\.(png|svg)$/i.test(path);
const shortFile = (path: string) => path.split("/").pop() || path;

function clamp(n: number, min: number, max: number) {
  return Math.max(min, Math.min(max, n));
}

function hexToRgba(hex: string | undefined, opacity: number): string {
  const safe = (hex || "#16181c").trim();
  const match = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(safe);
  if (!match) return `rgba(22, 24, 28, ${clamp(opacity, 0, 1)})`;
  let raw = match[1];
  if (raw.length === 3) {
    raw = raw[0] + raw[0] + raw[1] + raw[1] + raw[2] + raw[2];
  }
  const r = parseInt(raw.slice(0, 2), 16);
  const g = parseInt(raw.slice(2, 4), 16);
  const b = parseInt(raw.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${clamp(opacity, 0, 1)})`;
}

function safeColorInput(hex: string | undefined, fallback: string): string {
  return /^#[0-9a-f]{6}$/i.test(hex || "") ? (hex as string) : fallback;
}

function uniqueId(prefix: string, existing: readonly string[]): string {
  const taken = new Set(existing);
  let i = 1;
  while (taken.has(`${prefix}-${i}`)) i++;
  return `${prefix}-${i}`;
}

function uniqueName(base: string, existing: readonly string[]): string {
  const taken = new Set(existing);
  if (!taken.has(base)) return base;
  let i = 2;
  while (taken.has(`${base} ${i}`)) i++;
  return `${base} ${i}`;
}

function fontPreviewFamily(fontRef: string | undefined, fonts: readonly UiFontPreset[]): string {
  if (!fontRef) return '"IBM Plex Mono", Consolas, monospace';
  const found = fonts.find((f) => f.id === fontRef || f.file === fontRef);
  const hint = `${found?.id ?? ""} ${found?.name ?? ""} ${fontRef}`.toLowerCase();
  if (hint.includes("serif") || hint.includes("editorial") || hint.includes("georgia")) {
    return 'Georgia, "Times New Roman", serif';
  }
  if (hint.includes("carved") || hint.includes("display") || hint.includes("title")) {
    return '"Trebuchet MS", "Segoe UI", Georgia, serif';
  }
  if (hint.includes("mono") || hint.includes("pixel") || hint.includes("code")) {
    return '"IBM Plex Mono", Consolas, monospace';
  }
  return '"Inter", "Segoe UI", sans-serif';
}

function fontAtlasUrl(project: Project, font: UiFontPreset): string | undefined {
  const candidates = [
    font.file.replace(/\.font\.json$/i, ".png"),
    font.file.replace(/\.json$/i, ".png"),
    `fonts/${font.id}.png`,
  ];
  for (const key of candidates) {
    if (project.assetURLs[key]) return project.assetURLs[key];
  }
  return undefined;
}

function mergeFontLists(primary: readonly UiFontPreset[], secondary: readonly UiFontPreset[]): UiFontPreset[] {
  const map = new Map<string, UiFontPreset>();
  for (const font of [...secondary, ...primary]) {
    if (!font?.id) continue;
    map.set(font.id, font);
  }
  return Array.from(map.values());
}

function resolveLabelPreview(
  widget: HudLabelWidget,
  roomName: string,
  variables: readonly { id: string; name?: string; default?: unknown }[],
  testHealth: number,
): string {
  if (widget.binding === "text") return widget.text || "Text";
  let dynamicValue = "";
  if (widget.binding === "health") {
    dynamicValue = `${testHealth}/100`;
  } else if (widget.binding === "room") {
    dynamicValue = roomName || "Room";
  } else {
    const found = variables.find((v) => v.id === widget.variable);
    const raw = found?.default ?? 0;
    dynamicValue = typeof raw === "boolean" ? (raw ? "True" : "False") : String(raw);
  }
  if (widget.text.includes("{value}")) {
    return widget.text.replaceAll("{value}", dynamicValue);
  }
  return [widget.text, dynamicValue].filter(Boolean).join(" ");
}

function widgetDimensions(
  widget: HudWidget,
  roomName: string,
  variables: readonly { id: string; name?: string; default?: unknown }[],
  testHealth: number,
): { w: number; h: number } {
  if (widget.kind === "bar") {
    return { w: Math.max(12, widget.width || 160), h: Math.max(6, widget.height || 16) };
  }
  if (widget.kind === "pips") {
    const count = Math.max(1, widget.maxCount || 1);
    const size = Math.max(8, widget.pipSize || 20);
    const gap = Math.max(0, widget.gap ?? 6);
    return { w: count * size + (count - 1) * gap, h: size };
  }
  if (widget.kind === "graphic") {
    return { w: Math.max(12, widget.width || 48), h: Math.max(12, widget.height || 48) };
  }
  const text = resolveLabelPreview(widget, roomName, variables, testHealth);
  const h = Math.max(10, widget.height || 20);
  const w = Math.max(h * 2.2, text.length * h * 0.62);
  return { w, h };
}

function ColorInput({
  label,
  value,
  fallback = "#d95d39",
  onChange,
  wide = false,
}: {
  label: string;
  value: string | undefined;
  fallback?: string;
  onChange: (next: string) => void;
  wide?: boolean;
}) {
  const safe = safeColorInput(value, fallback);
  return (
    <label className={`gi-field${wide ? " gi-field-wide" : ""}`}>
      {label}
      <div className="gi-color-row">
        <input
          type="color"
          aria-label={label}
          value={safe}
          onChange={(e) => onChange(e.target.value)}
        />
        <input
          type="text"
          aria-label={`${label} hex`}
          value={value ?? fallback}
          onChange={(e) => onChange(e.target.value)}
          spellCheck={false}
        />
      </div>
    </label>
  );
}

function AssetPicker({
  label,
  value,
  assets,
  allowEmpty = true,
  emptyLabel = "None",
  onChange,
  onImport,
  wide = false,
}: {
  label: string;
  value: string | undefined;
  assets: readonly string[];
  allowEmpty?: boolean;
  emptyLabel?: string;
  onChange: (next: string | undefined) => void;
  onImport?: () => void;
  wide?: boolean;
}) {
  const current = value ?? "";
  const missing = current && !assets.includes(current);
  return (
    <label className={`gi-field${wide ? " gi-field-wide" : ""}`}>
      {label}
      <div className="gi-inline-row">
        <select
          aria-label={label}
          value={current}
          onChange={(e) => onChange(e.target.value || undefined)}
        >
          {allowEmpty && <option value="">{emptyLabel}</option>}
          {missing && <option value={current}>Missing · {shortFile(current)}</option>}
          {assets.map((asset) => (
            <option key={asset} value={asset}>
              {asset}
            </option>
          ))}
        </select>
        {onImport && (
          <button
            type="button"
            className="gi-tool-btn"
            title="Import PNG or SVG artwork"
            aria-label={`Import artwork for ${label}`}
            onClick={onImport}
          >
            <Icon name="upload" size={13} />
          </button>
        )}
      </div>
    </label>
  );
}

function FontPicker({
  label,
  value,
  fonts,
  onChange,
  wide = false,
}: {
  label: string;
  value: string | undefined;
  fonts: readonly UiFontPreset[];
  onChange: (next: string | undefined) => void;
  wide?: boolean;
}) {
  const current = value ?? "";
  const missing = current && !fonts.some((f) => f.id === current || f.file === current);
  return (
    <label className={`gi-field${wide ? " gi-field-wide" : ""}`}>
      {label}
      <select
        aria-label={label}
        value={current}
        onChange={(e) => onChange(e.target.value || undefined)}
      >
        <option value="">Built-in pixel default</option>
        {missing && <option value={current}>Missing · {current}</option>}
        {fonts.map((font) => (
          <option key={font.id} value={font.id}>
            {font.name} ({font.size}px)
          </option>
        ))}
      </select>
    </label>
  );
}

function PipGlyph({ kind, color }: { kind: "heart" | "diamond"; color: string }) {
  if (kind === "heart") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path
          fill={color}
          stroke="rgba(0,0,0,0.45)"
          strokeWidth="1.4"
          d="M12 20.6l-1.4-1.3C5.4 14.6 2 11.5 2 7.7 2 4.6 4.4 2.3 7.5 2.3c1.8 0 3.5.9 4.5 2.2 1-1.3 2.7-2.2 4.5-2.2 3.1 0 5.5 2.3 5.5 5.4 0 3.8-3.4 6.9-8.6 11.6L12 20.6z"
        />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill={color}
        stroke="rgba(0,0,0,0.45)"
        strokeWidth="1.4"
        d="M12 2.5L21.5 12 12 21.5 2.5 12z"
      />
    </svg>
  );
}

type FontBakeResponse =
  | UiFontPreset
  | {
      font?: UiFontPreset;
      uiFonts?: UiFontPreset[];
      fonts?: UiFontPreset[];
      assetURLs?: Record<string, string>;
    }
  | null
  | undefined;

export function GameInterfaceWorkspace({
  project,
  roomId,
  roomName,
  roomBackdropUrl,
  value,
  onChange,
  variables,
  sounds,
  fonts,
  onFontsUpdated,
  onImportArtwork,
  onImportSound,
  onEditVariables,
  renderRoomHud,
}: GameInterfaceProps) {
  const doc = useMemo(() => {
    const base = defaultGameUi(project.config?.title || project.name);
    if (!value) return base;
    return {
      ...base,
      ...value,
      theme: {
        ...base.theme,
        ...value.theme,
        dialogueBox: {
          ...base.theme.dialogueBox!,
          ...(value.theme?.dialogueBox ?? {}),
        },
      },
      hud: {
        ...base.hud,
        ...value.hud,
        widgets: value.hud?.widgets ?? base.hud.widgets,
        roomOverrides: value.hud?.roomOverrides ?? {},
      },
      screens: {
        start: { ...base.screens.start, ...(value.screens?.start ?? {}) },
        pause: { ...base.screens.pause, ...(value.screens?.pause ?? {}) },
        victory: { ...base.screens.victory, ...(value.screens?.victory ?? {}) },
        gameover: { ...base.screens.gameover, ...(value.screens?.gameover ?? {}) },
      },
    };
  }, [value, project.config?.title, project.name]);

  const [section, setSection] = useState<InterfaceSection>("HUD");
  const allFonts = useMemo(() => mergeFontLists(doc.fonts, fonts), [doc.fonts, fonts]);
  const imageAssets = useMemo(() => project.assets.filter(isImageAsset), [project.assets]);

  // ── HUD Tab State ────────────────────────────────────────────────────────
  const [selectedWidgetId, setSelectedWidgetId] = useState<string | null>(
    () => doc.hud.widgets[0]?.id ?? null,
  );
  const [showBackdrop, setShowBackdrop] = useState(true);
  const [showSafeGuides, setShowSafeGuides] = useState(true);
  const [testHealth, setTestHealth] = useState(78);
  const [testEnergy, setTestEnergy] = useState(64);
  const hudViewportRef = useRef<HTMLDivElement>(null);
  const [dragPos, setDragPos] = useState<{ id: string; x: number; y: number } | null>(null);
  const dragState = useRef<{
    pointerId: number;
    widgetId: string;
    anchor: HudAnchor;
    startPos: { x: number; y: number };
    startClient: { x: number; y: number };
    scaleX: number;
    scaleY: number;
  } | null>(null);

  const selectedWidget = useMemo(
    () => doc.hud.widgets.find((w) => w.id === selectedWidgetId) ?? doc.hud.widgets[0] ?? null,
    [doc.hud.widgets, selectedWidgetId],
  );

  const refH = doc.referenceHeight > 0 ? doc.referenceHeight : 720;
  const refW = Math.round((refH * 16) / 9);
  const roomHudMode: RoomHudMode = doc.hud.roomOverrides?.[roomId] ?? "project";

  // ── Menus Tab State ──────────────────────────────────────────────────────
  const [selectedScreen, setSelectedScreen] = useState<ScreenKey>("start");
  const [focusedButtonIndex, setFocusedButtonIndex] = useState(0);
  const [newActionKind, setNewActionKind] = useState<MenuActionKind>("controls");
  const [importingMusic, setImportingMusic] = useState(false);

  const activeScreen = doc.screens[selectedScreen];
  const visibleButtons = useMemo(
    () => activeScreen.buttons.filter((b) => b.enabled),
    [activeScreen.buttons],
  );
  const safeFocusIndex = visibleButtons.length
    ? clamp(focusedButtonIndex, 0, visibleButtons.length - 1)
    : 0;

  // ── Fonts & Style Tab State ──────────────────────────────────────────────
  const [starterFonts, setStarterFonts] = useState<StarterFontOption[]>([
    ...FALLBACK_STARTER_FONTS,
  ]);
  const [fontBusyId, setFontBusyId] = useState<string | null>(null);
  const [fontError, setFontError] = useState("");
  const [rebakeTargetId, setRebakeTargetId] = useState<string | null>(null);
  const [rebakeDraft, setRebakeDraft] = useState<{
    size: number;
    outline: number;
    outlineColor: string;
    shadow: boolean;
  }>({ size: 32, outline: 2, outlineColor: "#0e1014", shadow: true });

  useEffect(() => {
    let active = true;
    invoke<StarterFontOption[] | { fonts?: StarterFontOption[] }>("starterUiFonts", {
      projectPath: project.path,
    })
      .then((res) => {
        if (!active) return;
        const list = Array.isArray(res) ? res : res?.fonts;
        if (Array.isArray(list) && list.length > 0) {
          setStarterFonts(list);
        }
      })
      .catch(() => {
        // Keep fallback cards cleanly when running outside desktop IPC.
      });
    return () => {
      active = false;
    };
  }, [project.path]);

  // ── Document Patch Helpers ───────────────────────────────────────────────
  function updateDoc(mutator: (draft: GameUiDocument) => void) {
    const next = structuredClone(doc);
    mutator(next);
    onChange(next);
  }

  function setRoomHudMode(mode: RoomHudMode) {
    updateDoc((next) => {
      const overrides = { ...(next.hud.roomOverrides ?? {}) };
      if (mode === "project") {
        delete overrides[roomId];
      } else {
        overrides[roomId] = mode;
      }
      next.hud.roomOverrides = overrides;
    });
  }

  function applyPreset(presetId: string) {
    const next = applyHudPreset(doc, presetId);
    onChange(next);
    setSelectedWidgetId(next.hud.widgets[0]?.id ?? null);
  }

  function patchWidget(id: string, patch: Partial<HudWidget>) {
    updateDoc((next) => {
      next.hud.widgets = next.hud.widgets.map((w) =>
        w.id === id ? ({ ...w, ...patch } as HudWidget) : w,
      );
    });
  }

  function addWidget(kind: HudWidget["kind"]) {
    const ids = doc.hud.widgets.map((w) => w.id);
    const names = doc.hud.widgets.map((w) => w.name);
    const offsetStep = (doc.hud.widgets.length % 6) * 28;
    let created: HudWidget;
    if (kind === "bar") {
      created = {
        id: uniqueId("hud-bar", ids),
        kind: "bar",
        name: uniqueName("Status Bar", names),
        binding: "health",
        maxValue: 100,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 26 + offsetStep },
        width: 210,
        height: 18,
        fillColor: doc.theme.accentColor || "#d95d39",
        backColor: "#1a1d22",
        borderColor: "#e6e1d6",
        showText: true,
        label: "HP",
        font: doc.theme.uiFont,
        textColor: doc.theme.textColor || "#f4f1ea",
        opacity: 0.96,
      };
    } else if (kind === "pips") {
      created = {
        id: uniqueId("hud-pips", ids),
        kind: "pips",
        name: uniqueName("Health Pips", names),
        binding: "health",
        maxCount: 5,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 26 + offsetStep },
        pipSize: 22,
        gap: 8,
        fullColor: "#d94e4e",
        emptyColor: "#2a2e35",
        opacity: 0.96,
      };
    } else if (kind === "graphic") {
      const texture = imageAssets[0] ?? "";
      created = {
        id: uniqueId("hud-art", ids),
        kind: "graphic",
        name: uniqueName(texture ? shortFile(texture).replace(/\.[^.]+$/, "") : "Emblem", names),
        texture,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 26 + offsetStep },
        width: 56,
        height: 56,
        rotation: 0,
        opacity: 1,
      };
    } else {
      created = {
        id: uniqueId("hud-label", ids),
        kind: "label",
        name: uniqueName("Counter", names),
        binding: variables.length ? "variable" : "text",
        variable: variables[0]?.id,
        text: variables.length ? `${variables[0].name || variables[0].id} {value}` : "SCORE 0",
        anchor: "TOP_RIGHT",
        position: { x: 28, y: 26 + offsetStep },
        height: 22,
        font: doc.theme.uiFont,
        color: doc.theme.textColor || "#f4f1ea",
        opacity: 0.95,
      };
    }
    updateDoc((next) => {
      next.hud.enabled = true;
      next.hud.widgets.push(created);
    });
    setSelectedWidgetId(created.id);
  }

  function moveWidget(index: number, delta: -1 | 1) {
    const target = index + delta;
    if (target < 0 || target >= doc.hud.widgets.length) return;
    updateDoc((next) => {
      const list = [...next.hud.widgets];
      const [item] = list.splice(index, 1);
      list.splice(target, 0, item);
      next.hud.widgets = list;
    });
  }

  function duplicateWidget(widget: HudWidget) {
    const clone = structuredClone(widget);
    clone.id = uniqueId(`hud-${widget.kind}`, doc.hud.widgets.map((w) => w.id));
    clone.name = uniqueName(`${widget.name} Copy`, doc.hud.widgets.map((w) => w.name));
    clone.position = { x: (widget.position?.x ?? 0) + 16, y: (widget.position?.y ?? 0) + 16 };
    updateDoc((next) => {
      next.hud.widgets.push(clone);
    });
    setSelectedWidgetId(clone.id);
  }

  function deleteWidget(id: string) {
    const idx = doc.hud.widgets.findIndex((w) => w.id === id);
    const remaining = doc.hud.widgets.filter((w) => w.id !== id);
    updateDoc((next) => {
      next.hud.widgets = remaining;
    });
    if (selectedWidget?.id === id) {
      const fallback = remaining[Math.min(idx, remaining.length - 1)] ?? null;
      setSelectedWidgetId(fallback?.id ?? null);
    }
  }

  // ── HUD Canvas Dragging ──────────────────────────────────────────────────
  function beginDrag(e: PointerEvent<HTMLButtonElement>, widget: HudWidget) {
    if (e.button !== 0 || !hudViewportRef.current) return;
    const rect = hudViewportRef.current.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    setSelectedWidgetId(widget.id);
    setDragPos(null);
    dragState.current = {
      pointerId: e.pointerId,
      widgetId: widget.id,
      anchor: widget.anchor,
      startPos: { x: widget.position?.x ?? 0, y: widget.position?.y ?? 0 },
      startClient: { x: e.clientX, y: e.clientY },
      scaleX: refW / rect.width,
      scaleY: refH / rect.height,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  }

  function computeDraggedPos(e: PointerEvent<HTMLButtonElement>): { id: string; x: number; y: number } | null {
    const d = dragState.current;
    if (!d || d.pointerId !== e.pointerId) return null;
    const a = ANCHOR_META[d.anchor] ?? ANCHOR_META.TOP_LEFT;
    const dx = Math.round((e.clientX - d.startClient.x) * d.scaleX) * (a.ax === 1 ? -1 : 1);
    const dy = Math.round((e.clientY - d.startClient.y) * d.scaleY) * (a.ay === 1 ? -1 : 1);
    return { id: d.widgetId, x: d.startPos.x + dx, y: d.startPos.y + dy };
  }

  function endDrag(e: PointerEvent<HTMLButtonElement>) {
    const d = dragState.current;
    const next = computeDraggedPos(e);
    if (d && next && (next.x !== d.startPos.x || next.y !== d.startPos.y)) {
      patchWidget(d.widgetId, { position: { x: next.x, y: next.y } });
    }
    dragState.current = null;
    setDragPos(null);
  }

  // ── Menu Screen Helpers ──────────────────────────────────────────────────
  function patchScreen(key: ScreenKey, patch: Partial<MenuScreenConfig>) {
    updateDoc((next) => {
      next.screens[key] = { ...next.screens[key], ...patch };
    });
  }

  function updateScreenButtons(key: ScreenKey, updater: (buttons: MenuButtonItem[]) => MenuButtonItem[]) {
    updateDoc((next) => {
      next.screens[key].buttons = updater([...next.screens[key].buttons]);
    });
  }

  async function handleImportScreenMusic() {
    if (!onImportSound || importingMusic) return;
    setImportingMusic(true);
    try {
      const imported = await onImportSound();
      if (imported) {
        patchScreen(selectedScreen, { music: imported });
      }
    } finally {
      setImportingMusic(false);
    }
  }

  // ── Theme & Font Helpers ─────────────────────────────────────────────────
  function patchTheme(patch: Partial<UiTheme>) {
    updateDoc((next) => {
      next.theme = { ...next.theme, ...patch };
    });
  }

  function patchDialogueBox(patch: Partial<NonNullable<UiTheme["dialogueBox"]>>) {
    updateDoc((next) => {
      next.theme.dialogueBox = {
        anchor: "BOTTOM",
        height: 156,
        margin: 28,
        speakerColor: next.theme.accentColor,
        ...(next.theme.dialogueBox ?? {}),
        ...patch,
      };
    });
  }

  function applyBakedFontResult(result: FontBakeResponse) {
    if (!result) return;
    const bakedFont: UiFontPreset | undefined =
      "file" in result && typeof result.file === "string"
        ? (result as UiFontPreset)
        : "font" in result
          ? result.font
          : undefined;
    const returnedList =
      "uiFonts" in result && Array.isArray(result.uiFonts)
        ? result.uiFonts
        : "fonts" in result && Array.isArray(result.fonts)
          ? result.fonts
          : undefined;
    const assetURLs = "assetURLs" in result ? result.assetURLs : undefined;

    const merged = mergeFontLists(
      bakedFont ? [bakedFont] : [],
      returnedList ?? allFonts,
    );
    onFontsUpdated(merged, assetURLs);

    updateDoc((next) => {
      next.fonts = mergeFontLists(bakedFont ? [bakedFont] : [], returnedList ?? next.fonts);
      if (bakedFont) {
        if (!next.theme.displayFont) next.theme.displayFont = bakedFont.id;
        if (!next.theme.uiFont) next.theme.uiFont = bakedFont.id;
        if (!next.theme.dialogueFont) next.theme.dialogueFont = bakedFont.id;
      }
    });
  }

  async function bakeStarterFont(starter: StarterFontOption) {
    setFontError("");
    setFontBusyId(starter.id);
    try {
      const source = await invoke<FontBakeInput>("readStarterFontSource", {
        starterId: starter.id,
        fontId: starter.id,
        name: starter.name,
        size: starter.defaultSize,
        outline: starter.defaultOutline,
        shadow: starter.defaultShadow,
      });
      const baked = await bakeFontInBrowser(source);
      const res = await invoke<FontBakeResponse>("saveBakedUiFont", baked);
      applyBakedFontResult(res);
    } catch (err) {
      setFontError(errorText(err));
    } finally {
      setFontBusyId(null);
    }
  }

  async function importCustomFont() {
    setFontError("");
    setFontBusyId("__import__");
    try {
      const picked = await invoke<Omit<FontBakeInput, "size" | "outline" | "outlineColor" | "shadow"> | null>("pickUiFontSource");
      if (!picked) return;
      const baked = await bakeFontInBrowser({
        ...picked,
        size: 32,
        outline: 2,
        outlineColor: "#141412",
        shadow: true,
      });
      const res = await invoke<FontBakeResponse>("saveBakedUiFont", baked);
      applyBakedFontResult(res);
    } catch (err) {
      setFontError(errorText(err));
    } finally {
      setFontBusyId(null);
    }
  }

  async function rebakeFont(font: UiFontPreset) {
    setFontError("");
    setFontBusyId(font.id);
    try {
      const source = await invoke<Omit<FontBakeInput, "size" | "outline" | "outlineColor" | "shadow">>("readExistingFontSource", {
        fontId: font.id,
        name: font.name,
      });
      const baked = await bakeFontInBrowser({
        ...source,
        size: rebakeDraft.size,
        outline: rebakeDraft.outline,
        outlineColor: rebakeDraft.outlineColor,
        shadow: rebakeDraft.shadow,
      });
      const res = await invoke<FontBakeResponse>("saveBakedUiFont", baked);
      applyBakedFontResult(res);
      setRebakeTargetId(null);
    } catch (err) {
      setFontError(errorText(err));
    } finally {
      setFontBusyId(null);
    }
  }

  function removeFont(fontId: string) {
    const remaining = allFonts.filter((f) => f.id !== fontId);
    onFontsUpdated(remaining);
    updateDoc((next) => {
      next.fonts = next.fonts.filter((f) => f.id !== fontId);
      if (next.theme.displayFont === fontId) next.theme.displayFont = undefined;
      if (next.theme.uiFont === fontId) next.theme.uiFont = undefined;
      if (next.theme.dialogueFont === fontId) next.theme.dialogueFont = undefined;
    });
    if (rebakeTargetId === fontId) setRebakeTargetId(null);
  }

  // ── HUD Render Helpers ───────────────────────────────────────────────────
  function renderWidgetPreview(widget: HudWidget) {
    const opacity = widget.opacity ?? 1;
    if (widget.kind === "bar") {
      const maxVal = Math.max(1, widget.maxValue ?? 100);
      const pct =
        widget.binding === "health"
          ? testHealth
          : widget.binding === "energy"
            ? testEnergy
            : 72;
      const ratio = clamp(pct / 100, 0, 1);
      const curVal = Math.round(maxVal * ratio);
      const fillUrl = widget.fillTexture ? project.assetURLs[widget.fillTexture] : undefined;
      const frameUrl = widget.frameTexture ? project.assetURLs[widget.frameTexture] : undefined;
      const barFont = fontPreviewFamily(widget.font || doc.theme.uiFont, allFonts);
      const readout = [widget.label?.trim(), `${curVal}/${maxVal}`].filter(Boolean).join(" ");
      return (
        <div
          className="gi-bar-box"
          style={{
            opacity,
            backgroundColor: frameUrl ? "transparent" : widget.backColor,
            border: frameUrl
              ? "none"
              : widget.borderColor
                ? `1.5px solid ${widget.borderColor}`
                : "none",
          }}
        >
          {fillUrl ? (
            <div className="gi-bar-fill-img-clip" style={{ width: `${ratio * 100}%` }}>
              <img
                src={fillUrl}
                alt=""
                draggable={false}
                style={{ width: ratio > 0 ? `${(1 / ratio) * 100}%` : "100%" }}
              />
            </div>
          ) : (
            <div
              className="gi-bar-fill"
              style={{ width: `${ratio * 100}%`, backgroundColor: widget.fillColor }}
            />
          )}
          {frameUrl && (
            <img className="gi-bar-frame-img" src={frameUrl} alt="" draggable={false} />
          )}
          {widget.showText && (
            <span
              className="gi-bar-readout"
              style={{
                color: widget.textColor || doc.theme.textColor || "#ffffff",
                fontFamily: barFont,
                fontSize: "clamp(8px, 1.05vw, 13px)",
              }}
            >
              {readout}
            </span>
          )}
        </div>
      );
    }

    if (widget.kind === "pips") {
      const count = Math.max(1, widget.maxCount || 1);
      const filledCount =
        widget.binding === "health"
          ? Math.round((testHealth / 100) * count)
          : Math.round(count * 0.7);
      const fullUrl = widget.fullTexture ? project.assetURLs[widget.fullTexture] : undefined;
      const emptyUrl = widget.emptyTexture ? project.assetURLs[widget.emptyTexture] : undefined;
      const glyphKind = widget.binding === "health" ? "heart" : "diamond";
      const totalWidth = Math.max(1, count * widget.pipSize + Math.max(0, count - 1) * widget.gap);
      const pipWidthPct = (widget.pipSize / totalWidth) * 100;
      const gapPct = (widget.gap / totalWidth) * 100;
      return (
        <div className="gi-pips-row" style={{ opacity, gap: `${gapPct}%` }}>
          {Array.from({ length: count }, (_, i) => {
            const full = i < filledCount;
            const artUrl = full ? fullUrl : emptyUrl;
            return (
              <span key={i} className="gi-pip-item" style={{ width: `${pipWidthPct}%` }}>
                {artUrl ? (
                  <img src={artUrl} alt="" draggable={false} />
                ) : (
                  <PipGlyph kind={glyphKind} color={full ? widget.fullColor : widget.emptyColor} />
                )}
              </span>
            );
          })}
        </div>
      );
    }

    if (widget.kind === "graphic") {
      const artUrl = widget.texture ? project.assetURLs[widget.texture] : undefined;
      return artUrl ? (
        <img
          className="gi-graphic-img"
          src={artUrl}
          alt=""
          draggable={false}
          style={{
            opacity,
            transform: widget.rotation ? `rotate(${-widget.rotation}deg)` : undefined,
          }}
        />
      ) : (
        <div className="gi-missing-art" style={{ opacity }}>
          <Icon name="asset" size={16} />
        </div>
      );
    }

    const previewText = resolveLabelPreview(widget, roomName, variables, testHealth);
    const labelFont = fontPreviewFamily(widget.font || doc.theme.uiFont, allFonts);
    const fontScalePx = clamp((widget.height / refH) * 520, 9, 36);
    return (
      <div
        className="gi-label-box"
        style={{
          opacity,
          color: widget.color || doc.theme.textColor || "#ffffff",
          fontFamily: labelFont,
          fontSize: `${fontScalePx}px`,
        }}
      >
        {previewText}
      </div>
    );
  }

  // ── Menu Button Style Calculator ─────────────────────────────────────────
  function menuButtonInlineStyle(
    screen: MenuScreenConfig,
    focused: boolean,
  ): CSSProperties {
    const accent = doc.theme.accentColor || "#d95d39";
    const panelBg = hexToRgba(doc.theme.panelColor, doc.theme.panelOpacity ?? 0.88);
    const border = doc.theme.borderColor || "#3c414a";
    const text = doc.theme.textColor || "#f4f1ea";
    const uiFont = fontPreviewFamily(doc.theme.uiFont, allFonts);
    const btnArtUrl = screen.buttonTexture ? project.assetURLs[screen.buttonTexture] : undefined;

    if (screen.buttonStyle === "textured" && btnArtUrl) {
      return {
        fontFamily: uiFont,
        color: text,
        backgroundImage: `url(${btnArtUrl})`,
        backgroundSize: "100% 100%",
        backgroundColor: "transparent",
        border: focused ? `2px solid ${accent}` : "1px solid transparent",
        transform: focused ? "scale(1.03)" : undefined,
      };
    }
    if (screen.buttonStyle === "outline") {
      return {
        fontFamily: uiFont,
        color: focused ? accent : text,
        backgroundColor: focused ? hexToRgba(accent, 0.16) : hexToRgba(doc.theme.panelColor, 0.35),
        border: `1.5px solid ${focused ? accent : border}`,
      };
    }
    if (screen.buttonStyle === "minimal") {
      return {
        fontFamily: uiFont,
        color: focused ? accent : text,
        backgroundColor: focused ? hexToRgba(accent, 0.12) : "transparent",
        border: "1px solid transparent",
        borderBottom: focused ? `2px solid ${accent}` : "2px solid transparent",
        borderRadius: 0,
      };
    }
    // solid
    return {
      fontFamily: uiFont,
      color: focused ? "#ffffff" : text,
      backgroundColor: focused ? accent : panelBg,
      border: `1px solid ${focused ? accent : border}`,
    };
  }

  // ── Dialogue Preview Styles ──────────────────────────────────────────────
  const dialogueBox = doc.theme.dialogueBox ?? {
    anchor: "BOTTOM" as const,
    height: 156,
    margin: 28,
    speakerColor: doc.theme.accentColor,
  };
  const dialoguePanelArt = dialogueBox.backgroundTexture
    ? project.assetURLs[dialogueBox.backgroundTexture]
    : undefined;
  const dialogueHeightPct = clamp((dialogueBox.height / refH) * 100, 14, 52);
  const dialogueMarginVPct = clamp((dialogueBox.margin / refH) * 100, 1.5, 14);
  const dialogueMarginHPct = clamp((dialogueBox.margin / refW) * 100, 2, 16);

  return (
    <section className="gi-workspace" aria-label="Game interface workspace">
      <div className="gi-subtabs">
        <PurposeTabs
          label="Interface sections"
          items={SECTIONS}
          value={section}
          onChange={setSection}
        />
        <div className="gi-subtabs-meta">
          <span>Active room</span>
          <strong>{roomName}</strong>
        </div>
      </div>

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* TAB 1: HUD                                                          */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {section === "HUD" && (
        <div className="gi-body">
          <div className="gi-control-bar">
            <div className="gi-bar-group" role="group" aria-label="HUD quick-start presets">
              <span className="gi-bar-label">Quick-start</span>
              {HUD_PRESETS.map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  className="gi-pill"
                  title={preset.description}
                  onClick={() => applyPreset(preset.id)}
                >
                  <Icon name="sparks" size={12} />
                  {preset.name}
                </button>
              ))}
            </div>

            <div className="gi-bar-group" role="group" aria-label={`HUD mode for ${roomName}`}>
              <span className="gi-bar-label">In {roomName}</span>
              <div className="gi-segmented">
                <button
                  type="button"
                  aria-pressed={roomHudMode === "project"}
                  onClick={() => setRoomHudMode("project")}
                >
                  Project HUD
                </button>
                <button
                  type="button"
                  aria-pressed={roomHudMode === "custom"}
                  onClick={() => setRoomHudMode("custom")}
                >
                  Custom for this room
                </button>
                <button
                  type="button"
                  aria-pressed={roomHudMode === "hidden"}
                  onClick={() => setRoomHudMode("hidden")}
                >
                  Hide in this room
                </button>
              </div>
            </div>
          </div>

          {roomHudMode === "hidden" ? (
            <div className="gi-hidden-stage">
              <div className="gi-hidden-banner" role="status">
                <h3>
                  <Icon name="hidden" size={16} />
                  HUD hidden in {roomName}
                </h3>
                <p>
                  HUD hidden in {roomName} — ideal for cutscenes or title rooms. Your project-wide
                  HUD remains active across all other rooms.
                </p>
                <button
                  type="button"
                  className="gi-tool-btn primary"
                  onClick={() => setRoomHudMode("project")}
                >
                  Use Project HUD in {roomName}
                </button>
              </div>
            </div>
          ) : roomHudMode === "custom" ? (
            <div className="gi-custom-room-stage">
              {renderRoomHud ? (
                renderRoomHud()
              ) : (
                <div className="gi-hidden-stage">
                  <div className="gi-hidden-banner">
                    <h3>Custom HUD enabled for {roomName}</h3>
                    <p>
                      This room uses its own per-room HUD layout instead of the shared project HUD.
                    </p>
                    <button
                      type="button"
                      className="gi-tool-btn primary"
                      onClick={() => setRoomHudMode("project")}
                    >
                      Switch back to Project HUD
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="gi-split">
              {/* Left Column: 16:9 Interactive HUD Canvas + Scrubbers */}
              <div className="gi-stage-col">
                <div className="gi-canvas-card">
                  <div className="gi-stage-toolbar">
                    <div className="gi-stage-toolbar-group">
                      <button
                        type="button"
                        className="gi-tool-btn"
                        aria-pressed={showBackdrop && !!roomBackdropUrl}
                        disabled={!roomBackdropUrl}
                        title={
                          roomBackdropUrl
                            ? "Preview against current room artwork"
                            : "Add room background art to preview contrast"
                        }
                        onClick={() => setShowBackdrop((prev) => !prev)}
                      >
                        <Icon name="paintbox" size={13} />
                        Room backdrop
                      </button>
                      <button
                        type="button"
                        className="gi-tool-btn"
                        aria-pressed={showSafeGuides}
                        onClick={() => setShowSafeGuides((prev) => !prev)}
                      >
                        <Icon name="fit" size={13} />
                        Safe guides
                      </button>
                    </div>

                    <div className="gi-stage-toolbar-group" role="group" aria-label="Add HUD widget">
                      <button
                        type="button"
                        className="gi-tool-btn"
                        onClick={() => addWidget("bar")}
                      >
                        <Icon name="plus" size={12} />
                        Bar
                      </button>
                      <button
                        type="button"
                        className="gi-tool-btn"
                        onClick={() => addWidget("pips")}
                      >
                        <Icon name="plus" size={12} />
                        Pip row
                      </button>
                      <button
                        type="button"
                        className="gi-tool-btn"
                        onClick={() => addWidget("graphic")}
                      >
                        <Icon name="plus" size={12} />
                        Graphic
                      </button>
                      <button
                        type="button"
                        className="gi-tool-btn"
                        onClick={() => addWidget("label")}
                      >
                        <Icon name="plus" size={12} />
                        Text / Counter
                      </button>
                    </div>
                  </div>

                  <div className="gi-viewport-wrap">
                    <div
                      ref={hudViewportRef}
                      className="gi-viewport"
                      role="group"
                      aria-label="Live 16:9 HUD layout canvas"
                    >
                      {showBackdrop && roomBackdropUrl && (
                        <img
                          className="gi-backdrop-img"
                          src={roomBackdropUrl}
                          alt=""
                          draggable={false}
                        />
                      )}
                      {showSafeGuides && <div className="gi-safe-guides" aria-hidden="true" />}

                      {doc.hud.widgets.map((widget) => {
                        const a = ANCHOR_META[widget.anchor] ?? ANCHOR_META.TOP_LEFT;
                        const pos =
                          dragPos && dragPos.id === widget.id
                            ? { x: dragPos.x, y: dragPos.y }
                            : widget.position ?? { x: 0, y: 0 };
                        const { w, h } = widgetDimensions(widget, roomName, variables, testHealth);
                        const x = (refW - w) * a.ax + (a.ax === 1 ? -1 : 1) * pos.x;
                        const y = (refH - h) * a.ay + (a.ay === 1 ? -1 : 1) * pos.y;
                        const isSelected = selectedWidget?.id === widget.id;

                        return (
                          <button
                            key={widget.id}
                            type="button"
                            className="gi-widget"
                            aria-label={`Move ${widget.name}`}
                            aria-pressed={isSelected}
                            style={{
                              left: `${(x / refW) * 100}%`,
                              top: `${(y / refH) * 100}%`,
                              width: `${(w / refW) * 100}%`,
                              height: `${(h / refH) * 100}%`,
                            }}
                            onPointerDown={(e) => beginDrag(e, widget)}
                            onPointerMove={(e) => {
                              if (dragState.current?.pointerId === e.pointerId) {
                                setDragPos(computeDraggedPos(e));
                              }
                            }}
                            onPointerUp={endDrag}
                            onLostPointerCapture={() => {
                              dragState.current = null;
                              setDragPos(null);
                            }}
                            onClick={() => setSelectedWidgetId(widget.id)}
                            onKeyDown={(e) => {
                              const dx =
                                Number(e.key === "ArrowRight") - Number(e.key === "ArrowLeft");
                              const dy =
                                Number(e.key === "ArrowDown") - Number(e.key === "ArrowUp");
                              if (!dx && !dy) return;
                              e.preventDefault();
                              e.stopPropagation();
                              setSelectedWidgetId(widget.id);
                              const step = e.shiftKey ? 10 : 1;
                              patchWidget(widget.id, {
                                position: {
                                  x: pos.x + dx * step * (a.ax === 1 ? -1 : 1),
                                  y: pos.y + dy * step * (a.ay === 1 ? -1 : 1),
                                },
                              });
                            }}
                          >
                            {renderWidgetPreview(widget)}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="gi-viewport-hint">
                    <span>
                      Drag widgets to position · Arrow keys nudge <code>1px</code> (
                      <code>Shift+Arrow</code> = <code>10px</code>)
                    </span>
                    <code>
                      {refW} × {refH}
                    </code>
                  </div>
                </div>

                {/* Live Test Scrubbers Strip */}
                <div className="gi-scrubbers" role="group" aria-label="Live HUD test scrubbers">
                  <label className="gi-scrubber">
                    <span className="gi-scrubber-name">
                      <span className="gi-scrubber-dot" style={{ background: "#d95d39" }} />
                      Health
                    </span>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={testHealth}
                      aria-label="Test health percentage"
                      onChange={(e) => setTestHealth(Number(e.target.value))}
                    />
                    <output>{testHealth}%</output>
                  </label>
                  <label className="gi-scrubber">
                    <span className="gi-scrubber-name">
                      <span className="gi-scrubber-dot" style={{ background: "#3b8ea5" }} />
                      Energy
                    </span>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={testEnergy}
                      aria-label="Test energy percentage"
                      onChange={(e) => setTestEnergy(Number(e.target.value))}
                    />
                    <output>{testEnergy}%</output>
                  </label>
                </div>
              </div>

              {/* Right Column: Layers + Widget Inspector */}
              <aside className="gi-inspector-col" aria-label="HUD layers and widget inspector">
                <div className="gi-inspector-section">
                  <div className="gi-section-head">
                    <h3>Widget Layers ({doc.hud.widgets.length})</h3>
                    <div className="gi-section-actions">
                      {onEditVariables && (
                        <button
                          type="button"
                          className="gi-tool-btn"
                          onClick={onEditVariables}
                        >
                          Variables
                        </button>
                      )}
                    </div>
                  </div>

                  {doc.hud.widgets.length === 0 ? (
                    <p className="empty">
                      No HUD widgets yet. Use a Quick-start preset or add a bar, pip row, graphic,
                      or label above.
                    </p>
                  ) : (
                    <ul className="gi-layer-list">
                      {doc.hud.widgets.map((widget, index) => {
                        const isSelected = selectedWidget?.id === widget.id;
                        return (
                          <li
                            key={widget.id}
                            className={`gi-layer-row${isSelected ? " selected" : ""}`}
                          >
                            <button
                              type="button"
                              className="gi-layer-select"
                              aria-pressed={isSelected}
                              onClick={() => setSelectedWidgetId(widget.id)}
                            >
                              <span className="gi-layer-badge">{WIDGET_BADGE[widget.kind]}</span>
                              <span className="gi-layer-name">{widget.name || "Untitled"}</span>
                            </button>
                            <div className="gi-layer-tools">
                              <button
                                type="button"
                                className="gi-icon-btn"
                                title="Move up"
                                aria-label={`Move ${widget.name} up`}
                                disabled={index === 0}
                                onClick={() => moveWidget(index, -1)}
                              >
                                <Icon name="up" size={12} />
                              </button>
                              <button
                                type="button"
                                className="gi-icon-btn"
                                title="Move down"
                                aria-label={`Move ${widget.name} down`}
                                disabled={index === doc.hud.widgets.length - 1}
                                onClick={() => moveWidget(index, 1)}
                              >
                                <Icon name="down" size={12} />
                              </button>
                              <button
                                type="button"
                                className="gi-icon-btn"
                                title="Duplicate widget"
                                aria-label={`Duplicate ${widget.name}`}
                                onClick={() => duplicateWidget(widget)}
                              >
                                <Icon name="copy" size={12} />
                              </button>
                              <button
                                type="button"
                                className="gi-icon-btn danger"
                                title="Delete widget"
                                aria-label={`Delete ${widget.name}`}
                                onClick={() => deleteWidget(widget.id)}
                              >
                                <Icon name="trash" size={12} />
                              </button>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>

                {selectedWidget && (
                  <div className="gi-inspector-section" key={selectedWidget.id}>
                    <div className="gi-section-head">
                      <h3>{selectedWidget.name || "Widget Properties"}</h3>
                      <span className="gi-badge">{WIDGET_BADGE[selectedWidget.kind]}</span>
                    </div>

                    <div className="gi-form-grid">
                      <label className="gi-field gi-field-wide">
                        Name
                        <input
                          type="text"
                          value={selectedWidget.name}
                          onChange={(e) =>
                            patchWidget(selectedWidget.id, { name: e.target.value })
                          }
                        />
                      </label>

                      <div className="gi-field gi-field-wide">
                        <span>Anchor</span>
                        <div className="gi-anchor-wrap">
                          <div
                            className="gi-anchor-grid"
                            role="group"
                            aria-label="9-point screen anchor"
                          >
                            {ANCHOR_ORDER.map((anchorKey) => {
                              const meta = ANCHOR_META[anchorKey];
                              const active = selectedWidget.anchor === anchorKey;
                              return (
                                <button
                                  key={anchorKey}
                                  type="button"
                                  className="gi-anchor-cell"
                                  title={`${meta.label} (${meta.short})`}
                                  aria-label={`Anchor ${meta.label}`}
                                  aria-pressed={active}
                                  onClick={() =>
                                    patchWidget(selectedWidget.id, { anchor: anchorKey })
                                  }
                                >
                                  <span aria-hidden="true" />
                                </button>
                              );
                            })}
                          </div>
                          <div className="gi-anchor-caption">
                            <span>{ANCHOR_META[selectedWidget.anchor]?.label ?? "Top Left"}</span>
                            <small>Pinned to screen edge</small>
                          </div>
                        </div>
                      </div>

                      <Num
                        label="Offset X"
                        value={selectedWidget.position?.x ?? 0}
                        change={(x) =>
                          patchWidget(selectedWidget.id, {
                            position: { x, y: selectedWidget.position?.y ?? 0 },
                          })
                        }
                      />
                      <Num
                        label="Offset Y"
                        value={selectedWidget.position?.y ?? 0}
                        change={(y) =>
                          patchWidget(selectedWidget.id, {
                            position: { x: selectedWidget.position?.x ?? 0, y },
                          })
                        }
                      />

                      <label className="gi-field gi-field-wide">
                        Opacity
                        <div className="gi-range-row">
                          <input
                            type="range"
                            min={0}
                            max={100}
                            aria-label="Widget opacity"
                            value={Math.round((selectedWidget.opacity ?? 1) * 100)}
                            onChange={(e) =>
                              patchWidget(selectedWidget.id, {
                                opacity: Number(e.target.value) / 100,
                              })
                            }
                          />
                          <output>{Math.round((selectedWidget.opacity ?? 1) * 100)}%</output>
                        </div>
                      </label>

                      {/* BAR-SPECIFIC FIELDS */}
                      {selectedWidget.kind === "bar" && (
                        <>
                          <label className="gi-field">
                            Tracks
                            <select
                              value={selectedWidget.binding}
                              onChange={(e) =>
                                patchWidget(selectedWidget.id, {
                                  binding: e.target.value as HudBarWidget["binding"],
                                })
                              }
                            >
                              <option value="health">Health</option>
                              <option value="energy">Energy</option>
                              <option value="variable">Variable</option>
                            </select>
                          </label>

                          <Num
                            label="Max value"
                            value={selectedWidget.maxValue ?? 100}
                            min={1}
                            positive
                            change={(maxValue) => patchWidget(selectedWidget.id, { maxValue })}
                          />

                          {selectedWidget.binding === "variable" && (
                            <label className="gi-field gi-field-wide">
                              Variable
                              <select
                                value={selectedWidget.variable ?? ""}
                                onChange={(e) =>
                                  patchWidget(selectedWidget.id, { variable: e.target.value })
                                }
                              >
                                <option value="">Choose variable…</option>
                                {selectedWidget.variable &&
                                  !variables.some((v) => v.id === selectedWidget.variable) && (
                                    <option value={selectedWidget.variable}>
                                      {selectedWidget.variable}
                                    </option>
                                  )}
                                {variables.map((v) => (
                                  <option key={v.id} value={v.id}>
                                    {v.name || v.id}
                                  </option>
                                ))}
                              </select>
                            </label>
                          )}

                          <Num
                            label="Width"
                            value={selectedWidget.width}
                            min={12}
                            positive
                            change={(width) => patchWidget(selectedWidget.id, { width })}
                          />
                          <Num
                            label="Height"
                            value={selectedWidget.height}
                            min={4}
                            positive
                            change={(height) => patchWidget(selectedWidget.id, { height })}
                          />

                          <ColorInput
                            label="Fill color"
                            value={selectedWidget.fillColor}
                            fallback="#d95d39"
                            onChange={(fillColor) => patchWidget(selectedWidget.id, { fillColor })}
                          />
                          <ColorInput
                            label="Back color"
                            value={selectedWidget.backColor}
                            fallback="#1a1d22"
                            onChange={(backColor) => patchWidget(selectedWidget.id, { backColor })}
                          />
                          <ColorInput
                            label="Border color"
                            value={selectedWidget.borderColor}
                            fallback="#e6e1d6"
                            onChange={(borderColor) =>
                              patchWidget(selectedWidget.id, { borderColor })
                            }
                            wide
                          />

                          <AssetPicker
                            label="Custom frame art"
                            value={selectedWidget.frameTexture}
                            assets={imageAssets}
                            emptyLabel="Built-in crisp border"
                            onChange={(frameTexture) =>
                              patchWidget(selectedWidget.id, { frameTexture })
                            }
                            onImport={onImportArtwork}
                            wide
                          />
                          <AssetPicker
                            label="Custom fill art"
                            value={selectedWidget.fillTexture}
                            assets={imageAssets}
                            emptyLabel="Solid fill color"
                            onChange={(fillTexture) =>
                              patchWidget(selectedWidget.id, { fillTexture })
                            }
                            onImport={onImportArtwork}
                            wide
                          />

                          <label className="gi-switch gi-field-wide">
                            <input
                              type="checkbox"
                              checked={!!selectedWidget.showText}
                              onChange={(e) =>
                                patchWidget(selectedWidget.id, { showText: e.target.checked })
                              }
                            />
                            Show readout text
                          </label>

                          {selectedWidget.showText && (
                            <>
                              <label className="gi-field">
                                Label prefix
                                <input
                                  type="text"
                                  value={selectedWidget.label ?? ""}
                                  placeholder="HP"
                                  onChange={(e) =>
                                    patchWidget(selectedWidget.id, { label: e.target.value })
                                  }
                                />
                              </label>
                              <ColorInput
                                label="Text color"
                                value={selectedWidget.textColor}
                                fallback="#f4f1ea"
                                onChange={(textColor) =>
                                  patchWidget(selectedWidget.id, { textColor })
                                }
                              />
                              <FontPicker
                                label="Font"
                                value={selectedWidget.font}
                                fonts={allFonts}
                                onChange={(font) => patchWidget(selectedWidget.id, { font })}
                                wide
                              />
                            </>
                          )}
                        </>
                      )}

                      {/* PIPS-SPECIFIC FIELDS */}
                      {selectedWidget.kind === "pips" && (
                        <>
                          <label className="gi-field">
                            Tracks
                            <select
                              value={selectedWidget.binding}
                              onChange={(e) =>
                                patchWidget(selectedWidget.id, {
                                  binding: e.target.value as HudPipsWidget["binding"],
                                })
                              }
                            >
                              <option value="health">Health</option>
                              <option value="variable">Variable</option>
                            </select>
                          </label>

                          <Num
                            label="Max icons"
                            value={selectedWidget.maxCount}
                            min={1}
                            max={30}
                            positive
                            change={(maxCount) =>
                              patchWidget(selectedWidget.id, {
                                maxCount: Math.round(clamp(maxCount, 1, 30)),
                              })
                            }
                          />

                          {selectedWidget.binding === "variable" && (
                            <label className="gi-field gi-field-wide">
                              Variable
                              <select
                                value={selectedWidget.variable ?? ""}
                                onChange={(e) =>
                                  patchWidget(selectedWidget.id, { variable: e.target.value })
                                }
                              >
                                <option value="">Choose variable…</option>
                                {selectedWidget.variable &&
                                  !variables.some((v) => v.id === selectedWidget.variable) && (
                                    <option value={selectedWidget.variable}>
                                      {selectedWidget.variable}
                                    </option>
                                  )}
                                {variables.map((v) => (
                                  <option key={v.id} value={v.id}>
                                    {v.name || v.id}
                                  </option>
                                ))}
                              </select>
                            </label>
                          )}

                          <Num
                            label="Icon size"
                            value={selectedWidget.pipSize}
                            min={8}
                            positive
                            change={(pipSize) => patchWidget(selectedWidget.id, { pipSize })}
                          />
                          <Num
                            label="Spacing"
                            value={selectedWidget.gap}
                            min={0}
                            change={(gap) => patchWidget(selectedWidget.id, { gap })}
                          />

                          <ColorInput
                            label="Full color"
                            value={selectedWidget.fullColor}
                            fallback="#d94e4e"
                            onChange={(fullColor) => patchWidget(selectedWidget.id, { fullColor })}
                          />
                          <ColorInput
                            label="Empty color"
                            value={selectedWidget.emptyColor}
                            fallback="#2a2e35"
                            onChange={(emptyColor) =>
                              patchWidget(selectedWidget.id, { emptyColor })
                            }
                          />

                          <AssetPicker
                            label="Custom full icon art"
                            value={selectedWidget.fullTexture}
                            assets={imageAssets}
                            emptyLabel="Built-in icon"
                            onChange={(fullTexture) =>
                              patchWidget(selectedWidget.id, { fullTexture })
                            }
                            onImport={onImportArtwork}
                            wide
                          />
                          <AssetPicker
                            label="Custom empty icon art"
                            value={selectedWidget.emptyTexture}
                            assets={imageAssets}
                            emptyLabel="Built-in icon"
                            onChange={(emptyTexture) =>
                              patchWidget(selectedWidget.id, { emptyTexture })
                            }
                            onImport={onImportArtwork}
                            wide
                          />
                        </>
                      )}

                      {/* GRAPHIC-SPECIFIC FIELDS */}
                      {selectedWidget.kind === "graphic" && (
                        <>
                          <AssetPicker
                            label="Artwork (PNG / SVG)"
                            value={selectedWidget.texture}
                            assets={imageAssets}
                            allowEmpty={false}
                            onChange={(texture) =>
                              patchWidget(selectedWidget.id, { texture: texture ?? "" })
                            }
                            onImport={onImportArtwork}
                            wide
                          />
                          <Num
                            label="Width"
                            value={selectedWidget.width}
                            min={4}
                            positive
                            change={(width) => patchWidget(selectedWidget.id, { width })}
                          />
                          <Num
                            label="Height"
                            value={selectedWidget.height}
                            min={4}
                            positive
                            change={(height) => patchWidget(selectedWidget.id, { height })}
                          />
                          <Num
                            label="Rotation (deg)"
                            value={selectedWidget.rotation ?? 0}
                            change={(rotation) => patchWidget(selectedWidget.id, { rotation })}
                          />
                        </>
                      )}

                      {/* LABEL-SPECIFIC FIELDS */}
                      {selectedWidget.kind === "label" && (
                        <>
                          <label className="gi-field gi-field-wide">
                            Displays
                            <select
                              value={selectedWidget.binding}
                              onChange={(e) =>
                                patchWidget(selectedWidget.id, {
                                  binding: e.target.value as HudLabelWidget["binding"],
                                })
                              }
                            >
                              <option value="health">Health</option>
                              <option value="variable">Variable</option>
                              <option value="room">Room name</option>
                              <option value="text">Static text</option>
                            </select>
                          </label>

                          <label className="gi-field gi-field-wide">
                            Text / Prefix
                            <input
                              type="text"
                              value={selectedWidget.text}
                              placeholder={
                                selectedWidget.binding === "text" ? "Hello" : "COINS {value}"
                              }
                              onChange={(e) =>
                                patchWidget(selectedWidget.id, { text: e.target.value })
                              }
                            />
                          </label>

                          {selectedWidget.binding === "variable" && (
                            <label className="gi-field gi-field-wide">
                              Variable
                              <select
                                value={selectedWidget.variable ?? ""}
                                onChange={(e) =>
                                  patchWidget(selectedWidget.id, { variable: e.target.value })
                                }
                              >
                                <option value="">Choose variable…</option>
                                {selectedWidget.variable &&
                                  !variables.some((v) => v.id === selectedWidget.variable) && (
                                    <option value={selectedWidget.variable}>
                                      {selectedWidget.variable}
                                    </option>
                                  )}
                                {variables.map((v) => (
                                  <option key={v.id} value={v.id}>
                                    {v.name || v.id}
                                  </option>
                                ))}
                              </select>
                            </label>
                          )}

                          <FontPicker
                            label="Font"
                            value={selectedWidget.font}
                            fonts={allFonts}
                            onChange={(font) => patchWidget(selectedWidget.id, { font })}
                            wide
                          />

                          <Num
                            label="Size (px)"
                            value={selectedWidget.height}
                            min={8}
                            positive
                            change={(height) => patchWidget(selectedWidget.id, { height })}
                          />
                          <ColorInput
                            label="Text color"
                            value={selectedWidget.color}
                            fallback="#f4f1ea"
                            onChange={(color) => patchWidget(selectedWidget.id, { color })}
                          />
                        </>
                      )}
                    </div>
                  </div>
                )}
              </aside>
            </div>
          )}
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* TAB 2: MENUS & SCREENS                                              */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {section === "Menus & Screens" && (
        <div className="gi-body">
          {/* Visual Screen Flow Strip */}
          <div className="gi-flow-section" role="navigation" aria-label="Game screens flow">
            <div className="gi-flow-strip">
              <button
                type="button"
                className={`gi-flow-node${selectedScreen === "start" ? " active" : ""}`}
                aria-pressed={selectedScreen === "start"}
                onClick={() => {
                  setSelectedScreen("start");
                  setFocusedButtonIndex(0);
                }}
              >
                <span className="gi-flow-tag">START MENU</span>
                <span className="gi-flow-title">{doc.screens.start.title || "Title Screen"}</span>
                <span className="gi-flow-status">
                  <span className={`gi-status-dot${doc.screens.start.enabled ? " on" : ""}`} />
                  {doc.screens.start.enabled ? "Active" : "Skipped"}
                </span>
              </button>

              <div className="gi-flow-arrow" aria-hidden="true">
                <Icon name="arrow" size={14} />
              </div>

              <div className="gi-flow-node gameplay-chip" aria-label={`Gameplay in ${roomName}`}>
                <span className="gi-flow-tag">GAMEPLAY</span>
                <span className="gi-flow-title">{roomName}</span>
                <span className="gi-flow-status">Active play</span>
              </div>

              <div className="gi-flow-arrow" aria-hidden="true">
                <Icon name="arrow" size={14} />
              </div>

              <div className="gi-flow-branch">
                {(["pause", "victory", "gameover"] as const).map((key) => {
                  const cfg = doc.screens[key];
                  const meta = SCREEN_LABELS[key];
                  const active = selectedScreen === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`gi-flow-node${active ? " active" : ""}`}
                      aria-pressed={active}
                      onClick={() => {
                        setSelectedScreen(key);
                        setFocusedButtonIndex(0);
                      }}
                    >
                      <span className="gi-flow-tag">{meta.tag}</span>
                      <span className="gi-flow-title">{cfg.title || meta.title}</span>
                      <span className="gi-flow-status">
                        <span className={`gi-status-dot${cfg.enabled ? " on" : ""}`} />
                        {cfg.enabled ? "Active" : "Skipped"}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="gi-split">
            {/* Left Column: Live 16:9 Menu Preview */}
            <div className="gi-stage-col">
              <div className="gi-canvas-card">
                <div className="gi-stage-toolbar">
                  <div className="gi-stage-toolbar-group">
                    <span className="gi-bar-label">{SCREEN_LABELS[selectedScreen].title}</span>
                  </div>
                  <div className="gi-stage-toolbar-group" role="group" aria-label="Menu presets">
                    {MENU_PRESETS.map((preset) => (
                      <button
                        key={preset.id}
                        type="button"
                        className="gi-pill"
                        title={preset.description}
                        onClick={() => {
                          updateDoc((next) => {
                            next.screens[selectedScreen] = applyMenuPreset(
                              next.screens[selectedScreen],
                              preset.id,
                            );
                          });
                        }}
                      >
                        <Icon name="sparks" size={11} />
                        {preset.name}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="gi-viewport-wrap">
                  <div
                    className="gi-viewport"
                    role="region"
                    aria-label={`${SCREEN_LABELS[selectedScreen].title} live preview`}
                    style={{ backgroundColor: activeScreen.backgroundColor || "#14161a" }}
                  >
                    {/* Backdrop Layer */}
                    {activeScreen.backgroundMode === "image" &&
                      activeScreen.backgroundTexture &&
                      project.assetURLs[activeScreen.backgroundTexture] && (
                        <img
                          className="gi-backdrop-img"
                          src={project.assetURLs[activeScreen.backgroundTexture]}
                          alt=""
                          draggable={false}
                        />
                      )}
                    {activeScreen.backgroundMode === "room" && roomBackdropUrl && (
                      <img
                        className="gi-backdrop-img"
                        src={roomBackdropUrl}
                        alt=""
                        draggable={false}
                      />
                    )}

                    {/* Vignette Overlay */}
                    <div
                      aria-hidden="true"
                      style={{
                        position: "absolute",
                        inset: 0,
                        zIndex: 2,
                        pointerEvents: "none",
                        background:
                          activeScreen.alignment === "left"
                            ? `linear-gradient(90deg, rgba(0,0,0,${clamp(
                                activeScreen.vignetteOpacity * 1.15,
                                0,
                                0.92,
                              )}) 0%, rgba(0,0,0,${clamp(
                                activeScreen.vignetteOpacity * 0.45,
                                0,
                                0.7,
                              )}) 60%, rgba(0,0,0,${clamp(
                                activeScreen.vignetteOpacity * 0.25,
                                0,
                                0.6,
                              )}) 100%)`
                            : `radial-gradient(ellipse at center, rgba(0,0,0,${clamp(
                                activeScreen.vignetteOpacity * 0.35,
                                0,
                                0.6,
                              )}) 0%, rgba(0,0,0,${clamp(
                                activeScreen.vignetteOpacity,
                                0,
                                0.92,
                              )}) 100%)`,
                      }}
                    />

                    {/* Foreground Menu Stack */}
                    <div className="gi-menu-overlay" data-align={activeScreen.alignment}>
                      <div className="gi-menu-header">
                        {activeScreen.logoTexture && project.assetURLs[activeScreen.logoTexture] ? (
                          <img
                            className="gi-menu-logo"
                            src={project.assetURLs[activeScreen.logoTexture]}
                            alt={activeScreen.title || "Game logo"}
                            draggable={false}
                          />
                        ) : (
                          <div
                            className="gi-menu-title"
                            style={{
                              color: doc.theme.textColor || "#f4f1ea",
                              fontFamily: fontPreviewFamily(doc.theme.displayFont, allFonts),
                            }}
                          >
                            {activeScreen.title || SCREEN_LABELS[selectedScreen].title}
                          </div>
                        )}
                        {activeScreen.subtitle && (
                          <div
                            className="gi-menu-subtitle"
                            style={{
                              color: doc.theme.mutedColor || "#a2a8b2",
                              fontFamily: fontPreviewFamily(doc.theme.uiFont, allFonts),
                            }}
                          >
                            {activeScreen.subtitle}
                          </div>
                        )}
                      </div>

                      <div className="gi-menu-buttons" role="group" aria-label="Menu buttons preview">
                        {visibleButtons.map((btn, index) => {
                          const focused = index === safeFocusIndex;
                          const cursorUrl = activeScreen.cursorTexture
                            ? project.assetURLs[activeScreen.cursorTexture]
                            : undefined;
                          return (
                            <button
                              key={btn.id}
                              type="button"
                              className="gi-menu-preview-btn"
                              aria-pressed={focused}
                              style={menuButtonInlineStyle(activeScreen, focused)}
                              onClick={() => setFocusedButtonIndex(index)}
                            >
                              {focused &&
                                (cursorUrl ? (
                                  <img
                                    className="gi-menu-cursor-icon"
                                    src={cursorUrl}
                                    alt=""
                                    draggable={false}
                                  />
                                ) : (
                                  <span
                                    className="gi-menu-cursor-arrow"
                                    aria-hidden="true"
                                    style={{ color: doc.theme.accentColor || "#d95d39" }}
                                  >
                                    ▸
                                  </span>
                                ))}
                              <span>{btn.label || btn.action}</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    {!activeScreen.enabled && (
                      <div className="gi-menu-disabled-veil">
                        <span className="gi-menu-disabled-pill">
                          {SCREEN_LABELS[selectedScreen].title} is currently skipped
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="gi-viewport-hint">
                  <span>Click any button in the preview to test focus highlight &amp; cursor</span>
                  <code>{activeScreen.alignment.toUpperCase()}</code>
                </div>
              </div>
            </div>

            {/* Right Column: Screen Inspector */}
            <aside className="gi-inspector-col" aria-label="Menu screen inspector">
              <div className="gi-inspector-section">
                <div className="gi-section-head">
                  <h3>{SCREEN_LABELS[selectedScreen].title}</h3>
                  <label className="gi-switch">
                    <input
                      type="checkbox"
                      checked={activeScreen.enabled}
                      onChange={(e) =>
                        patchScreen(selectedScreen, { enabled: e.target.checked })
                      }
                    />
                    Show this screen
                  </label>
                </div>

                <div className="gi-form-grid">
                  <label className="gi-field gi-field-wide">
                    Title
                    <input
                      type="text"
                      value={activeScreen.title}
                      onChange={(e) => patchScreen(selectedScreen, { title: e.target.value })}
                    />
                  </label>

                  <label className="gi-field gi-field-wide">
                    Subtitle
                    <input
                      type="text"
                      value={activeScreen.subtitle ?? ""}
                      placeholder="Optional tagline or instruction"
                      onChange={(e) => patchScreen(selectedScreen, { subtitle: e.target.value })}
                    />
                  </label>

                  <AssetPicker
                    label="Logo artwork (optional)"
                    value={activeScreen.logoTexture}
                    assets={imageAssets}
                    emptyLabel="Use text title"
                    onChange={(logoTexture) => patchScreen(selectedScreen, { logoTexture })}
                    onImport={onImportArtwork}
                    wide
                  />

                  <label className="gi-field">
                    Backdrop mode
                    <select
                      value={activeScreen.backgroundMode}
                      onChange={(e) =>
                        patchScreen(selectedScreen, {
                          backgroundMode: e.target.value as MenuScreenConfig["backgroundMode"],
                        })
                      }
                    >
                      <option value="image">Custom artwork</option>
                      <option value="room">Starting room</option>
                      <option value="solid">Solid color</option>
                    </select>
                  </label>

                  <ColorInput
                    label="Backdrop color"
                    value={activeScreen.backgroundColor}
                    fallback="#14161a"
                    onChange={(backgroundColor) =>
                      patchScreen(selectedScreen, { backgroundColor })
                    }
                  />

                  {activeScreen.backgroundMode === "image" && (
                    <AssetPicker
                      label="Backdrop artwork"
                      value={activeScreen.backgroundTexture}
                      assets={imageAssets}
                      emptyLabel="Choose PNG or SVG…"
                      onChange={(backgroundTexture) =>
                        patchScreen(selectedScreen, { backgroundTexture })
                      }
                      onImport={onImportArtwork}
                      wide
                    />
                  )}

                  <label className="gi-field gi-field-wide">
                    Vignette
                    <div className="gi-range-row">
                      <input
                        type="range"
                        min={0}
                        max={90}
                        aria-label="Backdrop vignette opacity"
                        value={Math.round((activeScreen.vignetteOpacity ?? 0.5) * 100)}
                        onChange={(e) =>
                          patchScreen(selectedScreen, {
                            vignetteOpacity: Number(e.target.value) / 100,
                          })
                        }
                      />
                      <output>{Math.round((activeScreen.vignetteOpacity ?? 0.5) * 100)}%</output>
                    </div>
                  </label>
                </div>
              </div>

              <div className="gi-inspector-section">
                <div className="gi-section-head">
                  <h3>Layout, Buttons &amp; Music</h3>
                </div>

                <div className="gi-form-grid">
                  <div className="gi-field gi-field-wide">
                    <span>Layout alignment</span>
                    <div className="gi-segmented" role="group" aria-label="Menu layout alignment">
                      {(["left", "center", "right"] as const).map((align) => (
                        <button
                          key={align}
                          type="button"
                          aria-pressed={activeScreen.alignment === align}
                          onClick={() => patchScreen(selectedScreen, { alignment: align })}
                        >
                          {align[0].toUpperCase() + align.slice(1)}
                        </button>
                      ))}
                    </div>
                  </div>

                  <label className="gi-field gi-field-wide">
                    Button style
                    <select
                      value={activeScreen.buttonStyle}
                      onChange={(e) =>
                        patchScreen(selectedScreen, {
                          buttonStyle: e.target.value as MenuScreenConfig["buttonStyle"],
                        })
                      }
                    >
                      <option value="solid">Solid</option>
                      <option value="outline">Outline</option>
                      <option value="minimal">Minimal</option>
                      <option value="textured">Painted texture</option>
                    </select>
                  </label>

                  <AssetPicker
                    label="Button texture (optional)"
                    value={activeScreen.buttonTexture}
                    assets={imageAssets}
                    emptyLabel="None"
                    onChange={(buttonTexture) => patchScreen(selectedScreen, { buttonTexture })}
                    onImport={onImportArtwork}
                    wide
                  />

                  <AssetPicker
                    label="Focus cursor icon (optional)"
                    value={activeScreen.cursorTexture}
                    assets={imageAssets}
                    emptyLabel="Default accent arrow"
                    onChange={(cursorTexture) => patchScreen(selectedScreen, { cursorTexture })}
                    onImport={onImportArtwork}
                    wide
                  />

                  <label className="gi-field gi-field-wide">
                    Screen music (WAV)
                    <div className="gi-inline-row">
                      <select
                        aria-label="Screen music WAV"
                        value={activeScreen.music ?? ""}
                        onChange={(e) =>
                          patchScreen(selectedScreen, { music: e.target.value || undefined })
                        }
                      >
                        <option value="">Silent</option>
                        {activeScreen.music && !sounds.includes(activeScreen.music) && (
                          <option value={activeScreen.music}>
                            Missing · {shortFile(activeScreen.music)}
                          </option>
                        )}
                        {sounds.map((s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        ))}
                      </select>
                      {onImportSound && (
                        <button
                          type="button"
                          className="gi-tool-btn"
                          disabled={importingMusic}
                          onClick={() => void handleImportScreenMusic()}
                        >
                          <Icon name="upload" size={12} />
                          {importingMusic ? "…" : "Import WAV"}
                        </button>
                      )}
                    </div>
                  </label>
                </div>
              </div>

              <div className="gi-inspector-section">
                <div className="gi-section-head">
                  <h3>Menu Buttons ({activeScreen.buttons.length})</h3>
                </div>

                <div className="gi-menu-btn-list">
                  {activeScreen.buttons.map((btn, index) => (
                    <div key={btn.id} className="gi-menu-btn-row">
                      <input
                        type="checkbox"
                        checked={btn.enabled}
                        aria-label={`Enable ${btn.label || btn.action}`}
                        onChange={(e) =>
                          updateScreenButtons(selectedScreen, (list) =>
                            list.map((row, i) =>
                              i === index ? { ...row, enabled: e.target.checked } : row,
                            ),
                          )
                        }
                      />
                      <input
                        type="text"
                        aria-label={`Label for ${btn.action}`}
                        value={btn.label}
                        onChange={(e) =>
                          updateScreenButtons(selectedScreen, (list) =>
                            list.map((row, i) =>
                              i === index ? { ...row, label: e.target.value } : row,
                            ),
                          )
                        }
                      />
                      <span className="gi-menu-action-tag">{btn.action}</span>
                      <button
                        type="button"
                        className="gi-icon-btn"
                        aria-label={`Move ${btn.label} up`}
                        disabled={index === 0}
                        onClick={() =>
                          updateScreenButtons(selectedScreen, (list) => {
                            const [item] = list.splice(index, 1);
                            list.splice(index - 1, 0, item);
                            return list;
                          })
                        }
                      >
                        <Icon name="up" size={12} />
                      </button>
                      <button
                        type="button"
                        className="gi-icon-btn"
                        aria-label={`Move ${btn.label} down`}
                        disabled={index === activeScreen.buttons.length - 1}
                        onClick={() =>
                          updateScreenButtons(selectedScreen, (list) => {
                            const [item] = list.splice(index, 1);
                            list.splice(index + 1, 0, item);
                            return list;
                          })
                        }
                      >
                        <Icon name="down" size={12} />
                      </button>
                      <button
                        type="button"
                        className="gi-icon-btn danger"
                        aria-label={`Remove ${btn.label}`}
                        onClick={() =>
                          updateScreenButtons(selectedScreen, (list) =>
                            list.filter((_, i) => i !== index),
                          )
                        }
                      >
                        <Icon name="trash" size={12} />
                      </button>
                    </div>
                  ))}
                </div>

                <div className="gi-inline-row">
                  <select
                    aria-label="Choose button action to add"
                    value={newActionKind}
                    onChange={(e) => setNewActionKind(e.target.value as MenuActionKind)}
                  >
                    {MENU_ACTIONS.map((item) => (
                      <option key={item.action} value={item.action}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="gi-tool-btn"
                    onClick={() => {
                      const chosen =
                        MENU_ACTIONS.find((a) => a.action === newActionKind) ?? MENU_ACTIONS[0];
                      updateScreenButtons(selectedScreen, (list) => [
                        ...list,
                        {
                          id: uniqueId(
                            `${selectedScreen}-${chosen.action}`,
                            list.map((b) => b.id),
                          ),
                          label: chosen.label,
                          action: chosen.action,
                          enabled: true,
                        },
                      ]);
                    }}
                  >
                    <Icon name="plus" size={12} />
                    Add button
                  </button>
                </div>
              </div>
            </aside>
          </div>
        </div>
      )}

      {/* ═══════════════════════════════════════════════════════════════════ */}
      {/* TAB 3: FONTS & STYLE                                                */}
      {/* ═══════════════════════════════════════════════════════════════════ */}
      {section === "Fonts & Style" && (
        <div className="gi-scroll">
          <div className="gi-style-wrap">
            {/* Section A: Project Fonts */}
            <section className="gi-panel-card" aria-label="Project fonts">
              <div className="gi-card-header">
                <div>
                  <h3>Project Fonts</h3>
                  <p>
                    Bake crisp bitmap font atlases from quick-start faces or import your own{" "}
                    <code>.ttf</code> / <code>.otf</code> fonts for titles, HUD, and dialogue.
                  </p>
                </div>
                <button
                  type="button"
                  className="gi-tool-btn primary"
                  disabled={fontBusyId !== null}
                  onClick={() => void importCustomFont()}
                >
                  <Icon name="upload" size={13} />
                  {fontBusyId === "__import__" ? "Baking font…" : "Import .ttf / .otf Font"}
                </button>
              </div>

              {fontError && (
                <div className="gi-error-note" role="alert">
                  {fontError}
                </div>
              )}

              <div>
                <div className="gi-section-head" style={{ marginBottom: 8 }}>
                  <h3>Quick-Bake Starter Fonts</h3>
                </div>
                <div className="gi-starter-grid">
                  {starterFonts.map((starter) => {
                    const installed = allFonts.some((f) => f.id === starter.id);
                    const busy = fontBusyId === starter.id;
                    return (
                      <div key={starter.id} className="gi-starter-card">
                        <div
                          className="gi-starter-specimen"
                          style={{ fontFamily: fontPreviewFamily(starter.id, allFonts) }}
                        >
                          Aa Bb 123
                        </div>
                        <strong>{starter.name}</strong>
                        <small>{starter.description}</small>
                        <div className="gi-starter-foot">
                          <span className="gi-badge">
                            {starter.defaultSize}px
                            {starter.defaultOutline ? ` · ${starter.defaultOutline}px edge` : ""}
                          </span>
                          <button
                            type="button"
                            className={`gi-tool-btn${installed ? "" : " primary"}`}
                            disabled={fontBusyId !== null || !starter.available}
                            onClick={() => void bakeStarterFont(starter)}
                          >
                            {busy ? "Baking…" : installed ? "Re-bake" : "Bake font"}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div>
                <div className="gi-section-head" style={{ marginBottom: 8 }}>
                  <h3>Installed Project Fonts ({allFonts.length})</h3>
                </div>
                {allFonts.length === 0 ? (
                  <p className="empty">
                    No custom fonts baked yet. Bake a starter font above or import a{" "}
                    <code>.ttf</code>/<code>.otf</code> file to upgrade from the built-in pixel
                    default.
                  </p>
                ) : (
                  <div className="gi-font-list">
                    {allFonts.map((font) => {
                      const atlasUrl = fontAtlasUrl(project, font);
                      const isRebaking = rebakeTargetId === font.id;
                      const assignedRoles = [
                        doc.theme.displayFont === font.id ? "Display" : null,
                        doc.theme.uiFont === font.id ? "HUD" : null,
                        doc.theme.dialogueFont === font.id ? "Dialogue" : null,
                      ].filter(Boolean) as string[];
                      return (
                        <div key={font.id} className="gi-font-row">
                          <div className="gi-font-row-top">
                            <div className="gi-font-meta">
                              <strong>{font.name}</strong>
                              <span className="gi-badge">{font.size}px</span>
                              {(font.outline ?? 0) > 0 && (
                                <span className="gi-badge">Outline {font.outline}px</span>
                              )}
                              {font.shadow && <span className="gi-badge">Shadow</span>}
                              {assignedRoles.map((role) => (
                                <span key={role} className="gi-badge accent">
                                  {role}
                                </span>
                              ))}
                            </div>
                            <div className="gi-section-actions">
                              <button
                                type="button"
                                className="gi-tool-btn"
                                aria-expanded={isRebaking}
                                onClick={() => {
                                  if (isRebaking) {
                                    setRebakeTargetId(null);
                                  } else {
                                    setRebakeTargetId(font.id);
                                    setRebakeDraft({
                                      size: font.size,
                                      outline: font.outline ?? 0,
                                      outlineColor: font.outlineColor ?? "#0e1014",
                                      shadow: !!font.shadow,
                                    });
                                  }
                                }}
                              >
                                <Icon name="rotate" size={12} />
                                Re-bake
                              </button>
                              <button
                                type="button"
                                className="gi-icon-btn danger"
                                title={`Remove ${font.name}`}
                                aria-label={`Remove ${font.name}`}
                                onClick={() => removeFont(font.id)}
                              >
                                <Icon name="trash" size={12} />
                              </button>
                            </div>
                          </div>

                          <div className="gi-font-preview-strip">
                            <span
                              className="gi-font-preview-sample"
                              style={{ fontFamily: fontPreviewFamily(font.id, allFonts) }}
                            >
                              HP 100/100 · The Spirit Gate Opens
                            </span>
                            {atlasUrl && (
                              <img
                                className="gi-font-atlas-thumb"
                                src={atlasUrl}
                                alt={`${font.name} glyph atlas`}
                                draggable={false}
                              />
                            )}
                          </div>

                          {isRebaking && (
                            <div className="gi-rebake-bar">
                              <Num
                                label="Size (px)"
                                value={rebakeDraft.size}
                                min={10}
                                max={128}
                                positive
                                change={(size) => setRebakeDraft((d) => ({ ...d, size }))}
                              />
                              <Num
                                label="Outline (px)"
                                value={rebakeDraft.outline}
                                min={0}
                                max={8}
                                change={(outline) => setRebakeDraft((d) => ({ ...d, outline }))}
                              />
                              <ColorInput
                                label="Outline color"
                                value={rebakeDraft.outlineColor}
                                fallback="#0e1014"
                                onChange={(outlineColor) =>
                                  setRebakeDraft((d) => ({ ...d, outlineColor }))
                                }
                              />
                              <label className="gi-switch" style={{ paddingBottom: 6 }}>
                                <input
                                  type="checkbox"
                                  checked={rebakeDraft.shadow}
                                  onChange={(e) =>
                                    setRebakeDraft((d) => ({ ...d, shadow: e.target.checked }))
                                  }
                                />
                                Shadow
                              </label>
                              <button
                                type="button"
                                className="gi-tool-btn primary"
                                disabled={fontBusyId !== null}
                                onClick={() => void rebakeFont(font)}
                              >
                                {fontBusyId === font.id ? "Re-baking…" : "Apply re-bake"}
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </section>

            {/* Section B: Global Font Roles & UI Palette */}
            <section className="gi-panel-card" aria-label="Global font roles and UI palette">
              <div className="gi-card-header">
                <div>
                  <h3>Global Font Roles &amp; UI Palette</h3>
                  <p>
                    Assign default typefaces and colors shared across your HUD, menus, and dialogue
                    windows.
                  </p>
                </div>
              </div>

              <div className="gi-roles-grid">
                <FontPicker
                  label="Display / Titles"
                  value={doc.theme.displayFont}
                  fonts={allFonts}
                  onChange={(displayFont) => patchTheme({ displayFont })}
                />
                <FontPicker
                  label="HUD & Menus"
                  value={doc.theme.uiFont}
                  fonts={allFonts}
                  onChange={(uiFont) => patchTheme({ uiFont })}
                />
                <FontPicker
                  label="Dialogue Box"
                  value={doc.theme.dialogueFont}
                  fonts={allFonts}
                  onChange={(dialogueFont) => patchTheme({ dialogueFont })}
                />
              </div>

              <div className="gi-palette-grid">
                <ColorInput
                  label="Accent / Focus"
                  value={doc.theme.accentColor}
                  fallback="#d95d39"
                  onChange={(accentColor) => patchTheme({ accentColor })}
                />
                <ColorInput
                  label="Panel fill"
                  value={doc.theme.panelColor}
                  fallback="#16181c"
                  onChange={(panelColor) => patchTheme({ panelColor })}
                />
                <label className="gi-field">
                  Panel opacity
                  <div className="gi-range-row">
                    <input
                      type="range"
                      min={10}
                      max={100}
                      aria-label="Panel fill opacity"
                      value={Math.round((doc.theme.panelOpacity ?? 0.88) * 100)}
                      onChange={(e) =>
                        patchTheme({ panelOpacity: Number(e.target.value) / 100 })
                      }
                    />
                    <output>{Math.round((doc.theme.panelOpacity ?? 0.88) * 100)}%</output>
                  </div>
                </label>
                <ColorInput
                  label="Border"
                  value={doc.theme.borderColor}
                  fallback="#3c414a"
                  onChange={(borderColor) => patchTheme({ borderColor })}
                />
                <ColorInput
                  label="Primary text"
                  value={doc.theme.textColor}
                  fallback="#f4f1ea"
                  onChange={(textColor) => patchTheme({ textColor })}
                />
                <ColorInput
                  label="Muted text"
                  value={doc.theme.mutedColor}
                  fallback="#a2a8b2"
                  onChange={(mutedColor) => patchTheme({ mutedColor })}
                />
              </div>
            </section>

            {/* Section C: Dialogue Box Theme + Live Preview */}
            <section className="gi-panel-card" aria-label="Dialogue box theme">
              <div className="gi-card-header">
                <div>
                  <h3>Dialogue Box Theme</h3>
                  <p>
                    Style the in-game conversation window with your palette, margins, speaker color,
                    or hand-painted frame artwork.
                  </p>
                </div>
              </div>

              <div className="gi-dialogue-split">
                <div className="gi-form-grid">
                  <div className="gi-field gi-field-wide">
                    <span>Position</span>
                    <div className="gi-segmented" role="group" aria-label="Dialogue box position">
                      <button
                        type="button"
                        aria-pressed={dialogueBox.anchor === "BOTTOM"}
                        onClick={() => patchDialogueBox({ anchor: "BOTTOM" })}
                      >
                        Bottom
                      </button>
                      <button
                        type="button"
                        aria-pressed={dialogueBox.anchor === "TOP"}
                        onClick={() => patchDialogueBox({ anchor: "TOP" })}
                      >
                        Top
                      </button>
                    </div>
                  </div>

                  <Num
                    label="Height (px)"
                    value={dialogueBox.height}
                    min={72}
                    max={420}
                    positive
                    change={(height) => patchDialogueBox({ height })}
                  />
                  <Num
                    label="Edge margin (px)"
                    value={dialogueBox.margin}
                    min={0}
                    max={140}
                    change={(margin) => patchDialogueBox({ margin })}
                  />

                  <ColorInput
                    label="Speaker accent color"
                    value={dialogueBox.speakerColor ?? doc.theme.accentColor}
                    fallback={doc.theme.accentColor || "#d95d39"}
                    onChange={(speakerColor) => patchDialogueBox({ speakerColor })}
                    wide
                  />

                  <AssetPicker
                    label="Custom panel artwork (PNG / SVG)"
                    value={dialogueBox.backgroundTexture}
                    assets={imageAssets}
                    emptyLabel="Styled theme panel"
                    onChange={(backgroundTexture) => patchDialogueBox({ backgroundTexture })}
                    onImport={onImportArtwork}
                    wide
                  />
                </div>

                <div
                  className="gi-dialogue-stage"
                  role="region"
                  aria-label="Live dialogue box preview"
                >
                  {roomBackdropUrl && (
                    <img
                      className="gi-backdrop-img"
                      src={roomBackdropUrl}
                      alt=""
                      draggable={false}
                      style={{ opacity: 0.72 }}
                    />
                  )}
                  <div
                    className="gi-dialogue-box-preview"
                    style={{
                      left: `${dialogueMarginHPct}%`,
                      right: `${dialogueMarginHPct}%`,
                      height: `${dialogueHeightPct}%`,
                      top: dialogueBox.anchor === "TOP" ? `${dialogueMarginVPct}%` : undefined,
                      bottom: dialogueBox.anchor === "BOTTOM" ? `${dialogueMarginVPct}%` : undefined,
                      backgroundColor: dialoguePanelArt
                        ? "transparent"
                        : hexToRgba(doc.theme.panelColor, doc.theme.panelOpacity ?? 0.88),
                      backgroundImage: dialoguePanelArt ? `url(${dialoguePanelArt})` : undefined,
                      border: dialoguePanelArt
                        ? "none"
                        : `1.5px solid ${doc.theme.borderColor || "#3c414a"}`,
                      fontFamily: fontPreviewFamily(
                        doc.theme.dialogueFont || doc.theme.uiFont,
                        allFonts,
                      ),
                    }}
                  >
                    <span
                      className="gi-dialogue-speaker"
                      style={{
                        color: dialogueBox.speakerColor || doc.theme.accentColor || "#d95d39",
                      }}
                    >
                      Baba Ifa
                    </span>
                    <span
                      className="gi-dialogue-line"
                      style={{ color: doc.theme.textColor || "#f4f1ea" }}
                    >
                      The crossroads remember every oath you carry. Step lightly, traveler.
                    </span>
                    <span
                      className="gi-dialogue-prompt"
                      style={{ color: doc.theme.mutedColor || "#a2a8b2" }}
                    >
                      ▼ CONTINUE
                    </span>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}
    </section>
  );
}
