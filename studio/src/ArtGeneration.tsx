import { useEffect, useState } from "react";
import { errorText, invoke, type ArtProgress, type ArtReference, type Project } from "./data";
import "./art-generation.css";

export function AssetGenerationProgress({
  projectPath,
  compact = false,
}: {
  projectPath: string;
  compact?: boolean;
}) {
  const [progress, setProgress] = useState<ArtProgress | null>(null);
  useEffect(() => {
    let mounted = true;
    setProgress(null);
    const update = (next: ArtProgress | null) => {
      if (!mounted || next?.projectPath !== projectPath) return;
      setProgress((prev) => (!prev || next.serial >= prev.serial ? next : prev));
    };
    const off = window.studio.onArtProgress?.(update);
    void invoke<ArtProgress | null>("artGenerationProgress")
      .then(update)
      .catch(() => {});
    return () => {
      mounted = false;
      off?.();
    };
  }, [projectPath]);
  if (!progress || progress.projectPath !== projectPath || progress.status !== "running") return null;
  const percent =
    typeof progress.percent === "number" && Number.isFinite(progress.percent)
      ? Math.max(0, Math.min(100, progress.percent))
      : undefined;
  return <GenerationProgress label={progress.label} startedAt={progress.startedAt} percent={percent}
    name={compact ? "Current asset progress" : "Asset generation progress"} compact={compact}
    detail={progress.target + (percent !== undefined ? " · " + Math.round(percent) + "%" : "")}/>;
}

export function GenerationProgress({label, startedAt, name, detail, percent, compact = false}: {
  label: string; startedAt: number; name: string; detail?: string; percent?: number; compact?: boolean;
}) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const seconds = Math.max(0, Math.floor((now - startedAt) / 1000));
  const time = Math.floor(seconds / 60) + "m " + String(seconds % 60).padStart(2, "0") + "s";
  return (
    <div className={"asset-generation-progress" + (compact ? " compact" : "")}>
      <div>
        <span role="status">{label}</span>
        <time aria-label="Elapsed time">{time}</time>
      </div>
      <progress aria-label={name} value={percent} max={100} />
      {!compact && detail && <small>{detail}</small>}
    </div>
  );
}

interface ReferenceProps {
  label?: string;
  project: Project;
  imported: ArtReference[];
  chosen: string[];
  choose: (ids: string[]) => void;
  projectFiles: string[];
  chooseFiles: (files: string[]) => void;
  onImport: (records: ArtReference[]) => void;
  disabled?: boolean;
}
export function AssetReferences({
  label = "Reference images",
  project,
  imported,
  chosen,
  choose,
  projectFiles,
  chooseFiles,
  onImport,
  disabled,
}: ReferenceProps) {
  const [issue, setIssue] = useState("");
  const [picking, setPicking] = useState(false);
  async function browse() {
    setPicking(true);
    setIssue("");
    try {
      const records = await invoke<ArtReference[]>("importArtReferences");
      if (!records.length) return;
      onImport(records);
      const ids = [...new Set([...chosen, ...records.map((r) => r.id)])];
      choose(ids.slice(0, 6));
      if (ids.length > 6)
        setIssue("Choose up to six imported images for this request. Additional images are available below.");
    } catch (error) {
      setIssue(errorText(error));
    } finally {
      setPicking(false);
    }
  }
  const selected = [
    ...chosen
      .map((id) => {
        const ref = imported.find((r) => r.id === id);
        return (
          ref && {
            key: id,
            name: ref.name,
            url: ref.url,
            remove: () => choose(chosen.filter((k) => k !== id)),
          }
        );
      })
      .filter((r): r is NonNullable<typeof r> => !!r),
    ...projectFiles.map((file) => ({
      key: file,
      name: file,
      url: project.assetURLs[file],
      remove: () => chooseFiles(projectFiles.filter((k) => k !== file)),
    })),
  ];
  return (
    <fieldset className="asset-refs" disabled={disabled || picking}>
      <legend>{label}{selected.length>0 ? " ("+selected.length+")" : ""}</legend>
      {selected.length > 0 && (
        <ul>
          {selected.map((s) => (
            <li key={s.key}>
              <img src={s.url} alt="" />
              <span title={s.name}>{s.name}</span>
              <button type="button" aria-label={"Remove reference " + s.name} onClick={s.remove}>
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" data-art-action="add-reference" onClick={browse}>
        {picking ? "Importing images…" : "Add reference images…"}
      </button>
      <details>
        <summary>Choose from project</summary>
        <div className="asset-ref-options">
          {imported.map((ref) => (
            <label key={ref.id}>
              <input
                type="checkbox"
                disabled={!chosen.includes(ref.id) && chosen.length >= 6}
                checked={chosen.includes(ref.id)}
                onChange={(e) =>
                  choose(e.target.checked ? [...chosen, ref.id] : chosen.filter((id) => id !== ref.id))
                }
              />
              <img src={ref.url} alt="" />
              {ref.name}
            </label>
          ))}
          {project.assets.map((file) => (
            <label key={file}>
              <input
                type="checkbox"
                checked={projectFiles.includes(file)}
                onChange={(e) =>
                  chooseFiles(
                    e.target.checked ? [...projectFiles, file] : projectFiles.filter((f) => f !== file),
                  )
                }
              />
              <img src={project.assetURLs[file]} alt="" />
              {file}
            </label>
          ))}
        </div>
      </details>
      {issue && (
        <span role="alert" className="warning">
          {issue}
        </span>
      )}
    </fieldset>
  );
}

export function mergeReferences(old: ArtReference[], fresh: ArtReference[]) {
  return [...new Map([...old, ...fresh].map((ref) => [ref.id, ref])).values()];
}
