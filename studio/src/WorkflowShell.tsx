import {useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode} from "react";
import {createPortal, flushSync} from "react-dom";
import {Icon, Mark} from "./Icon";
import {WindowMenu} from "./WindowMenu";
import {useAppearance} from "./Appearance";
import {useControllerSettings} from "./ControllerSettings";
import {taskCommands} from "./TaskDisclosure";
import "./workflows.css";

export const workflows = ["Build", "Gameplay", "Art", "Animation", "Playtest"] as const;
export type Workflow = typeof workflows[number];
const icons: Record<Workflow, string> = {Build:"map", Gameplay:"rules", Art:"art", Animation:"film", Playtest:"play"};
const purposes: Record<Workflow, string> = {
  Build: "Lay out rooms and place objects",
  Gameplay: "Define rules and game behavior",
  Art: "Create, import, and adjust artwork",
  Animation: "Animate characters and objects",
  Playtest: "Play your game and check for issues",
};
type Action = {id: string; label: string; run: () => void; disabled?: boolean};
export type StudioCommand = Action & {group: string; keywords?: string};
export type WorkflowCommand = StudioCommand;

/** Use the arrows to switch between purposes without tabbing through every label. */
export function PurposeTabs<T extends string>({label, items, value, onChange, getLabel, panelId, children}: {
  label: string; items: readonly T[]; value: T; onChange: (value:T) => void;
  getLabel?: (value:T) => string; panelId?: string; children?: ReactNode;
}) {
  const id = useId();
  const panel = panelId ?? (children != null ? id+"-panel" : undefined);
  function key(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next: number;
    switch (event.key) {
      case "ArrowRight": next = (index+1)%items.length; break;
      case "ArrowLeft": next = (index+items.length-1)%items.length; break;
      case "Home": next = 0; break;
      case "End": next = items.length-1; break;
      default: return;
    }
    event.preventDefault();
    document.getElementById(id+"-"+next)?.focus();
    onChange(items[next]);
  }
  return <>
    <div className="wf-purpose-tabs" role="tablist" aria-label={label}>
      {items.map((item,index)=><button key={item} type="button" id={id+"-"+index} role="tab"
        aria-selected={item===value} tabIndex={item===value?0:-1} aria-controls={panel}
        onKeyDown={event=>key(event,index)} onClick={()=>onChange(item)}>{getLabel?.(item) ?? item}</button>)}
    </div>
    {children != null && <div role="tabpanel" className="wf-purpose-panel" id={panel}
      aria-labelledby={id+"-"+items.indexOf(value)}>{children}</div>}
  </>;
}

function menuKeys(event: KeyboardEvent<HTMLDivElement>) {
  const buttons = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
  if (!buttons.length) return;
  const i = buttons.indexOf(document.activeElement as HTMLButtonElement);
  let next: number;
  switch (event.key) {
    case "ArrowDown": next = (i+1)%buttons.length; break;
    case "ArrowUp": next = (i+buttons.length-1)%buttons.length; break;
    case "Home": next = 0; break;
    case "End": next = buttons.length-1; break;
    default: return;
  }
  event.preventDefault();
  buttons[next].focus();
}

function search(commands: StudioCommand[], query: string) {
  const phrase = query.toLowerCase().trim();
  const words = phrase.split(/\s+/);
  if (!phrase) return commands;
  return commands.map(command => {
    const label = command.label.toLowerCase();
    const terms = [label, command.keywords, command.group].join(" ").toLowerCase();
    const score = !words.every(word=>terms.includes(word)) ? 0
      : label === phrase ? 5 : label.startsWith(phrase) ? 4 : label.includes(phrase) ? 3
      : words.every(word=>label.includes(word)) ? 2 : 1;
    return {command, score};
  }).filter(item=>item.score>0).sort((a,b)=>b.score-a.score).map(item=>item.command);
}

