import type {RuleDocument} from "./ruleData";
import type {CueKind, Story} from "./storyData";

export type StoryUse = {label: string; open?: () => void};

export function RemoveStoryRecord({label, uses, remove, disabled}: {
  label: string; uses: StoryUse[]; remove: () => void; disabled?: boolean;
}) {
  return <>
    <button disabled={disabled || uses.length > 0} onClick={remove}>{label}</button>
    {uses.length > 0 && <details>
      <summary>Used by {uses.length} {uses.length === 1 ? "reference" : "references"}</summary>
      <ul>{uses.map((use, index) => <li key={index}>
        {use.open ? <button onClick={use.open}>{use.label}</button> : use.label}
      </li>)}</ul>
    </details>}
  </>;
}

export function interactionUses(story: Story, field: "sequence" | "conversation", id: string,
                                openInteraction?: (room: string, id: string) => void): StoryUse[] {
  return Object.entries(story.rooms).flatMap(([roomId, room]) =>
    (room.interactions ?? []).filter(item => item[field] === id)
      .map(item => ({label: "Interaction " + (item.label || item.id) + " in " + roomId,
        open: openInteraction && (() => openInteraction(roomId, item.id))})));
}

export function sequenceUses(story: Story, kind: CueKind, target: string,
                             {room, openSequence}: {room?: string; openSequence?: (id: string) => void} = {}): StoryUse[] {
  return Object.entries(story.sequences).flatMap(([id, cues]) => {
    if (room && !story.rooms[room]?.interactions?.some(item => item.sequence === id)) return [];
    return cues.flatMap((cue, index) => cue.kind === kind && cue.target === target
      ? [{label: "Sequence " + id + " · cue " + (index + 1), open: openSequence && (() => openSequence(id))}] : []);
  });
}

export function ruleUses(rules: RuleDocument | undefined, used: (rule: RuleDocument["rules"][number]) => boolean,
                         openRule?: (id: string) => void): StoryUse[] {
  return (rules?.rules ?? []).filter(used).map(rule => ({
    label: "Rule " + (rule.name || rule.id),
    open: openRule && (() => openRule(rule.id)),
  }));
}
