import type { Condition, EventStep, Scenario, Trace } from "./ruleData";

export interface DebugEntry {
  serial: number;
  type: string;
  record?: Trace;
  state?: Record<string, unknown>;
  reason?: string;
  dropped?: number;
}

export function capturedScenario(
  entries: DebugEntry[],
  selected: DebugEntry,
  id: string,
  fallbackRoom: string,
): Scenario {
  const last = selected.record!;
  const history = entries.filter((e) => e.serial <= selected.serial);
  // Snapshots taken inside a breakpoint may contain a partially processed event.
  const anchor = [...history]
    .reverse()
    .find((e) => e.state && ["connected", "snapshot", "paused", "tick"].includes(e.reason ?? ""));
  const relevant = history.filter((e) => e.serial > (anchor?.serial ?? 0));
  if (
    relevant.some((e) => e.dropped) ||
    (!anchor && history[0]?.serial !== 1 && (history[0]?.record?.tick ?? 1) > 0)
  ) {
    throw Error(
      "The start of this trace is outside the recorded history. Pause and resume, then capture the next event.",
    );
  }
  const room = String(anchor?.state?.room || last.room || fallbackRoom);
  const given = anchor?.state ?? { room: "", visit: 0, visited: [] };
  let tick = Number(anchor?.state?.tick ?? 0);
  const when: EventStep[] = [];
  const observed = new Map<string, Condition>();
  let previousEvent: unknown;
  for (const { record } of relevant) {
    if (!record?.event) continue;
    const nextTick = record.tick ?? tick;
    if (nextTick < tick)
      throw Error("The game restarted inside this selection. Capture after the next state snapshot.");
    if (nextTick > tick) {
      const previous = when.at(-1);
      if (previous?.ticks !== undefined) previous.ticks += nextTick - tick;
      else when.push({ ticks: nextTick - tick });
      tick = nextTick;
    }
    if (record.origin === "input" && record.eventSerial !== previousEvent) {
      if (record.event === "room.entered" && record.room) when.push({ enterRoom: record.room });
      else if (!["room.exited", "room.revisited"].includes(record.event))
        when.push({
          event: record.event,
          room: record.room,
          source: record.source,
          data: record.data ?? {},
        });
    }
    previousEvent = record.eventSerial;
    if (record.eventSerial !== last.eventSerial) continue;
    for (const action of record.actions ?? []) {
      const actionId = String(action.type),
        target = String(action.target ?? "");
      const kind =
        (
          {
            door: "door",
            variable: "variable",
            flag: "variable",
            inventory: "inventory",
            objective: "objective",
            switch: "switch",
            timer: "timer",
          } as Record<string, string>
        )[actionId.split(".")[0]] ??
        (["object.enable", "object.disable"].includes(actionId) ? "enabled" : "");
      const after =
        kind === "timer" ? ((action.after as { remaining?: number } | null)?.remaining ?? 0) : action.after;
      if (
        kind &&
        target &&
        (typeof after === "string" || typeof after === "boolean" || typeof after === "number")
      )
        observed.set(kind + "/" + target, {
          op: "eq",
          left: { kind, key: target },
          right: { kind: "literal", value: after },
        });
    }
  }
  if (!when.length) throw Error("This selection contains no replayable event after the state snapshot.");
  return {
    id,
    name: (last.ruleName ?? last.event) + " at tick " + last.tick,
    room,
    given,
    when,
    then: [...observed.values()],
  };
}
