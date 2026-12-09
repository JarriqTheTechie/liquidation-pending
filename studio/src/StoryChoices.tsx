import { useEffect, useRef, useState } from "react";
import { errorText } from "./data";
import { displayId, type Variable } from "./ruleData";

export type FlagChoices = {
  variables: Variable[];
  create: (name: string) => Promise<Variable>;
};

export function flagName(flags: FlagChoices, id: string) {
  return flags.variables.find(variable => variable.id === id)?.name?.trim() || displayId(id);
}

type ChoiceProps = {
  label: string;
  value: string;
  options: string[];
  change: (id: string) => void;
  empty?: string;
  nameOf?: (id: string) => string | undefined;
};

export function ChoiceField({label, value, options, change, empty, nameOf}: ChoiceProps) {
  const names = options.map(id => nameOf?.(id)?.trim() || displayId(id));
  const duplicates = new Set(names.filter((name, index) => names.indexOf(name) !== index));
  return <label className="field">{label}<select aria-label={label} value={value} onChange={event => change(event.target.value)}>
    {empty && <option value="">{empty}</option>}
    {value && !options.includes(value) && <option value={value}>{value} (missing)</option>}
    {options.map((id, index) => <option value={id} key={id}>{names[index]}{duplicates.has(names[index]) && " (" + id + ")"}</option>)}
  </select></label>;
}

export function FlagField({label, value, flags, change, empty = "None", exclude = []}: {
  label: string; value: string; flags: FlagChoices; change: (id: string) => void; empty?: string; exclude?: string[];
}) {
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [issue, setIssue] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  async function create() {
    if (busy || !name.trim()) return;
    setBusy(true);
    setIssue("");
    try {
      const flag = await flags.create(name);
      if (!active.current) return;
      if (exclude.includes(flag.id)) throw Error("This flag is already in this preset.");
      change(flag.id);
      setName("");
      setAdding(false);
    } catch (error) {
      if (active.current) setIssue(errorText(error));
    } finally {
      if (active.current) setBusy(false);
    }
  }
  return <div className="story-stack" role="group" aria-label={label + " options"}>
    <ChoiceField {...{label, value, change, empty}} options={flags.variables.map(v => v.id).filter(id => !exclude.includes(id))}
      nameOf={id => flagName(flags, id)}/>
    {adding ? <div className="story-action-row">
      <label className="field">Flag name<input autoFocus value={name} disabled={busy} onChange={event => setName(event.target.value)}
        onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); void create(); } }}/></label>
      <button type="button" disabled={busy || !name.trim()} onClick={() => void create()}>Create flag</button>
      <button type="button" disabled={busy} onClick={() => {setAdding(false); setIssue("");}}>Cancel</button>
    </div> : <button type="button" onClick={() => setAdding(true)}>+ New Flag</button>}
    {issue && <p role="alert">{issue}</p>}
  </div>;
}
