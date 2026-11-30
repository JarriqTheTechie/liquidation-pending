import { useState } from "react";
import { invoke, errorText, type Config, type MovementPreset } from "./data";
import { availableName, defaultMovement, fieldsFor, validPreset } from "./movement";
import { Num } from "./Num";
import { TaskDisclosure } from "./TaskDisclosure";

type NameAction = "Create" | "Duplicate" | "Rename";
export function MovementPanel({
  config,
  change,
  compatibilityNotice,
  notify,
}: {
  config: Config;
  change: (config: Config) => void;
  compatibilityNotice?: string;
  notify: (message: string) => void;
}) {
  const presets = config.movementPresets,
    active = config.movementPreset;
  const [selection, setSelection] = useState(active),
    [nameAction, setNameAction] = useState<NameAction | null>(null);
  const [draftName, setDraftName] = useState(""),
    [error, setError] = useState(""),
    [waiting, setWaiting] = useState(false);
  const selected = Object.hasOwn(presets, selection) ? selection : active;
  const values = presets[selected];
  const fields = fieldsFor(config);
  const basics = config.starter === "depot" ? fields : fields.filter(f => ["speed","jump","gravity"].includes(f.key));
  const fine = fields.filter(f => !basics.includes(f));
  function fieldInput(field: typeof fields[number]) {
    return <Num key={selected+"-"+field.key} label={field.label} help={field.help} value={values[field.key]}
      step={field.step} min={field.allowZero ? 0 : undefined} positive={!field.allowZero}
      change={v => change({ ...config, movementPresets: { ...presets, [selected]: { ...values, [field.key]: v } } })}/>;
  }
  function start(action: NameAction) {
    setNameAction(action);
    setError("");
    setDraftName(
      action === "Rename"
        ? selected
        : availableName(action === "Duplicate" ? selected + " copy" : "New movement", presets),
    );
  }
  function writeName(e: React.FormEvent) {
    e.preventDefault();
    const name = draftName.trim();
    if (!name || (Object.hasOwn(presets, name) && !(nameAction === "Rename" && name === selected))) {
      setError("Choose a nonempty name that is unique in this project.");
      return;
    }
    if (nameAction === "Rename") {
      const renamed = Object.fromEntries(
        Object.entries(presets).map(([key, preset]) => [key === selected ? name : key, preset]),
      );
      change({ ...config, movementPreset: active === selected ? name : active, movementPresets: renamed });
    } else {
      change({
        ...config,
        movementPresets: {
          ...presets,
          [name]: {
            ...(nameAction === "Duplicate"
              ? values
              : config.starter === "depot"
                ? ({ speed: 140, acceleration: 850, braking: 1050 } as MovementPreset)
                : defaultMovement),
          },
        },
      });
    }
    setSelection(name);
    setNameAction(null);
    setError("");
  }
  async function transfer(importing: boolean) {
    if (waiting) return;
    setWaiting(true);
    setError("");
    try {
      if (importing) {
        const preset = await invoke<{ name: string; values: MovementPreset } | null>("importMovementPreset");
        if (!preset) return;
        if (typeof preset.name !== "string" || !preset.name.trim() || !validPreset(preset.values, config))
          throw Error("Choose a movement preset with a name and valid values for this starter.");
        const name = availableName(preset.name.trim(), presets);
        change({ ...config, movementPresets: { ...presets, [name]: { ...preset.values } } });
        setSelection(name);
        notify("Imported movement preset “" + name + "”.");
      } else {
        const path = await invoke<string | null>("exportMovementPreset", {
          preset: { name: selected, values },
        });
        if (path) notify("Movement preset exported to " + path);
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setWaiting(false);
    }
  }
  return (
    <section className="movement-panel">
      <div className="section-head">
        {config.starter === "depot" ? "Top-down movement" : "Platformer movement"}
      </div>
      {compatibilityNotice && <p className="warning">{compatibilityNotice}</p>}
      <label className="field">
        Movement preset
        <select
          aria-label="Movement preset"
          value={selected}
          onChange={(e) => {
            setSelection(e.target.value);
            setNameAction(null);
            setError("");
          }}
        >
          {Object.keys(presets).map((name) => (
            <option value={name} key={name}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div className="movement-active">
        <span>
          Active in game <strong>{active}</strong>
        </span>
        <button
          disabled={selected === active}
          onClick={() => change({ ...config, movementPreset: selected })}
        >
          Use preset
        </button>
      </div>
      {basics.map(fieldInput)}
      {fine.length>0 && <TaskDisclosure scope="classic.gameplay.movement" name="Fine movement settings">
        {fine.map(fieldInput)}
      </TaskDisclosure>}
      <TaskDisclosure scope="classic.gameplay.movement" name="Manage presets">
      <div className="preset-actions">
        {(["Create", "Duplicate", "Rename"] as const).map((action) => (
          <button key={action} onClick={() => start(action)}>
            {action === "Create" ? "New preset" : action + " preset"}
          </button>
        ))}
      </div>
      {nameAction && (
        <form className="preset-form" onSubmit={writeName}>
          <label className="field">
            Preset name
            <input
              aria-label="Preset name"
              autoFocus
              value={draftName}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setDraftName(e.target.value)}
            />
          </label>
          <div className="inline">
            <button type="submit" className="primary">
              {nameAction}
            </button>
            <button
              type="button"
              onClick={() => {
                setNameAction(null);
                setError("");
              }}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
      <div className="preset-transfer">
        <button disabled={waiting} onClick={() => transfer(true)}>
          Import preset
        </button>
        <button disabled={waiting} onClick={() => transfer(false)}>
          Export preset
        </button>
      </div>
      </TaskDisclosure>
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
    </section>
  );
}
