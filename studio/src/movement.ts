import type { Config, MovementField, MovementPreset } from "./data";

export const defaultMovement: MovementPreset = {
  speed: 194,
  jump: 366,
  gravity: 900,
  acceleration: 1180,
  airAcceleration: 740,
  braking: 1600,
  releaseSpeed: 145,
  maxFallSpeed: 500,
  jumpBuffer: 0.13,
  coyoteTime: 0.095,
};

export const movementFields: {
  key: MovementField;
  label: string;
  allowZero?: boolean;
  step: number;
  help?: string;
}[] = [
  { key: "speed", label: "Run speed (px/s)", step: 1 },
  { key: "acceleration", label: "Ground acceleration (px/s²)", step: 10 },
  { key: "airAcceleration", label: "Air acceleration (px/s²)", step: 10 },
  { key: "braking", label: "Braking (px/s²)", step: 10 },
  { key: "jump", label: "Jump speed (px/s)", step: 1 },
  { key: "gravity", label: "Gravity (px/s²)", step: 10 },
  {
    key: "releaseSpeed",
    label: "Jump release speed (px/s)",
    step: 1,
    allowZero: true,
    help: "Caps upward speed when the jump button is released.",
  },
  { key: "maxFallSpeed", label: "Maximum fall speed (px/s)", step: 1 },
  {
    key: "jumpBuffer",
    label: "Jump buffer (s)",
    step: 0.005,
    allowZero: true,
    help: "How long an early jump press waits for a landing. Zero disables buffering.",
  },
  {
    key: "coyoteTime",
    label: "Coyote time (s)",
    step: 0.005,
    allowZero: true,
    help: "How long a jump is allowed after leaving an edge. Zero requires ground contact.",
  },
];

export function movementConfig(config: Config): Config {
  // Local recovery records can predate movement presets even when the on-disk project is current.
  if (config.movementPresets || config.movementPreset) return config;
  const settings = { ...config.settings };
  const values = { ...defaultMovement };
  for (const { key } of movementFields) {
    if (typeof settings[key] === "number") values[key] = settings[key];
    delete settings[key];
  }
  return { ...config, settings, movementPreset: "Bellhop", movementPresets: { Bellhop: values } };
}
export function usesTopDownPresets(config:Config){
  return config.starter==="depot"||config.starter==="empty-2d";
}
const topDownKeys: MovementField[] = ["speed", "acceleration", "braking"];
export function fieldsFor(config: Config) {
  if (!usesTopDownPresets(config)) return movementFields;
  return topDownKeys.map((key) => ({
    ...movementFields.find((f) => f.key === key)!,
    label: { speed: "Walk speed (px/s)", acceleration: "Acceleration (px/s²)", braking: "Braking (px/s²)" }[
      key as "speed" | "acceleration" | "braking"
    ],
  }));
}

export function validPreset(value: unknown, config: Config): value is MovementPreset {
  if (!value || typeof value !== "object") return false;
  return fieldsFor(config).every(({ key, allowZero }) => {
    const n = (value as Partial<MovementPreset>)[key];
    return typeof n === "number" && Number.isFinite(n) && (allowZero ? n >= 0 : n > 0);
  });
}

export function availableName(preferred: string, presets: Record<string, MovementPreset>): string {
  let candidate = preferred,
    suffix = 2;
  while (Object.hasOwn(presets, candidate)) candidate = preferred + " (" + suffix++ + ")";
  return candidate;
}
