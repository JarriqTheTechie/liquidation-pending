export interface UiFontPreset {
  id: string;
  name: string;
  file: string;
  size: number;
  outline?: number;
  outlineColor?: string;
  shadow?: boolean;
}

export interface StarterFontOption {
  id: string;
  name: string;
  description: string;
  defaultSize: number;
  defaultOutline: number;
  defaultShadow: boolean;
  available: boolean;
}

export interface UiTheme {
  displayFont?: string;
  uiFont?: string;
  dialogueFont?: string;
  accentColor: string;
  panelColor: string;
  panelOpacity: number;
  borderColor: string;
  textColor: string;
  mutedColor: string;
  dialogueBox?: {
    anchor: "BOTTOM" | "TOP";
    height: number;
    margin: number;
    backgroundTexture?: string;
    speakerColor?: string;
  };
}

export type HudAnchor =
  | "TOP_LEFT"
  | "TOP_CENTER"
  | "TOP_RIGHT"
  | "CENTER_LEFT"
  | "CENTER"
  | "CENTER_RIGHT"
  | "BOTTOM_LEFT"
  | "BOTTOM_CENTER"
  | "BOTTOM_RIGHT";

export interface HudBarWidget {
  id: string;
  kind: "bar";
  name: string;
  binding: "health" | "energy" | "variable";
  variable?: string;
  maxValue?: number;
  anchor: HudAnchor;
  position: { x: number; y: number };
  width: number;
  height: number;
  fillColor: string;
  backColor: string;
  borderColor?: string;
  frameTexture?: string;
  fillTexture?: string;
  showText?: boolean;
  label?: string;
  font?: string;
  textColor?: string;
  opacity?: number;
}

export interface HudPipsWidget {
  id: string;
  kind: "pips";
  name: string;
  binding: "health" | "variable";
  variable?: string;
  maxCount: number;
  anchor: HudAnchor;
  position: { x: number; y: number };
  pipSize: number;
  gap: number;
  fullTexture?: string;
  emptyTexture?: string;
  fullColor: string;
  emptyColor: string;
  opacity?: number;
}

export interface HudGraphicWidget {
  id: string;
  kind: "graphic";
  name: string;
  texture: string;
  material?: string;
  anchor: HudAnchor;
  position: { x: number; y: number };
  width: number;
  height: number;
  rotation?: number;
  opacity?: number;
}

export interface HudLabelWidget {
  id: string;
  kind: "label";
  name: string;
  binding: "health" | "variable" | "text" | "room";
  text: string;
  variable?: string;
  anchor: HudAnchor;
  position: { x: number; y: number };
  height: number;
  font?: string;
  color: string;
  opacity?: number;
}

export type HudWidget = HudBarWidget | HudPipsWidget | HudGraphicWidget | HudLabelWidget;

export type MenuActionKind =
  | "new-game"
  | "continue"
  | "controls"
  | "resume"
  | "sound"
  | "restart"
  | "title"
  | "quit";

export interface MenuButtonItem {
  id: string;
  label: string;
  action: MenuActionKind;
  enabled: boolean;
}

export interface MenuScreenConfig {
  enabled: boolean;
  title: string;
  subtitle?: string;
  logoTexture?: string;
  backgroundTexture?: string;
  backgroundMode: "image" | "room" | "solid";
  backgroundColor: string;
  vignetteOpacity: number;
  alignment: "left" | "center" | "right";
  buttonStyle: "solid" | "outline" | "minimal" | "textured";
  buttonTexture?: string;
  cursorTexture?: string;
  music?: string;
  buttons: MenuButtonItem[];
}

export type RoomHudMode = "project" | "custom" | "hidden";

export type AudioTrackCategory = "music" | "sfx" | "ambience" | "voice";

export type AudioTrackConfig = {
  file: string;
  label?: string;
  category: AudioTrackCategory;
  volume: number; // 0..1
  loop: boolean;
};

export type GameAudioConfig = {
  musicVolume: number; // 0..1
  sfxVolume: number;   // 0..1
  roomMusic: Record<string, string>; // roomId -> wav path
  tracks: AudioTrackConfig[];
};

export interface GameUiDocument {
  version: 1;
  referenceHeight: number;
  fonts: UiFontPreset[];
  theme: UiTheme;
  hud: {
    enabled: boolean;
    widgets: HudWidget[];
    roomOverrides?: Record<string, RoomHudMode>;
  };
  screens: {
    start: MenuScreenConfig;
    pause: MenuScreenConfig;
    victory: MenuScreenConfig;
    gameover: MenuScreenConfig;
  };
  audio?: GameAudioConfig;
}

