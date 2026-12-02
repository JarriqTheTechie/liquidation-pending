import {useEffect, useRef, useState, type ReactNode} from "react";
import {ActionEditor, Choice, ConditionEditor, Field, ItemTools, moved, TriggerEditor, type Context} from "./RuleFields";
import {TaskDisclosure} from "./TaskDisclosure";
import {blankCondition, describeAction, describeCondition, displayId, hasConditionalBranch, listObjects, objectReferences, type RuleAction, type RuleRow} from "./ruleData";
import "./scene-events.css";

export interface SceneEventView {
  target: HTMLElement;
  object?: {id: string; kind: string};
  openRule: (id: string) => void;
  showTarget?: (room: string, id: string) => void | Promise<void>;
  highlights?: (qualifiedIds: string[]) => void;
}

type EventChoice = {value: string; label: string};
const spatialEvents: Record<string, EventChoice[]> = {
  zone: [{value: "zone.entered", label: "Player enters"}, {value: "zone.exited", label: "Player exits"}],
  door: [{value: "door.traversed", label: "Player uses door"}, {value: "interaction.accepted", label: "Interaction accepted"}],
  switch: [{value: "switch.on", label: "Switch turns on"}, {value: "switch.off", label: "Switch turns off"}],
  plate: [{value: "plate.pressed", label: "Plate pressed"}, {value: "plate.released", label: "Plate released"}],
  "room-object": [
    {value: "object.carried", label: "Object picked up"}, {value: "object.dropped", label: "Object dropped"},
    {value: "object.thrown", label: "Object thrown"}, {value: "object.caught", label: "Object caught"},
    {value: "object.broken", label: "Object breaks"}, {value: "object.stacked", label: "Object stacked"},
  ],
  socket: [{value: "socket.filled", label: "Socket filled"}, {value: "socket.emptied", label: "Socket emptied"}],
  surface: [{value: "surface.entered", label: "Player enters"}, {value: "surface.exited", label: "Player exits"},
    {value: "bounce.activated", label: "Bounce pad activated"}],
  enemy: [{value: "sight.gained", label: "Spots player"}, {value: "ai.heard_noise", label: "Hears player"},
    {value: "ai.target_acquired", label: "Detects player"}, {value: "ai.help_called", label: "Calls for help"},
    {value: "escort.completed", label: "Escort arrives"}],
  hold: [{value: "mechanic.completed", label: "Hold completed"}],
  charge: [{value: "mechanic.charged", label: "Charge released"}],
  timing: [{value: "mechanic.timed", label: "Timing attempt"}],
  resource: [{value: "mechanic.gathered", label: "Resource gathered"}],
  craft: [{value: "mechanic.crafted", label: "Item crafted"}, {value: "mechanic.denied", label: "Materials missing"}],
  build: [{value: "mechanic.built", label: "Construction complete"}, {value: "mechanic.denied", label: "Materials missing"}],
  loot: [{value: "mechanic.loot", label: "Loot collected"}],
  "power-up": [{value: "power_up.collected", label: "Power-up collected"}],
  "race-start": [{value: "race.started", label: "Race starts"}, {value: "race.lap_completed", label: "Lap completed"},
    {value: "race.completed", label: "Race finishes"}],
  "race-split": [{value: "race.split", label: "Split gate crossed"}],
};
const roomEvents: EventChoice[] = [
  {value: "room.entered", label: "Room entered"},
  {value: "room.exited", label: "Room exited"},
];

const supportedStageEvents: Record<string, string[]> = {
  "waypoint-route":["route.arrived","route.departed","route.branched"],
  elevator:["route.arrived","route.branched","vehicle.boarded","vehicle.exited"],
  vehicle:["vehicle.boarded","vehicle.exited","route.arrived"],
  "camera-rail":["camera.rail_entered","camera.rail_exited"],
  ladder:["ladder.mounted","ladder.dismounted"],ledge:["ledge.grabbed","ledge.mantled","ledge.released"],
  "wall-traversal":["wall.slide_started","wall.slide_ended","wall.jumped"],
  zipline:["zipline.mounted","zipline.dismounted"],grapple:["grapple.attached","grapple.released"],
  "puzzle-switch":["puzzle.switch_changed"],"puzzle-receiver":["puzzle.light_changed"],
  "puzzle-spring":["puzzle.spring_activated"],"puzzle-device":["puzzle.power_changed","puzzle.arrived"],
  "puzzle-hinge":["puzzle.power_changed","puzzle.arrived"],"puzzle-bridge":["puzzle.power_changed","puzzle.arrived"],
  "puzzle-pulley":["puzzle.power_changed","puzzle.arrived"],"puzzle-swing":["puzzle.power_changed","puzzle.arrived"],
  "puzzle-rope":["puzzle.power_changed","puzzle.arrived"],
  "world-clock":["world.day_changed"],"weather-cycle":["world.weather_changed"],"npc-schedule":["world.schedule_changed"],
  restock:["world.restocked"],shop:["economy.traded"],barter:["economy.traded"],
  storage:["economy.storage_changed"],production:["economy.production_started","economy.produced"],
  "tactics-board":["tactics.turn_started","tactics.turn_ended","tactics.unit_moved","tactics.unit_committed",
    "tactics.points_changed","tactics.points_exhausted","tactics.round_started","tactics.round_ended"],
  "local-coop":["coop.joined","coop.left","coop.downed","coop.revived"],
};

