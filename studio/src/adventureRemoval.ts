import {fieldLabel, num, object, recordName, records, str, titleOf, type RecordData, type Value} from "./adventureData";

export type RemovalBlocker = {
  description: string;
  location?: {section: string; id: string; field: string; entries?: Record<string, number>};
};

// The editor displays these links even when a draft already has unrelated validation errors.
const referenceFields: Record<string, Record<string, string>> = {
  settings: {escapeMission: "missions", escapeTarget: "instances"},
  instances: {prefab: "prefabs", items: "items", vehicle: "vehicles", contact: "contacts", escapeTarget: "instances"},
  prefabs: {items: "items", vehicle: "vehicles", contact: "contacts", escapeTarget: "instances"},
  routes: {vehicle: "vehicles"},
  contacts: {instance: "instances"},
  missions: {source: "instances", target: "instances", requires: "missions", relationship: "contacts", requiresHolding: "holdings"},
  encounters: {target: "instances", districts: "districts"},
};
const ruleSourceTables: Record<string, string> = {
  "district.entered": "districts",
  "holding.started": "holdings", "holding.settled": "holdings",
  "mission.started": "missions", "mission.completed": "missions",
  "relationship.changed": "contacts", "npc.spoken": "contacts",
  "encounter.started": "encounters", "encounter.completed": "encounters",
  "item.purchased": "items", "item.used": "items",
  "property.acquired": "instances", "property.upgraded": "instances",
  "safehouse.saved": "instances", "safehouse.rested": "instances", "safehouse.loaded": "instances",
  "vehicle.entered": "instances", "vehicle.exited": "instances", "vehicle.repaired": "instances",
  "ending.reached": "endings",
};

export function recordRemovalBlockers(data: RecordData, section: string, id: string): RemovalBlocker[] {
  const result: RemovalBlocker[] = [];
  const matches = (value: Value | undefined) => value === id || Array.isArray(value) && value.includes(id);
  function add(owner: string, row: RecordData, field: string, detail: string, entries?: Record<string, number>) {
    if (owner === section && row.id === id) return;
    const name = owner === "settings" ? "Game settings" : titleOf(row) + " (" + recordName(owner) + ")";
    result.push({description: name + " · " + detail, location: {section: owner, id: str(row.id), field, entries}});
  }
  for (const [owner, fields] of Object.entries(referenceFields)) {
    const settings = data.settings;
    const rows = owner === "settings" && object(settings) ? [settings] : records(data, owner);
    for (const row of rows) {
      const overrides = object(row.overrides) ? row.overrides : {};
      for (const [field, target] of Object.entries(fields)) {
        if (section !== target) continue;
        if (owner === "instances" && field !== "prefab" && Object.hasOwn(overrides, field)) {
          if (matches(overrides[field])) add(owner, row, "overrides", "Override " + fieldLabel(owner, field));
        } else if (matches(row[field])) add(owner, row, field, fieldLabel(owner, field));
      }
    }
  }
  if (section === "instances") {
    for (const row of records(data, "contacts")) {
      records(row, "schedule").forEach((entry, index) => {
        if (entry.instance === id) add("contacts", row, "schedule", "Schedule entry " + (index + 1), {schedule: index});
      });
    }
  }
  if (section === "contacts") {
    const target = records(data, "contacts").find(row => row.id === id);
    const choiceFlags = (row: RecordData) => records(row, "choices")
      .flatMap(choice => [str(row.id) + "/" + str(choice.id), str(choice.flag)].filter(Boolean));
    const retained = new Set(records(data, "contacts").filter(row => row.id !== id).flatMap(choiceFlags));
    const removedFlags = new Set(target ? choiceFlags(target).filter(flag => !retained.has(flag)) : []);
    for (const owner of ["missions", "endings"]) {
      for (const row of records(data, owner)) {
        if (removedFlags.has(str(row.requiresChoice))) add(owner, row, "requiresChoice", "Required conversation choice");
        if (owner !== "endings") continue;
        records(row, "variations").forEach((entry, index) => {
          if (entry.contact === id || removedFlags.has(str(entry.flag)))
            add(owner, row, "variations", "Ending variation " + (index + 1), {variations: index});
        });
      }
    }
  }
  for (const row of records(data, "rules")) {
    if ((ruleSourceTables[str(row.event)] === section && row.source === id) ||
      (section === "vehicles" && row.event === "vehicle.purchased" && row.source === "@owned-" + id))
      add("rules", row, "source", "Event source");
  }
  if (section === "districts") {
    const remaining = records(data, "districts").filter(row => row.id !== id);
    if (!remaining.length) result.push({description: "The campaign needs at least one district."});
    else {
      const settings = object(data.settings) ? data.settings : {};
      const first = remaining[0];
      const x = num(settings.startX, num(first.x) + num(first.width) / 2);
      const y = num(settings.startY, num(first.y) + num(first.height) / 2);
      if (!remaining.some(row => num(row.x) <= x && x < num(row.x) + num(row.width) &&
        num(row.y) <= y && y < num(row.y) + num(row.height)))
        result.push({description: "The player start must be inside a remaining district.",
          location: {section: "settings", id: "", field: "startX"}});
    }
  }
  return result;
}
