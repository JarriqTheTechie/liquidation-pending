import {useEffect,useLayoutEffect,useMemo,useRef,useState} from "react";
import {Art,artFieldCommands,artPurposeLabels,type ArtPurpose} from "./Art";
import {AssetGenerationProgress} from "./ArtGeneration";
import {Icon} from "./Icon";
import {PurposeTabs,WorkflowShell,type StudioCommand,type Workflow} from "./WorkflowShell";
import {useWorkflowHistory} from "./workflowHistory";
import {revealAfterNavigation,revealControl} from "./TaskDisclosure";
import {adventureWorkflow,animationSections,fieldPurpose,gameplayCollections,initialDestination,locationLabel,playtestSections,workflowPurpose} from "./adventureWorkflows";
import {errorText,importProjectArtwork,importedArtworkMessage,invoke,loadImage,type Project} from "./data";
import {AdventureMap} from "./AdventureMap";
import {AdventureFields,findInspectorControl} from "./AdventureFields";
import {AdventureMotion,playerMotion,useAdventureMotion} from "./AdventureMotion";
import {AdventureChecks,AdventureDraft,AdventureScreens,AdventureTable} from "./AdventureViews";
import {recordRemovalBlockers, type RemovalBlocker} from "./adventureRemoval";
import type {CheckRow} from "./DraftChecks";
import {eventTitle,fieldLabel,findRecord,label,newRecord,nextId,object,optional,recordName,records,sectionTitle,str,tabIcons,titleOf,worlds,
  type AdventureSnapshot,type AdventureTab,type CityMapView,type Edit,type Location,type RecordData} from "./adventureData";
import "./adventure.css";

type PendingArtwork={file:string;name:string;width:number;height:number};
const decorativePrefabFields=new Set(["id","name","kind","art","width","height"]);

