import { useMemo, useState } from "react";
import { type Level, type Config, type Project, type Proposal } from "./data";
import { displayId, describeAction, describeCondition, type RuleTrigger } from "./ruleData";
import { ScenarioResults } from "./RuleScenarios";

import { MiniMap } from "./StudioMap";

function describeFields(data?:object):string {
  return Object.entries(data ?? {}).map(([key,value])=>{
    const label=displayId(key.replace(/([a-z])([A-Z])/g,"$1 $2"));
    if(value && typeof value==="object") return label+" ("+(describeFields(value) || "empty")+")";
    return label+" is "+(typeof value==="string"?JSON.stringify(value):String(value));
  }).join(", ");
}

function describeTrigger(trigger:RuleTrigger) {
  return [displayId(trigger.event), trigger.source && "from "+displayId(trigger.source),
    trigger.sources?.length && "from "+trigger.sources.map(displayId).join(" or "),
    trigger.tag && "tagged "+trigger.tag, trigger.ticks!==undefined && "every "+trigger.ticks+" ticks",
    describeFields(trigger.filters)].filter(Boolean).join(", ");
}

function TechnicalDetails({value}:{value:unknown}) {
  return <details><summary>Advanced details</summary><pre>{JSON.stringify(value,null,2)}</pre></details>;
}