export interface GameUiChanges {
  before?: GameUiDocument | null;
  after?: GameUiDocument | null;
}

export type HudPresetId = "metroidvania-action" | "classic-hearts" | "minimal-explorer";

export interface HudPreset {
  id: HudPresetId;
  name: string;
  description: string;
  widgets: HudWidget[];
}

export type MenuPresetId = "painted-title" | "cinematic-left" | "classic-center";

export interface MenuPreset {
  id: MenuPresetId;
  name: string;
  description: string;
  patch: Pick<MenuScreenConfig, "backgroundMode" | "backgroundColor" | "vignetteOpacity" | "alignment" | "buttonStyle">;
}

export const HUD_PRESETS: HudPreset[] = [
  {
    id: "metroidvania-action",
    name: "Metroidvania Action",
    description: "Health and energy bars in the top-left corner with a crisp room title top-right.",
    widgets: [
      {
        id: "hud-health-bar",
        kind: "bar",
        name: "Health Bar",
        binding: "health",
        maxValue: 100,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 26 },
        width: 224,
        height: 18,
        fillColor: "#d95d39",
        backColor: "#1a1d22",
        borderColor: "#e6e1d6",
        showText: true,
        label: "HP",
        textColor: "#f4f1ea",
        opacity: 0.96,
      },
      {
        id: "hud-energy-bar",
        kind: "bar",
        name: "Energy Bar",
        binding: "energy",
        maxValue: 100,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 52 },
        width: 176,
        height: 12,
        fillColor: "#3b8ea5",
        backColor: "#1a1d22",
        borderColor: "#8f98a3",
        showText: false,
        label: "EN",
        textColor: "#f4f1ea",
        opacity: 0.92,
      },
      {
        id: "hud-room-label",
        kind: "label",
        name: "Room Name",
        binding: "room",
        text: "{value}",
        anchor: "TOP_RIGHT",
        position: { x: 28, y: 26 },
        height: 22,
        color: "#f4f1ea",
        opacity: 0.88,
      },
    ],
  },
  {
    id: "classic-hearts",
    name: "Classic Hearts",
    description: "Row of health pips in the top-left with a collectible counter on the right.",
    widgets: [
      {
        id: "hud-heart-pips",
        kind: "pips",
        name: "Health Pips",
        binding: "health",
        maxCount: 5,
        anchor: "TOP_LEFT",
        position: { x: 28, y: 26 },
        pipSize: 22,
        gap: 8,
        fullColor: "#d94e4e",
        emptyColor: "#2a2e35",
        opacity: 0.96,
      },
      {
        id: "hud-coin-counter",
        kind: "label",
        name: "Coin Counter",
        binding: "variable",
        variable: "coins",
        text: "COINS {value}",
        anchor: "TOP_RIGHT",
        position: { x: 28, y: 26 },
        height: 24,
        color: "#f2c14e",
        opacity: 0.95,
      },
    ],
  },
  {
    id: "minimal-explorer",
    name: "Minimal Explorer",
    description: "Clean single health meter and a subtle corner location label.",
    widgets: [
      {
        id: "hud-minimal-health",
        kind: "bar",
        name: "Health",
        binding: "health",
        maxValue: 100,
        anchor: "TOP_LEFT",
        position: { x: 24, y: 24 },
        width: 180,
        height: 12,
        fillColor: "#e6e1d6",
        backColor: "#181a1f",
        borderColor: "#4b515c",
        showText: false,
        textColor: "#f4f1ea",
        opacity: 0.9,
      },
      {
        id: "hud-minimal-room",
        kind: "label",
        name: "Area Title",
        binding: "room",
        text: "{value}",
        anchor: "BOTTOM_LEFT",
        position: { x: 24, y: 22 },
        height: 18,
        color: "#c9c4b8",
        opacity: 0.78,
      },
    ],
  },
];

export const MENU_PRESETS: MenuPreset[] = [
  {
    id: "painted-title",
    name: "Painted Title",
    description: "Full artwork backdrop with a subtle vignette, centered title, and minimal menu choices.",
    patch: {
      backgroundMode: "image",
      backgroundColor: "#14161a",
      vignetteOpacity: 0.42,
      alignment: "center",
      buttonStyle: "minimal",
    },
  },
  {
    id: "cinematic-left",
    name: "Cinematic Left",
    description: "Live opening room behind an editorial left-aligned title stack and crisp outlined buttons.",
    patch: {
      backgroundMode: "room",
      backgroundColor: "#101216",
      vignetteOpacity: 0.62,
      alignment: "left",
      buttonStyle: "outline",
    },
  },
  {
    id: "classic-center",
    name: "Classic Center",
    description: "High-contrast dark studio backdrop with centered display typography and solid buttons.",
    patch: {
      backgroundMode: "solid",
      backgroundColor: "#16181c",
      vignetteOpacity: 0.48,
      alignment: "center",
      buttonStyle: "solid",
    },
  },
];