export function AdventureWorkspace({project:initial,onHome,firstPlayLabel,onFirstPlay}:{
  project:Project; onHome:()=>void; firstPlayLabel?:string; onFirstPlay:()=>void;
}) {
  const [project,setProject]=useState(initial);
  const motion=useAdventureMotion(initial);
  const base=useRef(initial.adventure!),cacheKey="studio-adventure-draft:"+project.path;
  const [data,setData]=useState(()=>{
    try{const entry=JSON.parse(localStorage.getItem(cacheKey)||"null");
      if(entry?.revision===base.current.revision&&object(entry.data))return entry.data as RecordData;
    }catch{/* A malformed local recovery does not prevent opening the saved project. */}
    return base.current.data;
  });
  const current=useRef(data);
  const [location,setLocation]=useState<Location>(()=>initialDestination(data,"World","districts"));
  const last=useRef(new Map<string,Location>()),undo=useRef<RecordData[]>([]),redo=useRef<RecordData[]>([]);
  const [busy,setBusy]=useState(""),[msg,setMessage]=useState(""),[issue,setIssue]=useState(false);
  const [ai,setAi]=useState(false),[drafting,setDrafting]=useState(false),[creatingArt,setCreatingArt]=useState(false);
  const [artSeen,setArtSeen]=useState(false),[playing,setPlaying]=useState(false);
  const [checkRequest,setCheckRequest]=useState(0);
  const [selectedClip,setSelectedClip]=useState("");
  const [readyArt,setReadyArt]=useState<{target:string;id:string}|null>(null);
  const [reviewIntent,setReviewIntent]=useState<{target:string;kind:string;revision:string;nonce:number}>();
  const [pendingArtwork,setPendingArtwork]=useState<PendingArtwork>();
  const routeVersion=useRef(0);
  const [compact,setCompact]=useState(()=>window.matchMedia("(max-width:1199px)").matches);
  useEffect(()=>{
    const media=window.matchMedia("(max-width:1199px)");
    function resize(){setCompact(media.matches);if(!media.matches)setLocation(l=>l.tab==="World"?l:{...l,panel:undefined});}
    media.addEventListener("change",resize);return ()=>media.removeEventListener("change",resize);
  },[]);
  const [cropPicker,setCropPicker]=useState(false);
  const pendingFocus=useRef("");
  const [confirm,setConfirm]=useState<"remove"|"reload"|null>(null);
  const active=useRef(false),dirty=motion.dirty||JSON.stringify(base.current.data)!==JSON.stringify(data);
  const {section,id,tab}=location,row=findRecord(data,section,id),rows=records(data,section);
  const worldActive=tab==="World";
  const worldLocation=worldActive?location:last.current.get("Build/World")??initialDestination(data,"World","districts");
  const removalBlockers=confirm==="remove"&&id?recordRemovalBlockers(data,section,id):[];
  const player=playerMotion(data,motion.assets);
  const locked=Boolean(busy||drafting||creatingArt);
  const navigationLocked=Boolean(busy||drafting);
  function message(value:string,error=false){setMessage(value);setIssue(error);}
  useEffect(()=>window.studio?.onStatus?.(s=>{
    const err=s.startsWith("Engine exited");message(s,err);if(err||s.startsWith("Playtest closed"))setPlaying(false);
  }),[]);
  function update(next:RecordData) {
    current.current=next;setData(next);
    try{if(JSON.stringify(next)===JSON.stringify(base.current.data))localStorage.removeItem(cacheKey);
      else localStorage.setItem(cacheKey,JSON.stringify({revision:base.current.revision,data:next}));
    }catch{message("Local recovery is full. Save the campaign to keep this edit.",true);}
  }
  function replace(next:RecordData){
    if(JSON.stringify(current.current)===JSON.stringify(next))return;
    undo.current.push(current.current);if(undo.current.length>50)undo.current.shift();
    redo.current=[];update(next);setIssue(false);
  }
  const edit:Edit=fn=>{const copy=structuredClone(current.current);fn(copy);replace(copy);};
  function historyStep(back:boolean){
    if(tab==="Animation"){motion.history(back);return;}
    const from=back?undo:redo,to=back?redo:undo;
    const next=from.current.pop();if(!next)return;
    to.current.push(current.current);update(next);
    if(!findRecord(next,section,id))setLocation({...location,id:str(records(next,section)[0]?.id)});
    message(back?"Edit undone.":"Edit restored.");
  }
  const workflow=adventureWorkflow(tab),purpose=workflowPurpose(tab,section),gameplay=gameplayCollections(data);
  const firstArt=str(records(data,"prefabs").find(prefab=>project.assetURLs[str(prefab.art)])?.art,project.assets[0]??"");
  const sections=tab==="World"?worlds:tab==="Screens"?["screens"]:gameplay[purpose]||[];
  const singleton=tab==="Campaign"&&object(data[section]);
  const purposeLists:Record<Workflow,string[]>={Build:["World","Screens"],Gameplay:Object.keys(gameplay).filter(k=>gameplay[k].length),
    Art:Object.values(artPurposeLabels),Animation:Object.keys(animationSections),Playtest:playtestSections};
  useEffect(()=>{
    last.current.set(workflow,location);
    last.current.set(workflow+"/"+purpose,location);
    last.current.set(tab+"/"+section,location);
  },[location,workflow,purpose,section,tab]);
  function flushInput(){
    const target=document.activeElement;
    if(target instanceof HTMLElement&&target.matches("input,textarea"))target.blur();
  }
  function resolveRecord(next:Location){
    const recordsInView=current.current[next.section];
    if(!Array.isArray(recordsInView)||!next.id||recordsInView.some(r=>object(r)&&r.id===next.id))return next;
    return {...next,id:str(records(current.current,next.section)[0]?.id),fieldGroup:undefined,entries:undefined};
  }
  function go(next:Location){
    routeVersion.current++;
    setPendingArtwork(undefined);
    flushInput();setAi(false);setConfirm(null);setCropPicker(false);
    if(next.tab==="Art")setArtSeen(true);
    setLocation(resolveRecord(next));
  }
  function destination(t:AdventureTab,s:string):Location {
    const remembered=last.current.get(t+"/"+s);
    return {...(remembered||initialDestination(current.current,t,s)),panel:undefined,
      ...(t==="World"&&tab==="World"?{map:location.map}:{}),
      ...(t==="Art"?{asset:(tab==="Art"?location.asset:last.current.get("Art")?.asset)??firstArt}:{})};
  }
  function navigate(s:string,selected:string,panel?:Location["panel"]){
    const previous=s===section?location:destination(tab,s);
    go({...previous,id:selected,entries:previous.id===selected?previous.entries:undefined,fieldGroup:previous.id===selected?previous.fieldGroup:undefined,panel:worldActive||compact?panel:undefined});
  }
  function selectCollection(s:string){go({...destination(tab,s),panel:worldActive?location.panel:undefined});}
  function switchPurpose(w:Workflow,p:string){
    const saved=last.current.get(w+"/"+p);
    if(saved){go({...saved,panel:undefined});return;}
    if(w==="Build")go(destination(p as AdventureTab,p==="World"?"districts":"screens"));
    if(w==="Gameplay")go(destination("Campaign",gameplay[p][0]));
    if(w==="Animation")go(destination("Animation",animationSections[p as keyof typeof animationSections][0]));
    if(w==="Playtest")go(destination("Playtests",p));
    if(w==="Art")go(destination("Art",p));
  }
  function showWorld(){
    if(worldActive)return;
    go(last.current.get("Build/World")??initialDestination(current.current,"World","districts"));
    requestAnimationFrame(()=>document.querySelector<HTMLElement>(".adv-world-surface .adv-maptools button")?.focus());
  }
  function switchWorkflow(w:Workflow){
    if(w==="Build"){showWorld();return;}
    if(w===workflow)return;
    const saved=last.current.get(w);
    if(saved){go({...saved,panel:undefined});return;}
    switchPurpose(w,w==="Art"?"generate":w==="Animation"?"Preview":purposeLists[w][0]);
  }
  async function save(){
    const pending=current.current;
    const assets=motion.current.current,changes=motion.changes();
    if(!changes.length&&JSON.stringify(pending)===JSON.stringify(base.current.data))return;
    const result=await invoke<AdventureSnapshot>("saveAdventure",{data:pending,revision:base.current.revision,motion:changes});
    motion.accept(assets);
    base.current=result;
    update(current.current===pending?result.data:current.current);
    message("Campaign saved.");
  }
  async function action(name:string,task:()=>Promise<void>){
    if(active.current)return;
    active.current=true;setBusy(name);setIssue(false);
    try{await task();}catch(e){message(errorText(e),true);}finally{setBusy("");active.current=false;}
  }
  function beginArtworkPlacement(file:string){
    const url=project.assetURLs[file];
    if(!url||locked)return;
    const startingRoute=routeVersion.current;
    void action("Preparing artwork",async()=>{
      const image=await loadImage(url);
      if(routeVersion.current!==startingRoute)return;
      const scale=Math.min(1,96/Math.max(image.naturalWidth,image.naturalHeight));
      const name=label(file.split("/").at(-1)!.replace(/\.(png|svg)$/i,""))||"Artwork";
      go({...worldLocation,panel:undefined,map:{...worldLocation.map,art:true,tool:"select"}});
      setPendingArtwork({file,name,width:Math.max(1,Math.round(image.naturalWidth*scale)),
        height:Math.max(1,Math.round(image.naturalHeight*scale))});
    });
  }
  function cancelArtworkPlacement(){setPendingArtwork(undefined);}
  function placeArtwork([x,y]:[number,number]){
    if(!pendingArtwork||!worldActive||locked)return;
    const {file,name,width,height}=pendingArtwork;
    if(!project.assetURLs[file]){
      cancelArtworkPlacement();
      message("That artwork is no longer available.",true);
      return;
    }
    const existing=records(current.current,"prefabs").find(item=>item.kind==="decoration"&&item.art===file&&
      item.width===width&&item.height===height&&Object.keys(item).every(key=>decorativePrefabFields.has(key)));
    const prefab=existing?str(existing.id):nextId(current.current,"prefabs",name);
    const id=nextId(current.current,"instances",name);
    edit(doc=>{
      if(!existing)doc.prefabs=[...records(doc,"prefabs"),{id:prefab,name,kind:"decoration",art:file,width,height}];
      doc.instances=[...records(doc,"instances"),{id,name,prefab,x,y,overrides:{}}];
    });
    go({...worldLocation,section:"instances",id,panel:"inspect",fieldGroup:undefined,entries:undefined});
    message("Placed "+name+".");
  }
  function changeWorldView(patch:CityMapView){
    if(patch.tool||patch.art===false)cancelArtworkPlacement();
    setLocation(l=>({...l,map:{...l.map,...patch}}));
  }
  async function play(debug=false){
    flushInput();
    await save();await invoke("play",{debug});setPlaying(true);onFirstPlay();message(debug?"Inspected playtest started.":"Game started.");
  }
  async function home(){
    if(locked)return;
    await action("Saving",async()=>{await save();onHome();});
  }
  async function stop(){await invoke("stopPlay");setPlaying(false);message("Game stopped.");}
  function closeDrawer(){
    flushInput();setLocation(l=>({...l,panel:undefined}));
    requestAnimationFrame(()=>document.getElementById("adventure-"+location.panel+"-toggle")?.focus());
  }
  const overlay=cropPicker?{label:"editor",dismiss:()=>setCropPicker(false)}:confirm?{label:"editor",dismiss:()=>setConfirm(null)}:ai?{label:"editor",dismiss:()=>setAi(false)}:
    worldActive&&pendingArtwork?{label:"artwork placement",dismiss:cancelArtworkPlacement}:
    (worldActive||compact)&&location.panel?{label:purpose,dismiss:closeDrawer}:null;
  const route={...location,label:tab==="Art"?artPurposeLabels[section as ArtPurpose]:[locationLabel(location),row&&id?titleOf(row):""].filter(Boolean).join(" / ")};
  const navigation=useWorkflowHistory(route,l=>{const v=resolveRecord(l);return JSON.stringify([v.tab,v.section,v.id,v.fieldGroup,v.asset]);},project.path,
    restored=>go({...restored,panel:restored.tab==="World"||compact?restored.panel:undefined}),overlay,s=>message(s,true),navigationLocked,locked?undefined:{label:"Projects",run:home});
  useEffect(()=>{
    function key(e:KeyboardEvent){
      const key=e.key.toLowerCase(),target=e.target as HTMLElement;
      if(e.defaultPrevented||!e.ctrlKey&&!e.metaKey||locked||ai||confirm||cropPicker||document.querySelector("[data-studio-overlay]"))return;
      if(key==="s"){
        e.preventDefault();flushInput();void action("Saving",save);
      }else if((key==="z"||key==="y")&&!target.matches("input,textarea,select")&&tab!=="Art"){
        e.preventDefault();historyStep(key==="z"&&!e.shiftKey);
      }
    }
    window.addEventListener("keydown",key,true);
    return()=>window.removeEventListener("keydown",key,true);
  });
  function append(template?:RecordData,event?:string){
    const next=newRecord(data,section,template);
    if(section==="rules"&&event){
      next.event=event;
      next.name=next.message=eventTitle(event);
    }
    if(tab==="Campaign")pendingFocus.current=fieldLabel(section,"name");
    edit(d=>{const group=d[section];if(Array.isArray(group))group.push(next);else d[section]=[next];});
    navigate(section,str(next.id),"inspect");
  }
  function drop(){
    if(!findRecord(current.current,section,id)||recordRemovalBlockers(current.current,section,id).length) return;
    edit(d=>{const value=d[section];if(Array.isArray(value))d[section]=value.filter(r=>!object(r)||r.id!==id);});
    setConfirm(null);navigate(section,str(rows.find(r=>r.id!==id)?.id));
  }
  function openRemovalBlocker(source:NonNullable<RemovalBlocker["location"]>) {
    const {section:s,id:sourceId,field,entries}=source;
    const record=findRecord(current.current,s,sourceId);
    if(!record)return;
    const t=worlds.includes(s)?"World":"Campaign";
    pendingFocus.current=fieldLabel(s,field);
    go({...destination(t,s),id:sourceId,fieldGroup:fieldPurpose(s,record,field),entries,
      panel:t==="World"||compact&&!object(current.current[s])?"inspect":undefined});
  }
  const filter=location.filter||"",search=filter.toLowerCase(),setFilter=(v:string)=>setLocation(l=>({...l,filter:v}));
  const visibleRows=rows.filter(r=>[titleOf(r),str(r.id)].join(" ").toLowerCase().includes(search));
  const editable=["World","Campaign","Screens"].includes(tab),art=tab==="Art"?location:last.current.get("Art");
  const canDraft=editable||tab==="Animation"&&section!=="Preview"&&!!player.raw.rig&&!!player.raw.controller;
  const draftLabel=tab==="Animation"?(section==="Poses & clips"?"Draft poses":"Draft transitions"):
    singleton?"Draft "+sectionTitle(section).toLowerCase():"Draft "+recordName(section);
  const togglePlay=()=>void action(playing?"Stopping":"Starting",playing?stop:()=>play());
  async function inspectDraft(snapshot=current.current,edits=motion.changes()){
    await invoke("inspectAdventure",{data:snapshot,motion:edits});
    return "Campaign validated.";
  }
  function issueDestination(detail:string) {
    const asset=project.assets.find(a=>detail.includes(a));
    if(asset)return ()=>go({...destination("Art","generate"),asset});
    const terms=new Set(detail.split(/[^\w-]+/));
    const matches=[...worlds,"screens",...Object.values(gameplay).flat()].flatMap(s=>
      records(data,s).filter(r=>!!r.id&&terms.has(str(r.id))).map(r=>({section:s,record:r})));
    if(!matches.length)for(const s of ["settings","presentation"]){
      const item=data[s];
      if(object(item)&&Object.keys(item).some(k=>terms.has(k)))matches.push({section:s,record:item});
    }
    if(matches.length===1){
      const {section:s,record}=matches[0],t=worlds.includes(s)?"World":s==="screens"?"Screens":"Campaign";
      const key=Object.keys(record).find(k=>k!=="id"&&terms.has(k));
      return ()=>{
        if(key)pendingFocus.current=fieldLabel(s,key);
        go({...destination(t,s),id:str(record.id),fieldGroup:key?fieldPurpose(s,record,key):undefined,
          panel:t==="World"||compact&&!object(data[s])?"inspect":undefined});
      };
    }
  }
  async function checkAdventure():Promise<CheckRow[]> {
    const snapshot=current.current;
    try{await inspectDraft(snapshot);}
    catch(error){const detail=errorText(error);return [{name:"Campaign and assets",passed:false,detail,open:issueDestination(detail)}];}
    const {results}=await invoke<{results:{id:string;name:string;passed:boolean;detail:string}[]}>("adventureScenarios",{data:snapshot});
    return [{name:"Campaign and assets",passed:true},...results.map(r=>({...r,open:r.passed?undefined:issueDestination(r.detail)}))];
  }
  const projectActions=[
    {id:"import-artwork",label:"Import artwork",keywords:"PNG SVG assets images",disabled:locked,run:()=>void action("Importing artwork",async()=>{
      const next=await importProjectArtwork();
      if(!next)return;
      setProject(next);
      message(importedArtworkMessage(next.imported));
    })},
    {id:"art-requests",label:"Codex asset generation",run:()=>go(destination("Art","queue"))},
    {id:"undo",label:"Undo",disabled:locked||!(tab==="Animation"?motion.canUndo:undo.current.length),run:()=>historyStep(true)},
    {id:"redo",label:"Redo",disabled:locked||!(tab==="Animation"?motion.canRedo:redo.current.length),run:()=>historyStep(false)},
    {id:"export-game",label:"Export Windows game",disabled:locked,run:()=>void action("Exporting",async()=>{
      await save();const path=await invoke<string|null>("exportProject",{});if(path)message("Game exported to "+path);})},
    {id:"export-editable",label:"Export editable project",disabled:locked,run:()=>void action("Exporting",async()=>{
      await save();const path=await invoke<string|null>("exportEditableAdventure");if(path)message("Editable project exported to "+path);})},
    {id:"reload",label:"Reload from disk",disabled:locked,run:()=>setConfirm("reload")},
  ];
  const fieldIndex=useMemo(()=>{
    const index=new Map<string,{records:RecordData[];fields:string[]}>();
    for(const s of [...worlds,"screens",...Object.values(gameplayCollections(data)).flat()]){
      const candidates=object(data[s])?[data[s] as RecordData]:records(data,s);
      const fields=candidates.length?[...new Set([...candidates.flatMap(r=>Object.keys(r)),...(optional[s]||[])])].filter(k=>k!=="id"):[];
      index.set(s,{records:candidates,fields});
    }
    return index;
  },[data]);
  useLayoutEffect(()=>{
    const label=pendingFocus.current;
    if(!label)return;
    pendingFocus.current="";
    const target=findInspectorControl(label);
    if(target){
      revealControl(target);
      if(target instanceof HTMLInputElement&&target.type==="text")target.select();
    }
  },[location]);
  const commands:StudioCommand[]=[...artFieldCommands(()=>go(destination("Art","generate"))),
    {id:"animation-simulation",label:"Controller simulation",group:"Animation · Preview",keywords:"simulate tick inputs events",
      disabled:!player.raw.rig||!player.raw.controller,run:()=>{
        go(destination("Animation","Preview"));
        revealAfterNavigation(()=>document.querySelector<HTMLElement>(".animation-playback [aria-label='Preview state']"));
      }}];
  const destinations:[AdventureTab,string[]][]=[
    ["World",worlds],["Screens",["screens"]],["Campaign",Object.values(gameplay).flat()],
    ["Animation",Object.values(animationSections).flat()],["Playtests",playtestSections],["Art",Object.keys(artPurposeLabels)]];
  for(const [t,names] of destinations){
    for(const s of names){
      const group=[adventureWorkflow(t),workflowPurpose(t,s)].join(" / ");
      commands.push({id:t+"/"+s,label:t==="Art"?artPurposeLabels[s as ArtPurpose]:sectionTitle(s),group,
        keywords:[s,t].join(" "),run:()=>go(destination(t,s))});
      const indexed=fieldIndex.get(s);
      if(!indexed)continue;
      const {records:candidates,fields}=indexed;
      for(const key of fields){
        const label=fieldLabel(s,key);
        commands.push({id:t+"/"+s+"/"+key,label:s==="holdings"&&key==="seconds"?"Release duration":label,
          group:group+" / "+sectionTitle(s),keywords:key+" "+s+" "+label,run:()=>{
            const selected=tab===t&&section===s?row:findRecord(data,s,destination(t,s).id);
            const canAdd=optional[s]?.includes(key);
            const record=selected&&(key in selected || canAdd)?selected:candidates.find(r=>key in r)??candidates[0];
            pendingFocus.current=key in record||s==="instances"&&key==="overrides"?label:"Add "+label;
            go({...destination(t,s),id:str(record.id),fieldGroup:fieldPurpose(s,record,key),panel:t==="World"||compact&&!object(data[s])?"inspect":undefined});
          }});
      }
    }
  }
  commands.unshift({id:"crop-sprite",label:"Crop sprite",group:"Art / Adjust",keywords:"raster PNG crop artwork",run:()=>{
    const current=art?.asset,asset=current&&/\.png$/i.test(current)?current:project.assets.find(s=>/\.png$/i.test(s));
    if(asset)go({...destination("Art","crop"),asset});
    else setCropPicker(true);
  }},{id:"check-draft",label:"Run checks",keywords:"validate draft test scenarios",group:"Playtest / Run",run:()=>{
    go(destination("Playtests","Run"));setCheckRequest(n=>n+1);
  }},{id:"place-world-object",label:"Place object",keywords:"Place instance prefab",group:"Build / World",run:()=>{
    const next=destination("World","instances");go({...next,map:{...next.map,tool:"place"}});
  }},{id:"append-route-point",label:"Add route point",group:"Build / World / Routes",run:()=>{
    const next=destination("World","routes");go({...next,map:{...next.map,tool:"route"}});
  }});
  if(canDraft)commands.push({id:"ai-draft",label:draftLabel,keywords:"draft with AI",group:workflow+" / "+purpose,disabled:locked,run:()=>setAi(true)});
  const inspector=row?<><div className="adv-inspector-head">{!singleton&&<small>{sectionTitle(section)}</small>}
    <h2>{row.id?titleOf(row):sectionTitle(section)}</h2></div>
    <AdventureFields key={section+"/"+id} data={data} project={project} row={row} location={location} edit={edit}
      navigate={(s,v)=>navigate(s,v,"inspect")} selectGroup={fieldGroup=>setLocation(l=>({...l,fieldGroup}))}
      selectEntry={(key,index)=>setLocation(l=>({...l,entries:{...l.entries,[key]:index}}))}
      duplicate={()=>append(row)} remove={()=>{flushInput();setConfirm("remove");}}/></>:<p className="empty">Choose a record to edit its properties.</p>;
  function panelToggle(panel:"browse"|"inspect",label:string,icon:string){
    return <button type="button" id={"adventure-"+panel+"-toggle"} title={label} aria-label={label}
      aria-expanded={location.panel===panel} aria-controls={"adventure-"+panel}
      onClick={()=>location.panel===panel?closeDrawer():setLocation(l=>({...l,panel}))}><Icon name={icon} size={15}/></button>;
  }
  const draftButton=canDraft&&<button className="adv-ai" disabled={locked} aria-label={draftLabel}
    title={draftLabel+" with AI"} onClick={()=>setAi(true)}><Icon name="sparks" size={15}/></button>;
  const recordBrowser=<aside id="adventure-browse" className="adv-browser" aria-label="Browse records">
    <div className="adv-pane-title"><Icon name={tabIcons[tab]}/><h2>{worldActive?"Catalog":tab==="Screens"?"Screens":purpose}</h2>
      {worldActive&&<button className="adv-sheet-close" title="Close catalog" aria-label="Close catalog" onClick={closeDrawer}><Icon name="close" size={15}/></button>}</div>
    {sections.length>1&&<nav aria-label={purpose+" collections"}>{sections.map(s=><button key={s} aria-current={s===section?"page":undefined}
      onClick={()=>selectCollection(s)}><span>{sectionTitle(s)}</span>{Array.isArray(data[s])&&<small>{records(data,s).length}</small>}</button>)}</nav>}
    {tab!=="Campaign"&&<div className="adv-objects"><div className="adv-objects-head"><h3>{sectionTitle(section)}</h3>
      <button title={"Add "+recordName(section)} aria-label={"Add "+recordName(section)} onClick={()=>append()}><Icon name="plus" size={15}/></button></div>
      <label className="adv-search"><Icon name="search" size={13}/><input aria-label="Filter world records" value={filter} placeholder="Filter records" onChange={e=>setFilter(e.target.value)}/></label>
      <div className="adv-object-list">{visibleRows.map(r=><button key={str(r.id)} className={r.id===id?"selected":""} aria-current={r.id===id?"true":undefined}
        onClick={()=>navigate(section,str(r.id),"inspect")}><i/>{titleOf(r)}</button>)}
        {!visibleRows.length&&<p className="empty">{filter?"No matches. Try another search.":"No "+sectionTitle(section).toLowerCase()+" yet."}</p>}
      </div></div>}
  </aside>;
  const tools=[{id:"adventure-screens",label:"Screens",run:()=>go(destination("Screens","screens"))},
    ...(["Gameplay","Art","Animation","Playtest"] as const).map(label=>({id:"adventure-"+label,label,run:()=>switchWorkflow(label)}))];
  return <main className="app adventure" data-art-profile={project.config.artProfile||"vector"}>
    <WorkflowShell workflow={workflow} projectName={project.name} onWorkflow={switchWorkflow} onProjects={()=>void home()}
      playTarget="Game" playDescription={project.name} firstPlayLabel={firstPlayLabel}
      back={{label:navigation.label,run:()=>void navigation.back()}} onSave={()=>{flushInput();void action("Saving",save);}} dirty={dirty}
      playing={playing} onPlay={togglePlay} locked={!!busy||drafting||ai||!!confirm||cropPicker} navigationLocked={navigationLocked||ai||!!confirm||cropPicker}
      projectsDisabled={locked||ai||!!confirm||cropPicker} playDisabled={locked||ai||!!confirm||cropPicker} saveDisabled={locked||ai||!!confirm||cropPicker}
      projectActions={projectActions} commands={commands} sceneActive={worldActive} sceneLabel="World" sceneTools={tools}/>
    <div className="adv-stage">
    <div className="adv-world-surface" inert={!worldActive}>
      <AdventureMap data={data} urls={project.assetURLs} location={worldLocation}
        navigate={(section,id,inspect)=>navigate(section,id,inspect||location.panel==="inspect"?"inspect":undefined)} edit={edit} notice={message}
        artworkPlacement={worldActive&&pendingArtwork?{name:pendingArtwork.name,place:placeArtwork,cancel:cancelArtworkPlacement}:undefined}
        controls={worldActive&&<div className="adv-toolset adv-panel-tools" role="group" aria-label="World panels">
          {panelToggle("browse","Browse","layers")}{panelToggle("inspect","Inspector","settings")}
          <button className="adv-artwork-button" title="Artwork" onClick={()=>go(destination("Art","queue"))}>
            <Icon name="asset" size={15}/> Artwork
          </button>
          {draftButton}
        </div>}
        changeView={changeWorldView}/>
      {worldActive&&location.panel==="browse"&&recordBrowser}
      {worldActive&&location.panel==="inspect"&&<aside id="adventure-inspect" className="adv-inspector" aria-label="Record inspector">
        <div className="adv-pane-title"><Icon name="settings" size={15}/><h2>Inspector</h2>
          <button className="adv-sheet-close" title="Close inspector" aria-label="Close inspector" onClick={closeDrawer}><Icon name="close" size={15}/></button></div>
        {inspector}
      </aside>}
    </div>
    {!worldActive&&<button className="adv-tool-backdrop" aria-label="Close Studio tool" onClick={showWorld}/>}
    <section className="adv-tool-sheet" role="dialog" aria-label={tab==="Screens"?"Screens":workflow} hidden={worldActive}>
    {!worldActive&&<div className="adv-pane-title"><Icon name={tabIcons[tab]} size={15}/><h2>{tab==="Screens"?"Screens":workflow}</h2>
      <button className="adv-sheet-close" title="Back to world" aria-label="Back to world" onClick={showWorld}><Icon name="close" size={15}/></button></div>}
    {!worldActive&&tab!=="Art"&&<div className="adv-purposebar">{tab!=="Screens"&&<PurposeTabs label={workflow+" purposes"}
      items={purposeLists[workflow]} value={purpose}
      onChange={p=>switchPurpose(workflow,p)} panelId="adventure-purpose-panel"/>}<span className="grow"/>
      {editable&&compact&&<>{(tab!=="Campaign"||sections.length>1)&&panelToggle("browse","Browse","layers")}{!singleton&&panelToggle("inspect","Inspector","settings")}</>}
      {draftButton}
    </div>}
    {!worldActive&&editable&&<div role="tabpanel" id="adventure-purpose-panel" aria-label={purpose} className={"adv-work tab-"+tab.toLowerCase()+(singleton?" singleton":"")+(location.panel?" drawer-"+location.panel:"")+
      (tab==="Campaign"&&sections.length===1?" no-browser":"")}>
      {compact&&location.panel&&<button className="adv-scrim" aria-label="Close panel" onClick={closeDrawer}/>}
      {(tab!=="Campaign"||sections.length>1)&&recordBrowser}
      {tab==="Campaign"&&!singleton&&<AdventureTable data={data} section={section} id={id} select={s=>navigate(section,s,"inspect")}
        create={event=>append(undefined,event)} search={filter} setSearch={setFilter}/>}
      {tab==="Screens"&&<AdventureScreens data={data} id={id} select={s=>navigate("screens",s)} edit={edit}
        sample={location.sample||"Day 3"} setSample={sample=>setLocation(l=>({...l,sample}))}/>}
      <aside id="adventure-inspect" className="adv-inspector" aria-label="Record inspector">{inspector}</aside>
    </div>}
    {artSeen&&<div className="adv-art" hidden={tab!=="Art"}><Art project={project} asset={art?.asset??firstArt}
      active={tab==="Art"} onQueueRequests={artRequests=>setProject(previous=>({...previous,artRequests}))}
      onPlaceAsset={beginArtworkPlacement} placementLabel="Place in world"
      onAsset={asset=>{if(tab==="Art")setLocation(l=>({...l,asset}));}} onSnapshot={setProject}
      notice={message} busy={locked} ownBusy={creatingArt} onBusy={setCreatingArt} tab={(art?.section||"generate") as ArtPurpose}
      intent={reviewIntent} onDraftReady={(target,id)=>setReadyArt({target,id})}
      onDraftUsed={v=>setReadyArt(previous=>previous?.id===v?null:previous)}
      beforeDelete={save}
      openArtworkUse={use=>{
        if(use.kind==="rig"){go(destination("Animation","Poses & clips"));return;}
        const collection=use.collection;
        if (!collection) return;
        const targetTab:AdventureTab=(worlds as string[]).includes(collection)?"World":collection==="screens"?"Screens":"Campaign";
        const target=use.id??str(records(current.current,collection)[0]?.id);
        const record=findRecord(current.current,collection,target);
        go({...destination(targetTab,collection),id:target,panel:targetTab==="World"||compact?"inspect":undefined,
          fieldGroup:record&&use.field?fieldPurpose(collection,record,use.field):undefined});
      }}
      onTab={section=>go({...location,tab:"Art",section})}/></div>}
    {tab==="Animation"&&<AdventureMotion project={project} data={data} motion={motion} section={section} select={s=>go(destination("Animation",s))}
      onSetup={()=>go({...destination("Campaign","presentation"),fieldGroup:"Characters"})}
      selectedClip={selectedClip||undefined} onClip={setSelectedClip}
      art={asset=>go({...destination("Art","generate"),asset})}/>}
    <div className="adv-checks-host" role="tabpanel" aria-label={section} id={tab==="Playtests"?"adventure-purpose-panel":undefined} hidden={tab!=="Playtests"}><AdventureChecks active={tab==="Playtests"} section={section}
      data={data} projectName={project.name} playing={playing} playDisabled={locked||ai||!!confirm||cropPicker}
      play={debug=>action("Starting",()=>play(debug))}
      check={checkAdventure} checkRequest={checkRequest} checkRevision={tab==="Playtests"&&section==="Run"?JSON.stringify([data,motion.assets]):""}
      linkIssue={issueDestination} inspectIssues={inspectDraft}/></div>
    </section>
    </div>
    {cropPicker&&<div className="adv-overlay" onClick={e=>{if(e.target===e.currentTarget&&!busy)setCropPicker(false);}}><section className="adv-confirm" role="dialog" aria-modal="true" aria-label="Choose a sprite to crop">
      <h2>Choose a sprite to crop</h2><p>Import a PNG to crop it in Art / Adjust.</p>
      <div><button disabled={!!busy} onClick={()=>setCropPicker(false)}>Cancel</button><button className="primary" disabled={!!busy} onClick={()=>void action("Importing artwork",async()=>{
        const next=await invoke<Project|null>("importAsset",{});if(!next)return;
        setProject(next);const name=next.assets.find(s=>/\.png$/i.test(s)&&!project.assets.includes(s))||next.assets.find(s=>/\.png$/i.test(s));
        if(name)go({...destination("Art","crop"),asset:name});else message("Choose a PNG sprite to crop.",true);
      })}>Import PNG</button></div></section></div>}
    {ai&&<div className="adv-overlay" onClick={e=>{if(e.target===e.currentTarget&&!drafting)setAi(false);}}><AdventureDraft data={tab==="Animation"?player.document:data} section={section} id={id}
      actor={tab==="Animation"?{campaign:data,slot:section==="Poses & clips"?"rig":"controller"}:undefined}
      required={project.config.assetGeneration} apply={tab==="Animation"?d=>motion.edit(a=>{
        const revised=d as unknown as typeof player.raw;
        a.rigs[player.file]=revised.rig;a.controllers[player.controller]=revised.controller;
      }):replace} close={()=>setAi(false)} activity={setDrafting}/></div>}
    {confirm&&<div className="adv-overlay" onClick={e=>{if(e.target===e.currentTarget)setConfirm(null);}}><section className="adv-confirm" role="dialog" aria-modal="true" aria-labelledby="adventure-confirm-title">
      <h2 id="adventure-confirm-title">{confirm==="remove"?"Remove "+(row?titleOf(row):"record")+"?":"Reopen the saved campaign?"}</h2>
      <p>{confirm==="remove"?removalBlockers.length?"Resolve these references before removing the record.":"Undo restores this record.":"This replaces the current draft with the version on disk."}</p>
      {removalBlockers.length>0&&<ul>{removalBlockers.map(({description,location},index)=><li key={index}>
        {location?<button onClick={()=>openRemovalBlocker(location)}>{description}</button>:description}
      </li>)}</ul>}
      <div><button onClick={()=>setConfirm(null)}>Cancel</button><button className="primary" disabled={removalBlockers.length>0} onClick={()=>{
        if(confirm==="remove"){drop();return;}
        setConfirm(null);void action("Reopening",async()=>{const fresh=await invoke<Project>("openProject",{path:project.path});
          base.current=fresh.adventure!;setProject(fresh);motion.reset(fresh);undo.current=[];redo.current=[];update(base.current.data);message("Campaign reopened.");});
      }}>{confirm==="remove"?"Remove record":"Reload campaign"}</button></div>
    </section></div>}
    <footer className={"statusbar adv-status "+(issue?"warning":"")} role="status" hidden={!busy&&!msg&&!creatingArt&&!readyArt}><span className="adv-status-light"/><span>{busy?busy+"…":msg}</span>
      {creatingArt&&<AssetGenerationProgress projectPath={project.path} compact/>}
      {readyArt&&!creatingArt&&<button onClick={()=>{
        go({...destination("Art","history"),asset:readyArt.target});
        setReviewIntent({target:readyArt.target,kind:"sprite",revision:readyArt.id,nonce:Date.now()});
        setReadyArt(null);
      }}>Review draft</button>}</footer>
  </main>;
}