function matches(rule: RuleRow, room: string, object?: SceneEventView["object"]) {
  const sources = [...(rule.when.sources ?? []), ...(rule.when.source ? [rule.when.source] : [])];
  if (!object) return rule.room === room && !sources.length;
  return (!rule.room || rule.room === room) && sources.some(source => source === `${room}/${object.id}` || source === object.id);
}

function EventClause({name, children}: {name: "When" | "If" | "Then" | "Else"; children: ReactNode}) {
  return <div className="scene-event-clause" data-branch={name.toLowerCase()}>
    <strong>{name}</strong><div className="scene-event-clause-body">{children}</div>
  </div>;
}

function EventOutline({when, condition, then, otherwise, conditional, preview = false}: {
  when: ReactNode;
  condition?: ReactNode;
  then: ReactNode;
  otherwise?: ReactNode;
  conditional: boolean;
  preview?: boolean;
}) {
  return <div className={preview ? "scene-event-outline scene-event-preview" : "scene-event-outline"}
    role="group" aria-label="Event outline">
    <EventClause name="When">{when}</EventClause>
    <div className="scene-event-indent">
      {condition != null && <EventClause name="If">{condition}</EventClause>}
      {conditional ? <div className="scene-event-indent"><EventClause name="Then">{then}</EventClause></div>
        : <EventClause name="Then">{then}</EventClause>}
      {otherwise != null && <EventClause name="Else">{otherwise}</EventClause>}
    </div>
  </div>;
}

function ActionPreview({rows}: {rows: RuleAction[]}) {
  if (!rows.length) return <span className="quiet">No actions</span>;
  if (rows.length === 1) return <span>{describeAction(rows[0])}</span>;
  return <ul>{rows.map((action, index) => <li key={index}>{describeAction(action)}</li>)}</ul>;
}

function EventActions({name, rows, ctx, change}: {
  name: string;
  rows: RuleAction[];
  ctx: Context;
  change: (rows: RuleAction[]) => void;
}) {
  const summary = rows.length === 1 ? describeAction(rows[0]) : rows.length || undefined;
  return <TaskDisclosure scope="scene.events.details" name={name} summary={summary}>
    {rows.map((action, index) => <div className="scene-event-action" key={index}>
      <ActionEditor a={action} ctx={ctx} change={value => change(rows.map((item, i) => i === index ? value : item))}/>
      <ItemTools index={index} count={rows.length} label={`${name.toLowerCase()} ${index + 1}`}
        move={to => change(moved(rows, index, to))} remove={() => change(rows.filter((_, i) => i !== index))}/>
    </div>)}
    <button type="button" onClick={() => change([...rows, {type: "message.show", value: ""}])}>Add action</button>
  </TaskDisclosure>;
}

