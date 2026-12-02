import { useEffect, useState, type ReactNode } from "react";
import { loadImage, type Level, type Project, type XY } from "./data";
import { Icon } from "./Icon";
import type { Camera, Frame, StoryRoom } from "./storyData";
import { TaskDisclosure } from "./TaskDisclosure";
import type { ViewportSelection } from "./viewportItems";
import "./scene-properties.css";

type Props = {
  doc: Level;
  storyRoom?: StoryRoom;
  selection: ViewportSelection | null;
  project: Project;
  edit: (change: (draft: Level) => void) => void;
  editStory: (change: (draft: StoryRoom) => void) => void;
  openArtwork?: (index: number) => void;
  openAnimation?: (index: number) => void;
  openDetails: (selection: ViewportSelection) => void;
};

type NumberProps = {
  label: string;
  tag?: string;
  value: number;
  set: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  nonzero?: boolean;
  integer?: boolean;
};

function NumberCell({label,tag,value,set,min,max,step=1,nonzero,integer}: NumberProps) {
  const [draft,setDraft] = useState<string | null>(null);
  return <label className="scene-property-cell">
    {tag && <span aria-hidden="true">{tag}</span>}
    <input type="number" aria-label={label} title={label} min={min} max={max} step={step}
      value={draft ?? value} data-commit-on-save="true"
      onFocus={event=>setDraft(event.currentTarget.value)}
      onChange={event=>setDraft(event.currentTarget.value)}
      onBlur={event=>{
        const next=event.currentTarget.valueAsNumber;
        setDraft(null);
        if (Number.isFinite(next) && next!==value && (!nonzero || next!==0) &&
          (!integer || Number.isInteger(next)) && (min===undefined || next>=min) && (max===undefined || next<=max)) set(next);
      }}
      onKeyDown={event=>{
        if (event.key==="Escape") {
          event.preventDefault();
          event.stopPropagation();
          event.currentTarget.value=String(value);
          event.currentTarget.blur();
        } else if (event.key==="Enter") event.currentTarget.blur();
      }}/>
  </label>;
}

function Row({label,children}: {label:string;children:ReactNode}) {
  return <div className="scene-property-row"><span>{label}</span><div className="scene-property-values">{children}</div></div>;
}

function Scalar(props: NumberProps) {
  return <Row label={props.label}><NumberCell {...props}/></Row>;
}

function Pair({label,value,set,axes=["X","Y"],names=[label+" X",label+" Y"],min,max,nonzero,step}: {
  label:string;value:XY;set:(axis:keyof XY,value:number)=>void;axes?:[string,string];names?:[string,string];
  min?:number;max?:Partial<XY>;nonzero?:boolean;step?:number;
}) {
  return <Row label={label}>{(["x","y"] as const).map((axis,index)=><NumberCell key={axis} value={value[axis]}
    min={min} max={max?.[axis]} step={step} nonzero={nonzero} label={names[index]} tag={axes[index]} set={next=>set(axis,next)}/>)}</Row>;
}

function Size({width,height,update,min,max}: {
  width:number;height:number;update:(key:"width"|"height",value:number)=>void;min:number;max?:Partial<XY>;
}) {
  return <Pair label="Size" axes={["W","H"]} names={["Width","Height"]} value={{x:width,y:height}}
    set={(axis,next)=>update(axis==="x"?"width":"height",next)} min={min} max={max}/>;
}

function Bounds({value,update,doc}: {value:Frame;update:(patch:Partial<Frame>)=>void;doc:Level}) {
  return <>
    <Pair label="Position" value={value} set={(axis,next)=>update({[axis]:next})} min={0}
      max={{x:doc.width-value.width,y:doc.height-value.height}}/>
    <Size width={value.width} height={value.height} min={.001} max={{x:doc.width-value.x,y:doc.height-value.y}}
      update={(key,next)=>update({[key]:next})}/>
  </>;
}