export function defaultGameUi(title = "Untitled Game"): GameUiDocument {
  const cleanTitle = title.trim() || "Untitled Game";
  return {
    version: 1,
    referenceHeight: 720,
    fonts: [],
    theme: {
      accentColor: "#d95d39",
      panelColor: "#16181c",
      panelOpacity: 0.88,
      borderColor: "#3c414a",
      textColor: "#f4f1ea",
      mutedColor: "#a2a8b2",
      dialogueBox: {
        anchor: "BOTTOM",
        height: 156,
        margin: 28,
        speakerColor: "#d95d39",
      },
    },
    hud: {
      enabled: true,
      widgets: structuredClone(HUD_PRESETS[0].widgets),
      roomOverrides: {},
    },
    screens: {
      start: {
        enabled: true,
        title: cleanTitle,
        subtitle: "",
        backgroundMode: "room",
        backgroundColor: "#14161a",
        vignetteOpacity: 0.55,
        alignment: "center",
        buttonStyle: "solid",
        buttons: [
          { id: "start-new", label: "New Game", action: "new-game", enabled: true },
          { id: "start-continue", label: "Continue", action: "continue", enabled: true },
          { id: "start-controls", label: "Controls", action: "controls", enabled: true },
          { id: "start-quit", label: "Quit", action: "quit", enabled: true },
        ],
      },
      pause: {
        enabled: true,
        title: "Paused",
        subtitle: "",
        backgroundMode: "room",
        backgroundColor: "#101216",
        vignetteOpacity: 0.68,
        alignment: "center",
        buttonStyle: "outline",
        buttons: [
          { id: "pause-resume", label: "Resume", action: "resume", enabled: true },
          { id: "pause-sound", label: "Sound", action: "sound", enabled: true },
          { id: "pause-title", label: "Title Screen", action: "title", enabled: true },
          { id: "pause-quit", label: "Quit", action: "quit", enabled: true },
        ],
      },
      victory: {
        enabled: true,
        title: "Victory",
        subtitle: "Journey Complete",
        backgroundMode: "solid",
        backgroundColor: "#14161a",
        vignetteOpacity: 0.45,
        alignment: "center",
        buttonStyle: "solid",
        buttons: [
          { id: "victory-restart", label: "Play Again", action: "restart", enabled: true },
          { id: "victory-title", label: "Title Screen", action: "title", enabled: true },
          { id: "victory-quit", label: "Quit", action: "quit", enabled: true },
        ],
      },
      gameover: {
        enabled: true,
        title: "Game Over",
        subtitle: "",
        backgroundMode: "solid",
        backgroundColor: "#181214",
        vignetteOpacity: 0.72,
        alignment: "center",
        buttonStyle: "outline",
        buttons: [
          { id: "gameover-restart", label: "Try Again", action: "restart", enabled: true },
          { id: "gameover-title", label: "Title Screen", action: "title", enabled: true },
          { id: "gameover-quit", label: "Quit", action: "quit", enabled: true },
        ],
      },
    },
    audio: {
      musicVolume: 0.85,
      sfxVolume: 1,
      roomMusic: {},
      tracks: [],
    },
  };
}

export function applyHudPreset(doc: GameUiDocument, presetId: string): GameUiDocument {
  const preset = HUD_PRESETS.find((item) => item.id === presetId);
  if (!preset) return doc;
  const next = structuredClone(doc);
  next.hud.enabled = true;
  next.hud.widgets = structuredClone(preset.widgets).map((widget) => {
    if (widget.kind === "bar" && next.theme.uiFont && !widget.font) {
      return { ...widget, font: next.theme.uiFont };
    }
    if (widget.kind === "label" && next.theme.uiFont && !widget.font) {
      return { ...widget, font: next.theme.uiFont };
    }
    return widget;
  });
  return next;
}

export function applyMenuPreset(screen: MenuScreenConfig, presetId: string): MenuScreenConfig {
  const preset = MENU_PRESETS.find((item) => item.id === presetId);
  if (!preset) return screen;
  const next = structuredClone(screen);
  return {
    ...next,
    ...preset.patch,
    enabled: true,
  };
}
