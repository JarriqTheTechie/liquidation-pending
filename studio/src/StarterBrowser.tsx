import { useState, type CSSProperties } from "react";
import { Icon } from "./Icon";
import { ProfileField } from "./ArtProfile";
import { TaskDisclosure } from "./TaskDisclosure";
import type { ArtProfile, Starter } from "./data";

const bellhop = new URL("./assets/starter.png", import.meta.url).href;
const depot = new URL("./assets/depot.png", import.meta.url).href;
const sideview = new URL("./assets/covers/sideview.webp", import.meta.url).href;
const exampleCovers = {
  bellhop,
  depot,
  sideview,
  "liquidation-pending": new URL("./assets/covers/liquidation-pending.webp", import.meta.url).href,
  lumenwake: new URL("./assets/covers/lumenwake.webp", import.meta.url).href,
  "lumenwake-orbital-deco": new URL("./assets/covers/lumenwake-orbital-deco.webp", import.meta.url).href,
};
const covers: Record<string, string> = exampleCovers;

export type StarterMode = "blank" | "example";

export type BrowserProject = { name: string; path: string; coverURL?: string; example?: keyof typeof exampleCovers; profile?: string };

function ProjectCover({ title, identity, custom, example }: {
  title: string; identity: string; custom?: string; example?: string;
}) {
  const [failed, setFailed] = useState<readonly string[]>([]);
  const url = custom && !failed.includes(custom) ? custom : example && !failed.includes(example) ? example : undefined;
  if (url) return <div className="project-cover" data-cover-kind={url === custom ? "custom" : "example"}>
    <img key={url} src={url} alt="" draggable={false}
      onError={() => setFailed(previous => previous.includes(url) ? previous : [...previous, url])}/>
  </div>;

  // Give projects without artwork a recognizable cover in the same space as a game image.
  const words = title.trim().split(/\s+/);
  const initials = (words.length > 1 ? [...words[0]][0] + [...words[words.length - 1]][0] : [...words[0]].slice(0, 2).join("")).toUpperCase();
  let hue = 0;
  for (const letter of identity) hue = (hue * 31 + letter.codePointAt(0)!) % 360;
  return <div className="project-cover title-cover" data-cover-kind="title" aria-hidden="true"
    style={{"--cover-hue": hue} as CSSProperties}><span>{initials || "·"}</span></div>;
}

function shortFolder(path: string) {
  if (path.length <= 46) return path;
  const parts = path.split(/[\\/]/).filter(Boolean);
  const separator = path.includes("\\") ? "\\" : "/";
  return parts.length > 2 ? "…" + separator + parts.slice(-2).join(separator) : path;
}