function EntityProperties({doc,project,edit,openArtwork,openAnimation,index}: Pick<Props,"doc"|"project"|"edit"|"openArtwork"|"openAnimation"> & {index:number}) {
  const node = doc.world2d.entities[index];
  const pose = doc.world2d.transforms[node.transform];
  const source = node.texture ?? node.rig ?? node.tileset?.texture;
  const imageURL = source ? project.assetURLs[source] : undefined;
  const [image,setImage] = useState<{url:string;size:XY}>();
  const region = node.clips?.[node.initial_clip??""]?.frames[0]?.region ?? node.region;
  useEffect(()=>{
    if (node.kind!=="sprite" || node.size || region || !imageURL) return;
    let active = true;
    void loadImage(imageURL).then(asset=>{
      if (active && asset.naturalWidth && asset.naturalHeight)
        setImage({url:imageURL,size:{x:asset.naturalWidth,y:asset.naturalHeight}});
    },()=>{});
    return ()=>{active=false;};
  },[node.kind,node.size,region,imageURL]);
  function editPose(change: (value: Level["world2d"]["transforms"][number])=>void) {
    edit(draft=>{
      const {entities,transforms}=draft.world2d, entity=entities[index];
      if (!entity || !transforms[entity.transform]) return;
      const shared=entities.some((item,i)=>i!==index && item.transform===entity.transform) ||
        transforms.some(item=>item.parent===entity.transform);
      if (shared) entity.transform=transforms.push({...transforms[entity.transform]})-1;
      change(transforms[entity.transform]);
    });
  }
  const size=node.size ?? (region ? {x:region.width,y:region.height} : image?.url===imageURL ? image?.size : undefined);
  const artworkLabel=node.kind==="tile_layer"?"Tileset":node.kind==="rig"?"Rig":"Sprite";
  const openSource=()=>node.kind==="rig"?openAnimation?.(index):openArtwork?.(index);
  return <>
    <TaskDisclosure scope={`scene.entity.${node.kind}`} name="Transform" defaultOpen>
      {pose && <>
        <Pair label={pose.parent===undefined?"Position":"Local position"} names={["Position X","Position Y"]}
          value={pose.position??{x:0,y:0}} set={(axis,next)=>editPose(value=>{value.position={x:0,y:0,...value.position,[axis]:next};})}/>
        <Scalar label="Rotation (°)" value={pose.rotation_degrees??0} set={next=>editPose(value=>{value.rotation_degrees=next;})}/>
        <Pair label="Scale" value={pose.scale??{x:1,y:1}} step={.05} nonzero
          set={(axis,next)=>editPose(value=>{value.scale={x:1,y:1,...value.scale,[axis]:next};})}/>
      </>}
      {node.kind==="sprite" && size && <Pair label="World size" axes={["W","H"]} names={["World width","World height"]}
        value={size} min={.001} step={.5} set={(axis,next)=>edit(draft=>{
          const entity=draft.world2d.entities[index];
          if(entity) entity.size={...size,...entity.size,[axis]:next};
        })}/>}
      <Scalar label="Draw order" value={node.layer??0} integer set={next=>edit(draft=>{
        const entity=draft.world2d.entities[index]; if(entity) entity.layer=next;
      })}/>
    </TaskDisclosure>
    {source && <Row label={artworkLabel}>
      <button type="button" className="scene-property-source" title={source} onClick={openSource}
        aria-label={node.kind==="rig"?"Open rig":"Open artwork"} disabled={node.kind==="rig"?!openAnimation:!openArtwork}>
        <Icon name={node.kind==="rig"?"rig":"asset"} size={13}/><span>{source.split("/").at(-1)}</span>
      </button>
    </Row>}
    {(node.kind==="sprite" || node.kind==="rig")&&openAnimation&&<Row label="Animation">
      <button type="button" className="scene-property-details" onClick={()=>openAnimation(index)}>
        <Icon name="film" size={13}/>Open animation editor
      </button>
    </Row>}
  </>;
}