function CommandFinder({commands, workflow, dismiss, choose}: {
  commands: StudioCommand[]; workflow: Workflow; dismiss: () => void; choose: (action:Action) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const available = commands.filter(item=>!item.disabled);
  const results = query.trim() ? search(available, query) : [
    ...available.filter(c=>c.group==="Workflows" && c.label!==workflow),
    ...available.filter(c=>c.group==="Project" || c.id==="shell-play"),
  ];
  const active = Math.min(index, results.length-1);
  const id = useId();
  useLayoutEffect(()=>{
    const element = dialog.current!;
    element.showModal();
    input.current?.focus();
    return ()=>element.close();
  },[]);
  useEffect(()=>{document.getElementById(id+"-"+active)?.scrollIntoView({block:"nearest"});},[active,id,query]);
  return createPortal(<dialog ref={dialog} data-studio-overlay="finder" aria-label="Command finder" className="wf-finder"
    onCancel={e=>{e.preventDefault();dismiss();}}
    onClick={e=>{if(e.target===dialog.current) {
      const bounds=e.currentTarget.getBoundingClientRect();
      if(e.clientX < bounds.left || e.clientX > bounds.right || e.clientY < bounds.top || e.clientY > bounds.bottom) dismiss();
    }}}>
    <div className="wf-search-input"><Icon name="search" size={19}/>
      <input ref={input} type="text" role="combobox" aria-label="Find a command" placeholder="Find a tool, field, or action…"
        aria-controls={id} aria-autocomplete="list" aria-expanded="true"
        aria-activedescendant={active>=0?id+"-"+active:undefined} value={query}
        onChange={e=>{setQuery(e.target.value);setIndex(0);}}
        onKeyDown={e=>{
          if (!results.length) return;
          if(e.key==="ArrowDown" || e.key==="ArrowUp") {
            e.preventDefault();
            setIndex((active + (e.key==="ArrowDown"?1:-1) + results.length)%results.length);
          } else if(e.key==="Enter" && !e.nativeEvent.isComposing) {
            e.preventDefault();choose(results[active]);
          }
        }}/>
      <button aria-label="Close command finder" onClick={dismiss}><Icon name="close"/></button>
    </div>
    <div id={id} role="listbox" aria-label="Matching commands" className="wf-results">
      {results.map((c,i)=><div role="option" id={id+"-"+i} key={c.id} aria-selected={i===active}
        onMouseDown={e=>e.preventDefault()} onClick={()=>choose(c)}>
        <span>{c.label}</span><small>{c.group==="Workflows" ? purposes[c.label as Workflow] : c.group}</small>
      </div>)}
    </div>
    {!results.length && <p role="status">No matching commands</p>}
  </dialog>,document.body);
}

interface HeaderProps {
  workflow: Workflow; projectName: string; onWorkflow: (name:Workflow)=>void; onProjects: ()=>void;
  back: {label: string; run: ()=>void}; onSave: ()=>void; dirty: boolean; playing: boolean; onPlay: ()=>void;
  playTarget?: string; playDescription?: string; firstPlayLabel?: string;
  locked?: boolean; navigationLocked?: boolean; saveDisabled?: boolean; playDisabled?: boolean; projectsDisabled?: boolean;
  projectActions: Action[]; commands: StudioCommand[];
}
export function WorkflowShell(props: HeaderProps) {
  const appearance = useAppearance();
  const controllers = useControllerSettings();
  const {workflow, onWorkflow, projectName, back, projectActions, commands, playing, dirty} = props;
  const playLabel = props.firstPlayLabel ?? "Play " + (props.playTarget ?? "game").toLowerCase();
  const [open, setOpen] = useState<"project"|"workflow"|"finder"|null>(null);
  const [localCommands, setLocalCommands] = useState<StudioCommand[]>([]);
  const header = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLElement|null>(null);
  const listId = useId();
  function close(restore=true) {
    flushSync(()=>setOpen(null));
    if(restore && trigger.current?.isConnected) trigger.current.focus({preventScroll:true});
  }
  function toggle(kind: NonNullable<typeof open>, button: HTMLElement | null) {
    if (open===kind) { close(); return; }
    if (kind==="finder" && header.current?.parentElement)
      setLocalCommands(taskCommands(header.current.parentElement, workflow));
    trigger.current=button;
    setOpen(kind);
  }
  function choose(action: Action) {
    if (action.disabled) return;
    close();
    action.run();
  }
  useLayoutEffect(()=>{
    if(open==="project" || open==="workflow") {
      const menu=header.current?.querySelector('[role="menu"]');
      (menu?.querySelector<HTMLElement>('[aria-current="page"]') ?? menu?.querySelector<HTMLElement>("button:not(:disabled)"))?.focus();
    }
  },[open]);
  const disabledNav=props.navigationLocked ?? !!props.locked;
  useEffect(()=>{
    function key(e: globalThis.KeyboardEvent) {
      if(e.repeat || e.isComposing) return;
      if(open && (e.key==="Escape" || (e.altKey && e.key==="ArrowLeft") || e.key==="BrowserBack")) {
        e.preventDefault();e.stopImmediatePropagation();close();return;
      }
      if((e.ctrlKey||e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase()==="k") {
        if(props.locked || Array.from(document.querySelectorAll<HTMLElement>('[role="dialog"],dialog[open]'))
          .some(el=>el.getClientRects().length && !el.matches(".wf-finder"))) return;
        e.preventDefault();e.stopImmediatePropagation();
        if(open==="finder") close();
        else toggle("finder",open ? trigger.current : document.activeElement as HTMLElement|null);
      }
    }
    function outside(e: PointerEvent|FocusEvent) {
      if(open==="project" || open==="workflow") {
        const node=e.target as HTMLElement;
        if(!node.closest(".wf-menu-anchor")) close(false);
      }
    }
    function dismiss() { if(open) close(); }
    window.addEventListener("keydown",key,true);
    window.addEventListener("studio-dismiss-overlay",dismiss);
    document.addEventListener("pointerdown",outside);
    document.addEventListener("focusin",outside);
    return ()=>{
      window.removeEventListener("keydown",key,true);
      window.removeEventListener("studio-dismiss-overlay",dismiss);
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("focusin",outside);
    };
  },[open,props.locked,workflow]);
  const workflowActions = workflows.map(w=>({id:"workflow-"+w,label:w,group:"Workflows",keywords:purposes[w],run:()=>onWorkflow(w),disabled:disabledNav}));
  const projects = {id:"shell-projects",label:"Project browser",run:props.onProjects,disabled:props.projectsDisabled??props.locked};
  const actions = [projects,...projectActions,
    {id:"studio-controllers",label:"Controllers",keywords:"settings gamepad detect test xbox playstation nintendo glyphs player assignment",run:controllers},
    {id:"studio-appearance",label:"Appearance",keywords:"settings preferences light dark mode theme system colors",run:appearance}];
  const findCommands: StudioCommand[] = [
    ...workflowActions,...commands,...localCommands.filter(local=>!commands.some(c=>
      !c.disabled && c.label===local.label && c.group.startsWith(workflow))),...actions.map(a=>({...a,group:"Project"})),
    {id:"shell-save",label:"Save project",group:"Project",run:props.onSave,disabled:props.saveDisabled??props.locked},
    {id:"shell-play",label:playing?"Stop playtest":playLabel,group:"Playtest",
      keywords:props.playDescription,run:props.onPlay,disabled:props.playDisabled??props.locked},
  ];
  function menu(items: Action[], name: string) {
    return <div id={listId} className="wf-menu" role="menu" aria-label={name} data-studio-overlay="menu" onKeyDown={menuKeys}>
      {items.map(a=><button type="button" role="menuitem" key={a.id} disabled={a.disabled}
        className={open==="workflow"?"wf-workflow-choice":undefined} aria-label={a.label}
        aria-description={open==="workflow"?purposes[a.label as Workflow]:undefined}
        aria-current={open==="workflow" && a.label===workflow?"page":undefined} onClick={()=>choose(a)}>
        {a.label}{open==="workflow" && <small>{purposes[a.label as Workflow]}</small>}
      </button>)}
    </div>;
  }
  return <header ref={header} className="appbar workflow-shell">
    <button className="wf-home" aria-label="Project browser" title="Project browser" onClick={props.onProjects}
      disabled={projects.disabled}><Mark/></button>
    <button className="wf-back" disabled={!back.label} aria-label={back.label?"Back to "+back.label:"Back"}
      title={back.label?"Back to "+back.label+" (Alt+Left)":"Back"} onClick={back.run}><Icon name="left"/><span>Back</span></button>
    <div className="wf-menu-anchor wf-project">
      <button className="wf-project-name" aria-label="Project" aria-haspopup="menu" aria-expanded={open==="project"} disabled={props.locked}
        aria-controls={open==="project"?listId:undefined} title={projectName+" · Project menu"}
        onClick={e=>toggle("project",e.currentTarget)}><span>{projectName}</span><Icon name="chev" size={13}/></button>
      {open==="project" && menu(actions,"Project actions")}
    </div>
    <nav className="wf-wide-nav" aria-label="Studio workflows">
      {workflows.map(w=><button key={w} aria-current={w===workflow?"page":undefined} disabled={disabledNav} title={purposes[w]}
        onClick={()=>onWorkflow(w)}><Icon name={icons[w]} size={15}/>{w}</button>)}
    </nav>
    <div className="wf-menu-anchor wf-switch">
      <button aria-label="Workflow" title="Choose workflow" aria-haspopup="menu" aria-expanded={open==="workflow"}
        aria-controls={open==="workflow"?listId:undefined} disabled={disabledNav} onClick={e=>toggle("workflow",e.currentTarget)}>
        <Icon name={icons[workflow]}/>{workflow}<Icon name="chev" size={12}/>
      </button>
      {open==="workflow" && menu(workflowActions,"Studio workflows")}
    </div>
    <span className="grow wf-drag"/>
    <button className="wf-find" aria-label="Find command" title="Find a command (Ctrl+K)" disabled={props.locked}
      onClick={e=>toggle("finder",e.currentTarget)}><Icon name="search"/><span>Find</span><kbd>Ctrl K</kbd></button>
    <button className="wf-save" aria-label="Save project" title={dirty?"Save changes (Ctrl+S)":"Save project (Ctrl+S)"}
      disabled={props.saveDisabled??props.locked} onClick={props.onSave}><Icon name="save" size={15}/>Save{dirty && <i aria-label="Unsaved changes"/>}</button>
    <button className="primary wf-play" aria-label={playing?"Stop":"Play"} disabled={props.playDisabled??props.locked}
      aria-description={playing?"Stop the running playtest":props.playDescription}
      title={playing?"Stop playtest":[playLabel, props.playDescription].filter(Boolean).join(" · ")}
      onClick={props.onPlay}><Icon name={playing?"stop":"play"} size={15}/>{playing?"Stop":playLabel}</button>
    <WindowMenu/>
    {open==="finder" && <CommandFinder commands={findCommands} workflow={workflow} choose={choose} dismiss={()=>close()}/>}
  </header>;
}