export function ProjectLibrary({ recent, showcases, starter, create, open }: {
  recent: BrowserProject[] | null;
  showcases: BrowserProject[];
  starter?: Starter;
  create: () => void;
  open: (path: string) => void;
}) {
  const [inspected, setInspected] = useState("");
  if (!recent) return <p className="quiet">Loading projects…</p>;
  const preview = recent.length ? recent.find(p => p.path === inspected) ?? showcases.find(p => p.path === inspected) ?? recent[0] : undefined;
  const title = preview?.name ?? starter?.label ?? "Bellhop on the Breeze";
  const bundled = preview ? preview.example && exampleCovers[preview.example] : covers[starter?.coverKey ?? "bellhop"];

  function projectRow(project: BrowserProject) {
    function inspect() { if (preview) setInspected(project.path); }
    return <button key={project.path} className="project-row" title={project.path}
      data-previewed={preview?.path === project.path || undefined} aria-description={project.path}
      onPointerEnter={inspect} onFocus={inspect} onClick={() => open(project.path)}>
      <span><strong>{project.name}</strong><small>{project.profile ? project.profile + " · " : ""}{shortFolder(project.path)}</small></span>
      <Icon name="arrow" size={17} />
    </button>;
  }

  return <div className={"project-library" + (preview ? "" : " first-library")}>
    <div className="library-index">
      {recent.length ? <section aria-labelledby="recent-heading">
        <h2 className="library-list-title" id="recent-heading">Recent projects</h2>
        {recent.slice(0, 4).map(projectRow)}
        {recent.length > 4 && <TaskDisclosure scope="projects.library" name="More recent projects" summary={recent.length - 4}>
          {recent.slice(4).map(projectRow)}
        </TaskDisclosure>}
      </section> : <section className="first-project" aria-labelledby="first-project-heading">
        <h2 id="first-project-heading">Create your first game</h2>
        <p>Start with Bellhop on the Breeze, a platformer with two rooms you can play and edit.</p>
        <button className="primary" onClick={create}>Create a platformer <Icon name="arrow" size={16} /></button>
      </section>}
      {showcases.length > 0 && <TaskDisclosure scope="projects.library" name="Example projects" summary={showcases.length}>
        {showcases.map(projectRow)}
      </TaskDisclosure>}
    </div>
    <figure className="library-preview" aria-label="Project preview">
      <ProjectCover title={title} identity={preview?.path ?? "bellhop"} custom={preview?.coverURL} example={bundled} />
      <figcaption>
        <strong className="preview-title">{title}</strong>
        {preview?.profile && <span className="preview-profile">{preview.profile}</span>}
        <span className="preview-path" title={preview?.path}>{preview?.path ?? starter?.category ?? "Platformer"}</span>
      </figcaption>
    </figure>
  </div>;
}

export function StarterOptions({ scope, starters, starter, setStarter, artProfile, setArtProfile }: {
  scope: string; starters: Starter[]; starter: Starter["id"]; setStarter: (id: Starter["id"]) => void;
  artProfile: ArtProfile; setArtProfile: (profile: ArtProfile) => void;
}) {
  const label = starters.find(option => option.id === starter)?.label ?? starter;
  return <TaskDisclosure scope={scope} name="Starter and art style" summary={label + " · " + artProfile.replaceAll("-", " ")} className="project-options">
    <label className="field">Starter
      <select aria-label="Starter" value={starter} onChange={e => setStarter(e.target.value as Starter["id"])}>
        {starters.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
      </select>
    </label>
    <ProfileField value={artProfile} change={setArtProfile} />
  </TaskDisclosure>;
}

export function StarterBrowser({
  starters,
  choose,
  idea,
}: {
  starters: Starter[];
  choose: (id: Starter["id"], mode: StarterMode) => void;
  idea: () => void;
}) {
  return (
    <div className="starter-shelf">
      {starters.map((card) => {
        const examples = card.fighterRules?.map(variant => `${variant.exampleName} (${variant.label})`).join(" or ")
          ?? (card.exampleName !== card.label ? card.exampleName : "");
        return (
          <article className="starter-tile" key={card.id}>
            <ProjectCover title={card.label} identity={card.id} example={card.coverKey ? covers[card.coverKey] : undefined} />
            <div className="starter-caption">
              <span className="starter-genre">{card.category}</span>
              <h2>{card.label}</h2>
              <p>{card.description}{examples && <small className="starter-examples">{examples}</small>}</p>
              <div className="starter-actions">
                {card.modes.includes("example")&&<button className="starter-create" onClick={() => choose(card.id, "example")}>
                  {card.createLabel}{" "}
                  <Icon name="arrow" size={14} />
                </button>}
                <button className="starter-blank" aria-label={`Blank ${card.category.toLowerCase()} project`}
                  onClick={() => choose(card.id, "blank")} disabled={!card.modes.includes("blank")}>Blank project</button>
              </div>
            </div>
          </article>
        );
      })}
      {starters.some(starter=>starter.idea) && <button className="browser-idea" aria-label="Create from idea" onClick={idea}>
        <span className="idea-glyph">
          <Icon name="sparks" size={23} />
        </span>
        <span>
          <b>Create from idea</b>
          <small>Describe your game and review a playable first draft.</small>
        </span>
        <Icon name="arrow" />
      </button>}
    </div>
  );
}