export function ProposalReview({
  proposal,
  project,
  level,
  config,
}: {
  proposal: Proposal;
  project: Project | null;
  level?: Level;
  config?: Config;
}) {
  const documents = proposal.documents,
    baseline = proposal.base?.documents ?? {
      ...project?.documents,
      ...(project && level ? { [level.id]: level } : {}),
    };
  const previewURLs = useMemo(() => ({
    ...(proposal.assetURLs ?? project?.assetURLs),
    ...Object.fromEntries(Object.entries(proposal.sceneryArtwork ?? {}).map(([name, source]) =>
      [name, "data:image/svg+xml;charset=utf-8," + encodeURIComponent(source)])),
  }), [proposal.assetURLs, proposal.sceneryArtwork, project?.assetURLs]);
  const ids = Object.keys(documents);
  const changed = ids.filter((id) => JSON.stringify(documents[id]) !== JSON.stringify(baseline[id]));
  const [room, setRoom] = useState(changed[0] ?? level?.id ?? ids[0]);
  const id = documents[room] ? room : (changed[0] ?? ids[0]);
  const before = baseline[id],
    after = documents[id];
  const currentConfig = proposal.base?.config ?? config;
  const current = currentConfig?.movementPresets?.[currentConfig.movementPreset],
    next = proposal.config.movementPresets[proposal.config.movementPreset];
  const fieldChange = Object.keys(next ?? {}).filter(
    (k) => !current || current[k as keyof typeof current] !== next[k as keyof typeof next],
  );
  const edits = <ul>{proposal.changes.map((change, index) => <li key={index}>{change}</li>)}</ul>;
  const objectFillOpacity = proposal.kind === "room" ? 0.3 : 1;
  return (
    <div className="proposal-review">
      <h3>{proposal.kind === "idea" ? proposal.config.title : "Proposed changes"}</h3>
      {proposal.kind === "idea" && <small>Art profile · {proposal.config.artProfile==="vector"?"Vector":proposal.config.artProfile==="hand-painted"?"Hand Painted":"Pixel Art"}</small>}
      <p>{proposal.summary}</p>
      {proposal.rules &&
        JSON.stringify(proposal.base?.rules?.rules ?? []) !== JSON.stringify(proposal.rules.rules) && (
          <details className="rule-review-diff" open={proposal.kind === "rules"}>
            <summary>Rule changes</summary>
            {[
              ...new Set([
                ...(proposal.base?.rules?.rules ?? []).map((r) => r.id),
                ...proposal.rules.rules.map((r) => r.id),
              ]),
            ].map((id) => {
              const old = proposal.base?.rules?.rules.find((r) => r.id === id),
                next = proposal.rules?.rules.find((r) => r.id === id);
              if (JSON.stringify(old) === JSON.stringify(next)) return null;
              return (
                <article key={id}>
                  <b>{next?.name ?? old?.name}</b>
                  {[
                    ["Before", old],
                    ["After", next],
                  ].map(([label, record]) => {
                    const r = typeof record === "object" ? record : null;
                    return (
                      <div key={String(label)}>
                        <small>{String(label)}</small>
                        {r ? (
                          <>
                            <p>When {describeTrigger(r.when)}</p>
                            <p>If {describeCondition(r.if)}</p>
                            <p>Then {r.then.map(describeAction).join(", ") || "—"}</p>
                            {!!r.else?.length && <p>Else {r.else.map(describeAction).join(", ")}</p>}
                            <TechnicalDetails value={r}/>
                          </>
                        ) : (
                          <p>—</p>
                        )}
                      </div>
                    );
                  })}
                </article>
              );
            })}
          </details>
        )}
      {proposal.scenarios &&
        [...new Set([...(proposal.base?.scenarios ?? []), ...proposal.scenarios].map((s) => s.id))].map(
          (id) => {
            const before = proposal.base?.scenarios?.find((s) => s.id === id),
              after = proposal.scenarios?.find((s) => s.id === id);
            if (JSON.stringify(before) === JSON.stringify(after)) return null;
            return (
              <details key={id} className="rule-review-diff">
                <summary>Scenario · {after?.name ?? before?.name}</summary>
                {(
                  [
                    ["Before", before],
                    ["After", after],
                  ] as const
                ).map(([label, s]) => (
                  <article key={label}>
                    <b>{label}</b>
                    {s ? (
                      <>
                        <p>Start in {documents[s.room]?.name || displayId(s.room)}</p>
                        {!!Object.keys(s.given??{}).length && <p>Starting state · {describeFields(s.given)}</p>}
                        {s.when.map((step, i) => (
                          <p key={i}>
                            When{" "}
                            {step.ticks !== undefined
                              ? step.ticks + " ticks elapse"
                              : step.enterRoom
                                ? "enter " + (documents[step.enterRoom]?.name || displayId(step.enterRoom))
                                : [displayId(step.event ?? "Event"), step.source && "from "+displayId(step.source),
                                   step.room && "in "+(documents[step.room]?.name || displayId(step.room)), describeFields(step.data)]
                                    .filter(Boolean)
                                    .join(", ")}
                          </p>
                        ))}
                        {s.then.map((condition, i) => (
                          <p key={i}>Then {describeCondition(condition)}</p>
                        ))}
                        <TechnicalDetails value={s}/>
                      </>
                    ) : (
                      <p>Absent</p>
                    )}
                  </article>
                ))}
              </details>
            );
          },
        )}
      {!!proposal.ruleResults?.length && (
        <>
          <h4>Staged scenario results</h4>
          <ScenarioResults results={proposal.ruleResults} />
        </>
      )}
      {proposal.changes.length > 10
        ? <details><summary>{proposal.changes.length} proposed edits</summary>{edits}</details>
        : proposal.changes.length > 0 && edits}
      {ids.length > 0 && (
        <details open={["room", "tiles", "objects", "doors", "idea"].includes(proposal.kind)}>
          <summary>Room comparison</summary>
          <label className="field">
            Preview room
            <select value={id} onChange={(e) => setRoom(e.target.value)}>
              {ids.map((key) => (
                <option key={key} value={key}>
                  {documents[key].name}
                  {project && changed.includes(key) ? " · changed" : ""}
                </option>
              ))}
            </select>
          </label>
          <div className={"map-compare " + (!project ? "single" : "")}>
            {project && (
              <div>
                <h4>Current</h4>
                <MiniMap profile={project.config.artProfile} rigs={project.rigs} doc={before} urls={project.assetURLs} objectFillOpacity={objectFillOpacity} />
              </div>
            )}
            <div>
              <h4>Proposed</h4>
              <MiniMap profile={proposal.config.artProfile} rigs={project?.rigs} doc={after} urls={previewURLs} objectFillOpacity={objectFillOpacity} />
            </div>
          </div>
        </details>
      )}
      {(proposal.kind === "movement" || fieldChange.length > 0) && next && (
        <details open={proposal.kind === "movement"}>
          <summary>Movement · {proposal.config.movementPreset}</summary>
          <table>
            <thead>
              <tr>
                <th>Setting</th>
                {project && <th>Current</th>}
                <th>Proposed</th>
              </tr>
            </thead>
            <tbody>
              {(fieldChange.length ? fieldChange : Object.keys(next)).map((k) => (
                <tr key={k}>
                  <td>{k.replace(/([A-Z])/g, " $1").toLowerCase()}</td>
                  {project && <td>{current?.[k as keyof typeof next] ?? "—"}</td>}
                  <td>{next[k as keyof typeof next]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {proposal.kind === "clips" && after && (
        <div>
          <h4>Animation clips</h4>
          {after.world2d.entities
            .filter((n) => n.clips)
            .map((n) => (
              <p key={n.name}>
                {n.name} ·{" "}
                {Object.entries(n.clips!)
                  .map(
                    ([name, c]) =>
                      name +
                      " (" +
                      c.frames.length +
                      " frames, " +
                      c.frames.reduce((t, f) => t + f.seconds, 0).toFixed(2) +
                      " s)",
                  )
                  .join(" · ")}
              </p>
            ))}
        </div>
      )}
      {after &&
        (proposal.kind === "doors" || proposal.kind === "idea" || proposal.kind === "room") &&
        after.objects.some((o) => o.kind === "door") && (
          <details open={proposal.kind === "doors"}>
            <summary>Room links</summary>
            {after.objects
              .filter((o) => o.kind === "door")
              .map((o) => (
                <p key={o.id}>
                  {o.id} → {o.targetLevel} / {o.targetArrival}
                </p>
              ))}
          </details>
        )}
      {proposal.artRequests?.length > 0 && (
        <details>
          <summary>{proposal.artRequests.length} suggested art requests</summary>
          {proposal.artRequests.map((r) => (
            <p key={r.target}>
              {r.target} · {r.width} × {r.height}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}