export function SceneEvents({ctx, room, view, locked, create, change}: {
  ctx: Context;
  room: string;
  view: SceneEventView;
  locked: boolean;
  create: (event: string, name: string, action: RuleAction) => string;
  change: (rule: RuleRow) => void;
}) {
  const rows = ctx.book.rules.filter(row => matches(row, room, view.object));
  const [selected, select] = useState("");
  const [adding, setAdding] = useState(false);
  const [event, setEvent] = useState("");
  const [action, setAction] = useState("");
  const [door, setDoor] = useState("");
  const [message, setMessage] = useState("");
  const rule = rows.find(row => row.id === selected) ?? rows[0];
  const eventName = rule
    ? ctx.catalog.find(entry => entry.id === rule.when.event)?.label ?? displayId(rule.when.event)
    : "";
  const conditional = hasConditionalBranch(rule?.if);
  const conditionSummary = conditional ? describeCondition(rule?.if) : undefined;
  const stageEvents=view.object?supportedStageEvents[view.object.kind]??[]:[];
  const choices = (view.object ? spatialEvents[view.object.kind] ?? stageEvents.map(value=>({
      value,label:ctx.catalog.find(entry=>entry.id===value)?.label??displayId(value),
    })) : roomEvents)
    .filter(option => ctx.catalog.some(entry => entry.available && entry.id === option.value));
  const doors = listObjects(ctx.docs, "door");
  const actions = [
    ...(doors.length ? [{value: "door.unlock", label: "Unlock door"}] : []),
    {value: "message.show", label: "Show message"},
  ].filter(option => !ctx.actions || ctx.actions.some(entry => entry.id === option.value));
  const nextEvent = choices.find(option => option.value === event) ?? choices[0];
  const nextAction = actions.find(option => option.value === action) ?? actions[0];
  const needsDoor = nextAction?.value === "door.unlock";
  const canCreate = !!(nextEvent && nextAction && (needsDoor ? doors.some(option => option.value === door) : message.trim()));
  const targets = rule
    ? objectReferences([...rule.then, ...(rule.else ?? [])].map(effect => effect.target), ctx.docs).join("\n") : "";
  const highlight = useRef(view.highlights);
  useEffect(() => { highlight.current = view.highlights; }, [view.highlights]);
  useEffect(() => {
    highlight.current?.(targets ? targets.split("\n") : []);
    return () => highlight.current?.([]);
  }, [targets]);

  function addEvent() {
    if (!canCreate || !nextEvent || !nextAction) return;
    const effect = needsDoor ? {type: nextAction.value, target: door} : {type: nextAction.value, value: message.trim()};
    select(create(nextEvent.value, `${nextEvent.label} · ${nextAction.label}`, effect));
    setAdding(false);
  }

  return <fieldset className="scene-event-editor" disabled={locked}>
    <div className="scene-event-toolbar">
      {choices.length > 0 && actions.length > 0 && <button type="button" aria-expanded={adding} onClick={() => setAdding(!adding)}>
        {adding ? "Cancel" : "Add event"}
      </button>}
      <button type="button" onClick={() => view.openRule(rule?.id ?? "")}>{rule ? "Edit event" : "Open Rules"}</button>
    </div>
    {adding && <div className="scene-event-create">
      <Choice name="When" value={nextEvent?.value ?? ""} options={choices} choose={setEvent}/>
      <Choice name="Then" value={nextAction?.value ?? ""} options={actions} choose={setAction}/>
      {needsDoor ? <Choice name="Door" value={door} options={doors} blank="Choose a door" choose={setDoor}/>
        : <Field name="Message"><input aria-label="Message" value={message} onChange={e => setMessage(e.target.value)}/></Field>}
      <button type="button" disabled={!canCreate} onClick={addEvent}>Create event</button>
    </div>}
    {rule ? <>
      <Choice name="Scene event" value={rule.id} options={rows.map(row => ({value: row.id, label: row.name}))} choose={select}/>
      <EventOutline preview conditional={conditional} when={eventName} condition={conditionSummary} then={<ActionPreview rows={rule.then}/>}
        otherwise={rule.else?.length ? <ActionPreview rows={rule.else}/> : undefined}/>
      {view.showTarget && targets && <div className="scene-event-toolbar">{targets.split("\n").map(target => {
        const [targetRoom, id] = target.split("/");
        return <button type="button" key={target} onClick={() => void view.showTarget?.(targetRoom, id)}>Select {id}</button>;
      })}</div>}
      <TaskDisclosure scope="scene.events" name="Event details" className="scene-event-details">
        <Field name="Event name"><input aria-label="Event name" value={rule.name} onChange={e => change({...rule, name: e.target.value})}/></Field>
        <label className="check"><input type="checkbox" checked={rule.enabled !== false} onChange={e => change({...rule, enabled: e.target.checked})}/> Enabled</label>
        <EventOutline conditional={conditional} when={<TaskDisclosure scope="scene.events.details" name="Trigger" summary={eventName}>
            <TriggerEditor ctx={ctx} trigger={rule.when} change={when => {
              if (when.event !== rule.when.event && view.object) {
                const {source, sources} = rule.when;
                const filters = view.object.kind === "zone" && when.event.startsWith("zone.") && ctx.actor ? {actor: `${room}/${ctx.actor}`} : undefined;
                change({...rule, when: {...when, ...(source ? {source} : {}), ...(sources ? {sources} : {}), ...(filters ? {filters} : {})}});
              } else change({...rule, when});
            }}/>
          </TaskDisclosure>}
          condition={<TaskDisclosure scope="scene.events.details" name="Conditions" summary={conditionSummary}>
            <ConditionEditor compact ctx={ctx} condition={rule.if ?? blankCondition()} event={rule.when.event} change={condition => change({...rule, if: condition})}/>
          </TaskDisclosure>}
          then={<EventActions name="Actions" rows={rule.then} ctx={ctx} change={then => change({...rule, then})}/>}
          otherwise={<EventActions name="Otherwise" rows={rule.else ?? []} ctx={ctx} change={actions => change({...rule, else: actions})}/>}/>
      </TaskDisclosure>
    </> : !adding && <p className="scene-event-summary">No events attached.</p>}
  </fieldset>;
}
