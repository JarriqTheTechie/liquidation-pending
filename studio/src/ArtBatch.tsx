import { useEffect, useRef, useState } from "react";
import {
  errorText,
  invoke,
  type ArtState,
  type ArtRequest,
  type ArtReference,
  type Project,
  type Version,
} from "./data";
import { AssetGenerationProgress, AssetReferences, mergeReferences } from "./ArtGeneration";
import { Icon } from "./Icon";
import {TaskDisclosure} from "./TaskDisclosure";

type Phase = "Queued" | "Generating" | "Ready" | "Cancelled" | "Failed";
type Job = { phase: Phase; revision?: string; size?: string; error?: string };
type Props = {
  project: Project;
  requests: ArtRequest[];
  visible: boolean;
  close: () => void;
  busy: boolean;
  stopBatch: React.RefObject<(() => void) | null>;
  onBusy: (v: boolean) => void;
  review: (target: string, version: string) => void;
  notify: (s: string) => void;
};
const key = (r: ArtRequest) => JSON.stringify([r.target, r.prompt, r.width, r.height, r.transparent]);
export function ArtBatch(p: Props) {
  const storage = "studio-art-batch:" + p.project.path;
  const [jobs, setJobs] = useState<Record<string, Job>>(() => {
    try {
      const data = JSON.parse(localStorage.getItem(storage) ?? "{}") as Record<string, Job>;
      for (const [k, v] of Object.entries(data))
        if (v.phase === "Generating") data[k] = { phase: "Cancelled", error: "Generation was interrupted." };
      return data;
    } catch {
      return {};
    }
  });
  const [excluded, setExcluded] = useState<string[]>([]),
    [current, setCurrent] = useState(""),
    [running, setRunning] = useState(false);
  const [styles, setStyles] = useState<ArtState["styles"]>([]),
    [style, setStyle] = useState(""),
    [models, setModels] = useState<ArtState["models"]>([]),
    [model, setModel] = useState(""),
    [effort, setEffort] = useState("");
  const [issue, setIssue] = useState("");
  const [imported, setImported] = useState<ArtReference[]>([]),
    [chosen, choose] = useState<string[]>([]),
    [projectFiles, chooseFiles] = useState<string[]>([]);
  const [batchTotal, setBatchTotal] = useState(0),
    [processed, setProcessed] = useState(0);
  const [resizePainted, setResizePainted] = useState(false);
  const required = p.project.config.assetGeneration;
  const painted = p.project.config.artProfile && p.project.config.artProfile !== "pixel-art";
  const paintedPngs = painted && p.requests.some((req) => /\.png$/i.test(req.target));
  const flags = useRef({ stop: false, skip: false, running: false }),
    mounted = useRef(true);
  useEffect(() => {
    p.stopBatch.current = () => {
      flags.current.stop = true;
    };
    return () => {
      p.stopBatch.current = null;
    };
  }, [p.stopBatch]);
  useEffect(() => {
    try {
      localStorage.setItem(storage, JSON.stringify(jobs));
    } catch {}
  }, [jobs, storage]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      flags.current.stop = true;
    };
  }, []);
  useEffect(() => {
    if (!p.visible) return;
    let active = true;
    invoke<ArtState>("artCatalog")
      .then((s) => {
        if (!active) return;
        setStyles(s.styles);
        setImported(s.requestReferences ?? []);
        setStyle((v) => v || s.defaults.styleId || s.styles[0]?.id || "");
        setModel((v) => v || s.defaults.model);
        setEffort((v) => v || s.defaults.effort);
      })
      .catch((e) => active && setIssue(errorText(e)));
    invoke<ArtState>("artState")
      .then((s) => {
        if (!active) return;
        setModels(s.models);
        setIssue(s.issue ?? "");
        const m = s.models.find((m) => m.id === s.defaults.model) ?? s.models[0];
        if (m) {
          setModel((v) => (s.models.some((x) => x.id === v) ? v : m.id));
          setEffort((v) => (m.efforts.includes(v) ? v : m.defaultEffort));
        }
      })
      .catch((e) => active && setIssue(errorText(e)));
    return () => {
      active = false;
    };
  }, [p.visible, p.project.path]);
  const mark = (r: ArtRequest, job: Job) => setJobs((old) => ({ ...old, [key(r)]: job }));
  const todo = p.requests.filter((r) => !excluded.includes(key(r)) && jobs[key(r)]?.phase !== "Ready");
  async function run(requests: ArtRequest[]) {
    if (p.busy || flags.current.running || !requests.length) return;
    flags.current = { stop: false, skip: false, running: true };
    setRunning(true);
    setBatchTotal(requests.length);
    setProcessed(0);
    p.onBusy(true);
    let success = 0;
    try {
      for (const req of requests) {
        if (flags.current.stop || !mounted.current) break;
        flags.current.skip = false;
        setCurrent(key(req));
        mark(req, { phase: "Generating" });
        try {
          const v = await invoke<Version>("generateArt", {
            ...req,
            resizeOutput: !!painted && /\.png$/i.test(req.target) && resizePainted,
            model: required?.model ?? model,
            effort: required?.effort ?? effort,
            styleId: style,
            requestReferenceIds: chosen,
            references: projectFiles,
            ...(p.project.assetURLs[req.target] ? { baseAsset: req.target } : {}),
          });
          if (mounted.current) {
            mark(req, { phase: "Ready", revision: v.id, size: v.width + " × " + v.height });
            success++;
          }
        } catch (e) {
          if (mounted.current)
            mark(req, {
              phase: flags.current.skip || flags.current.stop ? "Cancelled" : "Failed",
              error: errorText(e),
            });
        } finally {
          if (mounted.current) setProcessed((v) => v + 1);
        }
      }
      if (mounted.current)
        p.notify(success + " art revision" + (success === 1 ? "" : "s") + " ready to review.");
    } finally {
      flags.current.running = false;
      p.onBusy(false);
      if (mounted.current) {
        setRunning(false);
        setCurrent("");
      }
    }
  }
  async function cancel(all: boolean) {
    flags.current.skip = true;
    if (all) flags.current.stop = true;
    try {
      await invoke("cancelArt");
    } catch (e) {
      setIssue(errorText(e));
    }
  }
  if (!p.visible) return null;
  return (
    <div className="modal-back">
      <section className="modal batch-modal" role="dialog" aria-modal="true" aria-label="Art requests">
        <div className="author-heading">
          <span className="idea-glyph">
            <Icon name="paintbox" size={20} />
          </span>
          <div>
            <small>Project artwork</small>
            <h2>Art requests</h2>
          </div>
          <button className="iconbtn" aria-label="Close art requests" onClick={p.close}>
            <Icon name="close" />
          </button>
        </div>
        <p className="quiet">
          Each selected asset uses the references below. Compare and adopt the resulting drafts in Art.
        </p>
        <TaskDisclosure scope="classic.art.batch" name="Batch settings" className="author-options">
          <div className="batch-controls">
            <label className="field">
              Style preset
              <select disabled={running} value={style} onChange={(e) => setStyle(e.target.value)}>
                {styles.map((s) => (
                  <option value={s.id} key={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Model
              <select
                disabled={running || !!required}
                value={required?.model ?? model}
                onChange={(e) => {
                  setModel(e.target.value);
                  setEffort(models.find((m) => m.id === e.target.value)?.defaultEffort ?? "");
                }}
              >
                {required ? <option value={required.model}>{required.model}</option> :
                  !models.length ? <option value={model}>{model || "Default"}</option> : models.map((m) => (
                  <option value={m.id} key={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Reasoning effort
              <select disabled={running || !!required} value={required?.effort ?? effort} onChange={(e) => setEffort(e.target.value)}>
                {required ? <option>{required.effort}</option> : !models.length ? <option>{effort}</option> : models
                  .find((m) => m.id === model)
                  ?.efforts.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
              </select>
            </label>
          </div>
          {paintedPngs && <label className="check">
            <input type="checkbox" checked={resizePainted} disabled={running} onChange={(e) => setResizePainted(e.target.checked)} />
            Resize illustrated PNGs to the requested dimensions
          </label>}
        </TaskDisclosure>
        {issue && <p className="quiet">{issue}</p>}
        <TaskDisclosure scope="classic.art.batch" name="Shared references" summary={chosen.length + projectFiles.length} className="author-options">
          <AssetReferences
            project={p.project}
            imported={imported}
            chosen={chosen}
            choose={choose}
            projectFiles={projectFiles}
            chooseFiles={chooseFiles}
            disabled={running}
            onImport={(records) => setImported((old) => mergeReferences(old, records))}
          />
        </TaskDisclosure>
        {running && <AssetGenerationProgress projectPath={p.project.path} />}
        <div className="batch-list">
          {p.requests.map((req) => {
            const k = key(req),
              job = jobs[k],
              checked = !excluded.includes(k),
              vector = /\.svg$/i.test(req.target),
              native = painted && !vector && !resizePainted,
              output = job?.size ? job.size + (vector ? " units" : " px") : native ? "Original size" :
                req.width + " × " + req.height + (vector ? " units" : " px");
            return (
              <article key={k} className="batch-item">
                <input
                  type="checkbox"
                  disabled={running || job?.phase === "Ready"}
                  aria-label={"Generate " + req.target}
                  checked={checked}
                  onChange={() => setExcluded((v) => (checked ? [...v, k] : v.filter((s) => s !== k)))}
                />
                <div>
                  <b>{req.target}</b>
                  <small>
                    {req.kind} · {vector ? "Editable SVG" : painted ? "Illustrated PNG" : "Pixel art PNG"} · {output} · {job?.phase ?? "Queued"}
                  </small>
                  <p>{req.prompt}</p>
                  {job?.error && <p className="warning">{job.error}</p>}
                </div>
                {job?.phase === "Ready" && job.revision && (
                  <button onClick={() => p.review(req.target, job.revision!)}>Review art</button>
                )}
                {(job?.phase === "Cancelled" || job?.phase === "Failed") && (
                  <button disabled={p.busy} onClick={() => run([req])}>
                    Retry
                  </button>
                )}
                {current === k && <button onClick={() => cancel(false)}>Cancel asset</button>}
              </article>
            );
          })}
        </div>
        <footer>
          {running ? (
            <span className="batch-count">
              {processed} / {batchTotal} processed
              <progress aria-label="Batch progress" value={processed} max={batchTotal} />
            </span>
          ) : (
            <span>
              {p.requests.filter((r) => jobs[key(r)]?.phase === "Ready").length} / {p.requests.length} ready
            </span>
          )}
          <button onClick={p.close}>{running ? "Continue editing" : "Close"}</button>
          {running ? (
            <button onClick={() => cancel(true)}>Cancel batch</button>
          ) : (
            <button className="primary" disabled={p.busy || !todo.length} onClick={() => run(todo)}>
              Generate selected{todo.length ? " (" + todo.length + ")" : ""}
            </button>
          )}
        </footer>
      </section>
    </div>
  );
}
