import { useState } from "react";
import { invoke, errorText, type Config, type MovementPreset } from "./data";
import { availableName, defaultMovement, fieldsFor, heldJumpHeight, usesTopDownPresets, validPreset } from "./movement";
import { Num } from "./Num";
import { TaskDisclosure } from "./TaskDisclosure";

const roomStarters = ["empty-2d", "bellhop", "depot", "sideview", "sideview-action"];
const mobilityDefaults = {sprintMultiplier:1, dodgeSpeed:0, dodgeDuration:.16, dodgeCooldown:.55};

export function supportsRoomMotion(config: Config) {
  return roomStarters.includes(config.starter ?? "bellhop");
}

type SettingsProps = {config: Config; change: (config: Config) => void};

function MobilitySettings({config, change}: SettingsProps) {
  const {settings}=config;
  const update=(key:keyof typeof mobilityDefaults, value:number)=>
    change({...config, settings:{...settings, [key]:value}});
  function reset() {
    const next={...settings};
    for (const key of Object.keys(mobilityDefaults)) delete next[key];
    change({...config, settings:next});
  }
  return <TaskDisclosure scope="classic.gameplay.movement" name="Sprint and dodge">
    <Num label="Sprint speed multiplier" min={1} step={.05}
      value={settings.sprintMultiplier??mobilityDefaults.sprintMultiplier} change={value=>update("sprintMultiplier",value)}
      help="Hold Shift or press and hold the left stick to sprint. Set to 1 for normal speed."/>
    <Num label="Dodge speed (px/s)" min={0} value={settings.dodgeSpeed??mobilityDefaults.dodgeSpeed}
      change={value=>update("dodgeSpeed",value)} help="Press Ctrl or the gamepad Back button. Set to 0 to disable dodge."/>
    <Num label="Dodge duration (s)" positive step={.01} value={settings.dodgeDuration??mobilityDefaults.dodgeDuration}
      change={value=>update("dodgeDuration",value)}/>
    <Num label="Dodge recovery (s)" min={0} step={.05} value={settings.dodgeCooldown??mobilityDefaults.dodgeCooldown}
      change={value=>update("dodgeCooldown",value)} help="Wait this long after a dodge before starting another."/>
    <button type="button" disabled={!Object.keys(mobilityDefaults).some(key=>Object.hasOwn(settings,key))}
      onClick={reset}>Restore sprint and dodge defaults</button>
  </TaskDisclosure>;
}

export function RoomCameraSettings({config, change}: SettingsProps) {
  const {settings}=config;
  const sideview=config.starter==="sideview"||config.starter==="sideview-action";
  const builtinSideview=sideview&&settings.cameraFollowEnabled===undefined;
  const response=builtinSideview?9:settings.cameraFollow;
  const viewHeight=builtinSideview?360:settings.cameraViewHeight;
  const modeValue=(value:number|undefined)=>value===undefined?"default":String(value);
  function update(key:"cameraFollowEnabled"|"cameraBoundsEnabled"|"cameraFollow"|"cameraViewHeight", value:number|undefined) {
    const next={...settings};
    if(builtinSideview && key!=="cameraBoundsEnabled" && value!==undefined) {
      next.cameraFollow=response;
      next.cameraViewHeight=viewHeight;
      next.cameraFollowEnabled=1;
    }
    if(value===undefined) delete next[key];
    else next[key]=value;
    change({...config, settings:next});
  }
  return <section className="movement-panel">
    <label className="field">
      Camera follow
      <select aria-label="Camera follow" value={modeValue(settings.cameraFollowEnabled)} onChange={event=>{
        const value=event.currentTarget.value;
        update("cameraFollowEnabled",value==="default"?undefined:Number(value));
      }}>
        <option value="default">Starter default</option>
        <option value="1">Follow player</option>
        <option value="0">Hold on room entry</option>
      </select>
      {sideview&&<small className="field-help">Authored camera shots keep their own framing.</small>}
    </label>
    <Num label="Camera view height (px)" positive value={viewHeight}
      change={value=>update("cameraViewHeight",value)}
      help="The height of the view in world pixels. A smaller value zooms closer."/>
    {settings.cameraFollowEnabled!==0&&<Num label="Camera follow response" positive step={.25} value={response}
      change={value=>update("cameraFollow",value)} help="A higher value makes the camera catch up faster."/>}
    <label className="field">
      Camera bounds
      <select aria-label="Camera bounds" value={modeValue(settings.cameraBoundsEnabled)} onChange={event=>{
        const value=event.currentTarget.value;
        update("cameraBoundsEnabled",value==="default"?undefined:Number(value));
      }}>
        <option value="default">Starter default</option>
        <option value="1">Fit inside room</option>
        <option value="0">Unrestricted</option>
      </select>
    </label>
  </section>;
}

type NameAction = "Create" | "Duplicate" | "Rename";
export function MovementPanel({
  config,
  change,
  tileHeight,
  compatibilityNotice,
  notify,
}: {
  config: Config;
  change: (config: Config) => void;
  tileHeight?: number;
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
  const height=usesTopDownPresets(config)?undefined:heldJumpHeight(values);
  const fields = fieldsFor(config);
  const basics = usesTopDownPresets(config) ? fields : fields.filter(f => ["speed","jump","gravity"].includes(f.key));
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
              : usesTopDownPresets(config)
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
        {usesTopDownPresets(config) ? "Top-down movement" : "Platformer movement"}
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
      {height!==undefined&&Number.isFinite(height)&&<output aria-label="Jump height">
        Held jump height at normal gravity: {Math.round(height)} px{tileHeight? ` · ${(height/tileHeight).toFixed(1)} tiles`:""}
      </output>}
      {fine.length>0 && <TaskDisclosure scope="classic.gameplay.movement" name="Fine movement settings">
        {fine.map(fieldInput)}
      </TaskDisclosure>}
      {supportsRoomMotion(config)&&<MobilitySettings config={config} change={change}/>}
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
