import { useEffect, useRef, useState, type FormEvent } from "react";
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
import { TaskDisclosure } from "./TaskDisclosure";
import "./asset-queue.css";

type Phase = "Queued" | "Generating" | "Ready" | "Cancelled" | "Failed";
type Job = { phase: Phase; revision?: string; size?: string; error?: string };
type Queue = { requests: ArtRequest[]; revision: string };
type Format = "png" | "svg";
type Brief = {
  original?: string;
  name: string;
  format: Format;
  kind: string;
  width: string;
  height: string;
  prompt: string;
  transparent: boolean;
  grid: string;
};
type ArtworkLibraryProps = {
  project: Project;
  busy: boolean;
  asset: string;
  onAsset: (file: string) => void;
  recentImports: string[];
  onPlaceAsset?: (file: string) => void;
  onEditAsset?: (file: string) => void;
  onDragAsset?: (event: React.DragEvent<HTMLButtonElement>, file:string) => void;
  placementLabel?: "Place in scene" | "Place in world";
};
type Props = ArtworkLibraryProps & {
  visible: boolean;
  importing: boolean;
  onImport: () => void;
  stopBatch: React.RefObject<(() => void) | null>;
  onBusy: (v: boolean) => void;
  review: (target: string, version: string) => void;
  notify: (s: string) => void;
  onRequests?: (requests: ArtRequest[]) => void;
  onDraft?: (target: string, version: string) => void;
};
const key = (r: ArtRequest) => JSON.stringify([r.target, r.kind, r.prompt, r.width, r.height, r.transparent, r.grid || ""]);
const promptDrivenStyle = "prompt-driven";
const kinds = ["sprite", "background", "prop", "sprite sheet", "tileset", "interface", "portrait", "effect"];
function editBrief(project: Project, request?: ArtRequest): Brief {
  const profile = project.config.artProfile ?? "pixel-art";
  return {
    original: request && key(request),
    name: request?.target.replace(/\.(png|svg)$/i, "") ?? "",
    format: (request ? /\.svg$/i.test(request.target) : profile === "vector") ? "svg" : "png",
    kind: request?.kind ?? "sprite",
    width: String(request?.width ?? (profile === "pixel-art" ? 32 : profile === "vector" ? 256 : 1024)),
    height: String(request?.height ?? (profile === "pixel-art" ? 32 : profile === "vector" ? 256 : 1024)),
    prompt: request?.prompt ?? "",
    transparent: request?.transparent ?? true,
    grid: request?.grid ?? "",
  };
}