function StoryProperties({doc,selection,room,edit}: {doc:Level;selection:ViewportSelection;room:StoryRoom;edit:Props["editStory"]}) {
  function change<T extends object>(find:(draft:StoryRoom)=>T|undefined,patch:Partial<T>) {
    edit(draft=>{const target=find(draft);if(target)Object.assign(target,patch);});
  }
  function position<T extends XY>(label:string,item:T,patch:(patch:Partial<XY>)=>void) {
    return <Pair label={label} value={item} min={0} max={{x:doc.width,y:doc.height}} set={(axis,next)=>patch({[axis]:next})}/>;
  }
  if(selection.kind==="camera") {
    const camera=room.camera??{mode:"follow" as const};
    const x=camera.x??0,y=camera.y??0;
    const patch=(values:Partial<Camera>)=>edit(draft=>{draft.camera={...draft.camera??{mode:"follow"},...values};});
    return <>
      <Bounds value={{x,y,width:camera.width??doc.width-x,height:camera.height??doc.height-y}} doc={doc} update={patch}/>
      <Scalar label="Zoom" min={1} step={.05} value={camera.zoom??1} set={zoom=>patch({zoom})}/>
      {camera.mode==="follow"&&<Scalar label="View height" min={.001} value={camera.viewHeight??360} set={viewHeight=>patch({viewHeight})}/>}
    </>;
  }
  if(selection.kind==="entity"||selection.kind==="object") return null;
  const {id}=selection;
  switch(selection.kind) {
    case "shot": {
      const find=(source:StoryRoom)=>source.camera?.shots?.find(item=>item.id===id),shot=find(room);
      return shot&&<>
        <Bounds value={shot} doc={doc} update={patch=>change(find,patch)}/>
        <Scalar label="Priority" value={shot.priority??0} set={priority=>change(find,{priority})}/>
        <Scalar label="Transition (s)" min={0} max={60} step={.1} value={shot.duration??0} set={duration=>change(find,{duration})}/>
      </>;
    }
    case "light": {
      const find=(source:StoryRoom)=>source.lighting?.lights?.find(item=>item.id===id),light=find(room);
      return light&&<>
        <Pair label="Position" value={light} set={(axis,next)=>change(find,{[axis]:next})}/>
        <Scalar label="Radius" min={1} value={light.radius} set={radius=>change(find,{radius})}/>
        <Scalar label="Intensity" min={0} max={1} step={.05} value={light.intensity??1} set={intensity=>change(find,{intensity})}/>
      </>;
    }
    case "interaction": {
      const find=(source:StoryRoom)=>source.interactions?.find(item=>item.id===id),interaction=find(room);
      return interaction&&<>
        {position("Position",interaction,patch=>change(find,patch))}
        <Scalar label="Radius" min={1} max={512} value={interaction.radius??40} set={radius=>change(find,{radius})}/>
      </>;
    }
    case "crossing": {
      const find=(source:StoryRoom)=>source.depth?.crossings.find(item=>item.id===id),crossing=find(room);
      return crossing&&<>
        {(["near","far"] as const).map(end=><Pair key={end} label={end==="near"?"Near end":"Far end"} value={crossing[end]}
          min={0} max={{x:doc.width,y:doc.height}} set={(axis,next)=>edit(draft=>{
            const item=find(draft);if(!item)return;
            const point={...item[end],[axis]:next}, opposite=item[end==="near"?"far":"near"];
            if (point.x!==opposite.x||point.y!==opposite.y) item[end]=point;
          })}/>)}
        <Scalar label="Radius" min={1} max={512} value={crossing.radius??40} set={radius=>change(find,{radius})}/>
        <Scalar label="Crossing time (s)" min={.05} max={10} step={.05} value={crossing.seconds??.35} set={seconds=>change(find,{seconds})}/>
      </>;
    }
    case "target": {
      const find=(source:StoryRoom)=>source.shooting?.targets?.find(item=>item.id===id),target=find(room);
      return target&&<>
        {position("Position",target,patch=>change(find,patch))}
        <Size width={target.width} height={target.height} min={1} max={{x:doc.width,y:doc.height}} update={(key,next)=>change(find,{[key]:next})}/>
        <Scalar label="Health" min={.01} max={100000} value={target.health} set={health=>change(find,{health})}/>
      </>;
    }
    case "pickup": {
      const find=(source:StoryRoom)=>source.shooting?.pickups?.find(item=>item.id===id),pickup=find(room);
      return pickup&&<>
        {position("Position",pickup,patch=>change(find,patch))}
        <Scalar label="Radius" min={1} max={512} value={pickup.radius??32} set={radius=>change(find,{radius})}/>
        <Scalar label="Amount" min={1} max={100000} integer value={pickup.amount} set={amount=>change(find,{amount})}/>
      </>;
    }
  }
}

export function SceneProperties(props:Props) {
  const {doc,storyRoom,selection,edit,editStory,openDetails}=props;
  if (!selection) return null;
  const chosen=selection;
  let fields:ReactNode;
  let detailsLabel="Scene settings";
  if (chosen.kind==="entity") {
    const entity=doc.world2d.entities[chosen.index];
    if (!entity) return null;
    detailsLabel=entity.kind==="rig"?"":entity.kind==="tile_layer"?"Edit tiles":"Edit scenery";
    fields=<EntityProperties {...props} index={chosen.index}/>;
  } else if (chosen.kind==="object") {
    const object=doc.objects.find(item=>item.id===chosen.id);
    if(!object)return null;
    detailsLabel="Edit object";
    const update=(key:"x"|"y"|"width"|"height",value:number)=>edit(draft=>{
      const item=draft.objects.find(row=>row.id===chosen.id);if(item)item[key]=value;
    });
    fields=<TaskDisclosure scope={`scene.object.${object.kind}`} name="Placement" defaultOpen>
      <Pair label="Position" value={object} set={update}/>
      {object.width!==undefined && object.height!==undefined && <Size width={object.width} height={object.height} update={update} min={.001}/>}
    </TaskDisclosure>;
  } else if (storyRoom) {
    fields=<TaskDisclosure scope={`scene.story.${chosen.kind}`} name="Properties" defaultOpen>
      <StoryProperties doc={doc} selection={chosen} room={storyRoom} edit={editStory}/>
    </TaskDisclosure>;
  }
  const key=chosen.kind+":"+("id" in chosen?chosen.id:"index" in chosen?chosen.index:doc.id);
  return <section className="scene-properties" aria-label="Selection properties" key={doc.id+":"+key}>
    {fields}
    {detailsLabel && <button type="button" className="scene-property-details" onClick={()=>openDetails(chosen)}>
      <Icon name="settings" size={13}/>{detailsLabel}
    </button>}
  </section>;
}