function prepareBrief(brief: Brief): ArtRequest {
  const name = brief.name.trim().replaceAll("\\", "/").replace(/\.(png|svg)$/i, "");
  const target = (name.includes("/") ? name : "art/" + name) + "." + brief.format;
  const width = Number(brief.width), height = Number(brief.height);
  if (!name || target.length > 240 || name.split("/").some(part => !part || part.startsWith(".") || /[:*?"<>|]/.test(part)))
    throw new Error("Enter a name or a project-relative artwork path.");
  if (![width, height].every(value => Number.isInteger(value) && value >= 1 && value <= 8192))
    throw new Error("Width and height must be whole numbers from 1 to 8192.");
  const prompt = brief.prompt.trim();
  if (!prompt) throw new Error("Describe the artwork before saving this request.");
  return {target, prompt, width, height, kind: brief.kind, transparent: brief.transparent,
    ...(brief.grid.trim() ? {grid: brief.grid.trim()} : {})};
}

type GeneratedVersion = Version & {
  request?: Pick<ArtRequest, "kind" | "width" | "height" | "transparent" | "grid">;
};

function matchesBrief(version: GeneratedVersion, brief: ArtRequest) {
  const request = version.request;
  return version.generationMethod && version.target === brief.target && version.prompt === brief.prompt && request &&
    request.kind === brief.kind && request.width === brief.width && request.height === brief.height &&
    !!request.transparent === brief.transparent && (request.grid || "") === (brief.grid || "");
}

export function ProjectArtwork({project, asset, onAsset, recentImports, onPlaceAsset, onEditAsset, onDragAsset, placementLabel, busy}: ArtworkLibraryProps) {
  const [search, setSearch] = useState("");
  const [initialAsset] = useState(asset);
  const grid = useRef<HTMLDivElement>(null);
  useEffect(() => {
    setSearch("");
    grid.current?.scrollTo({top: 0});
  }, [recentImports]);
  const artwork = [...new Set([...recentImports, initialAsset, ...project.assets])].filter(file => project.assetURLs[file]);
  const query = search.trim().toLowerCase();
  const visible = artwork.filter(file => file.toLowerCase().includes(query));
  const selected = visible.includes(asset) ? asset : visible[0];
  return <section className="project-artwork" aria-label="Project artwork">
    <header>
      <h3>Project artwork</h3>
      {artwork.length > 0 && <label className="project-artwork-search">
        <Icon name="search" size={14} />
        <input type="search" aria-label="Search project artwork" placeholder="Search artwork"
          value={search} onChange={event => setSearch(event.target.value)} />
      </label>}
      {onPlaceAsset && placementLabel && <button disabled={!selected || busy}
        onClick={() => onPlaceAsset(selected)}>
        <Icon name="plus" size={14} /> {placementLabel}
      </button>}
      {onEditAsset && <button type="button" disabled={!selected || busy}
        onClick={()=>onEditAsset(selected)}>Edit source</button>}
    </header>
    {visible.length ? <div className="project-artwork-grid" ref={grid} role="group" aria-label="Artwork files">
      {visible.map(file => <button key={file} type="button" title={file} aria-label={file}
        aria-pressed={file === selected} draggable={!!onDragAsset && !busy}
        onDragStart={event=>onDragAsset?.(event,file)} onClick={() => onAsset(file)}>
        <img src={project.assetURLs[file]} alt="" loading="lazy" />
        <span>{file.split("/").pop()}</span>
      </button>)}
    </div> : <p className="quiet">{query ? "No matching artwork." : "Imported artwork and drafts you use in game appear here."}</p>}
  </section>;
}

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
    [style, setStyle] = useState(promptDrivenStyle),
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
  const [catalog, setCatalog] = useState<ArtState | null>(null);
  const [queue, setQueue] = useState<Queue>();
  const [refresh, setRefresh] = useState(0);
  const [loadingQueue, setLoadingQueue] = useState(false);
  const [savingQueue, setSavingQueue] = useState(false);
  const [queueIssue, setQueueIssue] = useState("");
  const [brief, setBrief] = useState<Brief>();
  const requests = queue?.requests ?? [];
  const onRequests = useRef(p.onRequests);
  onRequests.current = p.onRequests;
  const required = p.project.config.assetGeneration;
  const painted = p.project.config.artProfile && p.project.config.artProfile !== "pixel-art";
  const paintedPngs = painted && requests.some((req) => /\.png$/i.test(req.target));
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
    setLoadingQueue(true);
    invoke<Queue>("artQueue", {projectPath: p.project.path})
      .then(result => {
        if (!active) return;
        setQueue(result);
        onRequests.current?.(result.requests);
        setQueueIssue("");
      })
      .catch(error => { if (active) setQueueIssue(errorText(error)); })
      .finally(() => { if (active) setLoadingQueue(false); });
    return () => { active = false; };
  }, [p.visible, p.project.path, refresh]);
  useEffect(() => {
    if (!p.visible) return;
    let active = true;
    invoke<ArtState>("artCatalog")
      .then((s) => {
        if (!active) return;
        setCatalog(s);
        setStyles(s.styles);
        setImported(s.requestReferences ?? []);
        setStyle((current) => s.styles.some(preset => preset.id === current) ? current : promptDrivenStyle);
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
  const versionById = new Map(catalog?.versions.map(version => [version.id, version]));
  const latestDraft = new Map<string, Version>();
  for (const version of catalog?.versions ?? []) {
    const request = (version as GeneratedVersion).request;
    if (!request || !version.generationMethod) continue;
    if (request.width === undefined || request.height === undefined) continue;
    const briefKey = key({...request, target: version.target, prompt: version.prompt, transparent: !!request.transparent});
    const previous = latestDraft.get(briefKey);
    if (!previous || previous.created <= version.created) latestDraft.set(briefKey, version);
  }
  function jobFor(r: ArtRequest): Job | undefined {
    const briefKey = key(r), job = jobs[briefKey];
    if (!catalog || job?.phase === "Generating") return job;
    const recorded = job?.revision ? versionById.get(job.revision) : undefined;
    const version = recorded && matchesBrief(recorded, r) ? recorded : latestDraft.get(briefKey);
    if (version)
      return {phase: "Ready", revision: version.id, size: version.width + " × " + version.height, error: job?.error};
    return job?.phase === "Ready" ? undefined : job;
  }
  const todo = requests.filter((r) => !excluded.includes(key(r)) && jobFor(r)?.phase !== "Ready");

  async function saveRequests(next: ArtRequest[], message: string, closeBrief: boolean) {
    if (!queue || loadingQueue || savingQueue || running) return;
    setSavingQueue(true);
    setQueueIssue("");
    try {
      const saved = await invoke<Queue>("saveArtQueue", {projectPath: p.project.path, requests: next, revision: queue.revision});
      if (!mounted.current) return;
      setQueue(saved);
      onRequests.current?.(saved.requests);
      if (closeBrief) setBrief(undefined);
      p.notify(message);
    } catch (error) {
      if (mounted.current) setQueueIssue(errorText(error));
    } finally {
      if (mounted.current) setSavingQueue(false);
    }
  }

  async function saveBrief(event: FormEvent) {
    event.preventDefault();
    if (!brief || !queue) return;
    try {
      const request = prepareBrief(brief);
      const index = queue.requests.findIndex(row => key(row) === brief.original);
      if (brief.original && index < 0) throw new Error("This request changed. Open its current version to edit it.");
      if (queue.requests.some((row, i) => i !== index && row.target.toLowerCase() === request.target.toLowerCase()))
        throw new Error("A request already uses that artwork path.");
      const next = [...queue.requests];
      if (index < 0) next.push(request);
      else next[index] = request;
      await saveRequests(next, index < 0 ? "Artwork request added." : "Artwork request updated.", true);
    } catch (error) {
      setQueueIssue(errorText(error));
    }
  }
  async function run(requests: ArtRequest[]) {
    if (p.busy || !catalog || flags.current.running || !requests.length) return;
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
            projectPath: p.project.path,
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
            setCatalog(previous => previous && ({...previous, versions: [...previous.versions, v]}));
            p.onDraft?.(v.target, v.id);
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
  const queueLocked = !queue || loadingQueue || savingQueue || running;
  const selectedReady = requests.filter(r => jobFor(r)?.phase === "Ready").length;
  const settings = <>
        <TaskDisclosure scope="classic.art.batch" name="Batch settings" defaultOpen className="author-options">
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
        {issue && <p className="quiet" role="status">{issue}</p>}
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
  </>;
  const list = <div className="batch-list">
          {requests.map((req) => {
            const k = key(req),
              job = jobFor(req),
              checked = !excluded.includes(k),
              vector = /\.svg$/i.test(req.target),
              native = painted && !vector && !resizePainted,
              output = job?.size ? job.size + (vector ? " units" : " px") : native ? "Original size" :
                req.width + " × " + req.height + (vector ? " units" : " px");
            const version = job?.revision ? versionById.get(job.revision) : undefined;
            const active = job?.revision && catalog?.active[req.target] === job.revision;
            return (
              <article key={k} className="batch-item">
                <input
                  type="checkbox"
                  disabled={running || job?.phase === "Ready"}
                  aria-label={"Generate " + req.target}
                  checked={checked && job?.phase !== "Ready"}
                  onChange={() => setExcluded((v) => (checked ? [...v, k] : v.filter((s) => s !== k)))}
                />
                {version && (
                  <img className="asset-queue-thumbnail" src={version.url} alt="" />
                )}
                <div>
                  <b>{req.target}</b>
                  <small>
                    {req.kind} · {vector ? "Editable SVG" : painted ? "Illustrated PNG" : "Pixel art PNG"} · {output} · {active ? "In game" : job?.phase ?? "Queued"}
                  </small>
                  <p>{req.prompt}</p>
                  {job?.error && <p className="warning">{job.error}</p>}
                </div>
                <div className="asset-queue-row-actions">
                  {job?.phase === "Ready" && job.revision && <>
                    <button onClick={() => p.review(req.target, job.revision!)}>Review draft</button>
                    <button disabled={p.busy || !catalog || queueLocked} onClick={() => void run([req])}>Generate again</button>
                  </>}
                  {(job?.phase === "Cancelled" || job?.phase === "Failed") && (
                    <button disabled={p.busy || !catalog || queueLocked} onClick={() => void run([req])}>Retry</button>
                  )}
                  {current === k && <button onClick={() => void cancel(false)}>Cancel asset</button>}
                  <button disabled={queueLocked} onClick={() => setBrief(editBrief(p.project, req))}>Edit request</button>
                  <button disabled={queueLocked} title="Remove request" aria-label={"Remove request " + req.target}
                    onClick={() => void saveRequests(requests.filter(row => key(row) !== k),
                      "Artwork request removed.", brief?.original === k)}>
                    <Icon name="trash" size={15} />
                  </button>
                </div>
              </article>
            );
          })}
  </div>;
  const actions = <>
          {running ? (
            <span className="batch-count">
              {processed} / {batchTotal} processed
              <progress aria-label="Batch progress" value={processed} max={batchTotal} />
            </span>
          ) : (
            <span>
              {selectedReady} / {requests.length} ready
            </span>
          )}
          {running ? (
            <button onClick={() => cancel(true)}>Cancel batch</button>
          ) : (
            <button className="primary" disabled={p.busy || !catalog || queueLocked || !todo.length} onClick={() => run(todo)}>
              Generate selected{todo.length ? " (" + todo.length + ")" : ""}
            </button>
          )}
  </>;
  function updateBrief<K extends keyof Brief>(field: K, value: Brief[K]) {
    setBrief(previous => previous && ({...previous, [field]: value}));
  }
  return <section className="asset-queue" aria-label="Codex asset generation">
      <header className="asset-queue-heading">
        <Icon name="paintbox" size={20} />
        <h2>Codex asset generation</h2>
        <div className="asset-queue-actions">
          <button disabled={p.busy || p.importing || running} onClick={p.onImport}>
            <Icon name="upload" size={15} /> Import artwork
          </button>
          <button className="primary" disabled={queueLocked} onClick={() => setBrief(editBrief(p.project))}>
            <Icon name="plus" size={15} /> New request
          </button>
        </div>
      </header>
      <div className="asset-queue-body">
        <div className="asset-queue-requests">
          <ProjectArtwork {...p} busy={p.busy || p.importing || running} />
          <section aria-label="Asset requests">
          <div className="asset-queue-subheading"><h3>Requests</h3><span>{requests.length}</span></div>
          {loadingQueue && <p role="status">Loading artwork requests…</p>}
          {queueIssue && <div className="asset-queue-error">
            <p className="warning" role="alert">{queueIssue}</p>
            <button disabled={loadingQueue || savingQueue || running} onClick={() => setRefresh(value => value + 1)}>
              Reload queue
            </button>
          </div>}
          {running && <AssetGenerationProgress projectPath={p.project.path} />}
          {requests.length ? list : queue && !loadingQueue && <div className="asset-queue-empty">
            <Icon name="paintbox" size={26} />
            <h3>No asset requests yet</h3>
            <p>Add a brief for the artwork you want Codex to generate.</p>
            {!brief && <button disabled={queueLocked} onClick={() => setBrief(editBrief(p.project))}>Add first request</button>}
          </div>}
          </section>
        </div>
        <aside className="asset-queue-options">
          {brief && <form className="asset-queue-brief" onSubmit={event => void saveBrief(event)}>
            <h3>{brief.original ? "Edit request" : "New request"}</h3>
            <fieldset disabled={queueLocked}>
              <label className="field">Asset name or path
                <input autoFocus required maxLength={235} placeholder="forest-gate"
                  value={brief.name} onChange={event => updateBrief("name", event.target.value)} />
              </label>
              <div className="asset-queue-fields">
                <label className="field">Artwork format
                  <select value={brief.format} onChange={event => updateBrief("format", event.target.value as Format)}>
                    <option value="png">PNG</option><option value="svg">Editable SVG</option>
                  </select>
                </label>
                <label className="field">Asset type
                  <select value={brief.kind} onChange={event => updateBrief("kind", event.target.value)}>
                    {[...new Set([...kinds, brief.kind])].map(kind => <option value={kind} key={kind}>
                      {kind.charAt(0).toUpperCase() + kind.slice(1)}
                    </option>)}
                  </select>
                </label>
                <label className="field">Width
                  <input type="number" min="1" max="8192" step="1" required value={brief.width}
                    onChange={event => updateBrief("width", event.target.value)} />
                </label>
                <label className="field">Height
                  <input type="number" min="1" max="8192" step="1" required value={brief.height}
                    onChange={event => updateBrief("height", event.target.value)} />
                </label>
              </div>
              <label className="field">Prompt
                <textarea required maxLength={4096} rows={5} value={brief.prompt}
                  onChange={event => updateBrief("prompt", event.target.value)} />
              </label>
              <label className="check">
                <input type="checkbox" checked={brief.transparent} onChange={event => updateBrief("transparent", event.target.checked)} />
                Transparent background
              </label>
              {(brief.grid || ["sprite sheet", "tileset"].includes(brief.kind)) && <label className="field">Grid or frame layout
                <input maxLength={8192} value={brief.grid} onChange={event => updateBrief("grid", event.target.value)} />
              </label>}
            </fieldset>
            <div className="asset-queue-row-actions">
              <button type="button" disabled={savingQueue} onClick={() => setBrief(undefined)}>Cancel</button>
              <button className="primary" disabled={queueLocked} type="submit">Save request</button>
            </div>
          </form>}
          {settings}
        </aside>
      </div>
      <footer className="asset-queue-footer">{actions}</footer>
  </section>;
}
