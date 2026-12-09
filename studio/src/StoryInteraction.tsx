import {transform, uid, type Level, type Node2D} from "./data";
import {displayId} from "./ruleData";
import {sceneIds} from "./scenePaths";
import {TaskDisclosure} from "./TaskDisclosure";
import {newConversation, type Interaction, type Story} from "./storyData";

export function StoryInteraction({story,doc,actor,markerId,change,openConversation,openSequence}:{
  story:Story; doc:Level; actor?:Node2D; markerId?:string; change:(edit:(draft:Story)=>void)=>void;
  openConversation:(id:string)=>void; openSequence:(id:string)=>void;
}) {
  const matches=story.rooms[doc.id]?.interactions?.filter(row=>markerId ? row.id===markerId : row.target===actor?.name)??[];
  const conversations=Object.keys(story.conversations), sequences=Object.keys(story.sequences);
  function bind(item:Interaction|undefined, kind:"conversation"|"sequence", id?:string) {
    const create=!id;
    const name=id??uid(kind,kind==="conversation"?conversations:sequences);
    change(draft=>{
      if (create && kind==="conversation") draft.conversations[name]=newConversation(actor?.displayName || displayId(actor?.name??item?.target??"Narrator"));
      if (create && kind==="sequence") draft.sequences[name]=[{kind:"wait",seconds:0.5}];
      const room=draft.rooms[doc.id]??={};
      const list=room.interactions??=[];
      let marker=list.find(row=>row.id===item?.id);
      if (!marker && actor?.name) {
        const point=transform(doc,actor.transform);
        marker={id:uid("talk",sceneIds(doc,room)),target:actor.name,label:"Talk to "+(actor.displayName||displayId(actor.name)),
          x:Math.max(0,Math.min(doc.width,point.e)),y:Math.max(0,Math.min(doc.height,point.f)),radius:40};
        list.push(marker);
        const path=room.depth?.objects?.[actor.name];
        if(path && room.depth)(room.depth.interactions??={})[marker.id]=path;
      }
      if (marker) {
        delete marker.conversation;
        delete marker.sequence;
        marker[kind]=name;
      }
    });
    if(create)(kind==="conversation"?openConversation:openSequence)(name);
  }
  return <TaskDisclosure scope="scene.inspector.interaction" name="Dialogue & sequences" defaultOpen={!!markerId||!!matches.length}>
    {(matches.length?matches:[undefined]).map(item=><div key={item?.id??"new"} className="story-action-row">
      <label className="field">{matches.length>1 ? item?.label||item?.id : "On interaction"}<select aria-label="On interaction"
        value={item?.sequence?"sequence/"+item.sequence:item?.conversation?"conversation/"+item.conversation:""}
        onChange={event=>{const [kind,id]=event.target.value.split("/");bind(item,kind==="sequence"?"sequence":"conversation",id);}}>
        <option value="" disabled>Choose what happens</option>
        <optgroup label="Conversations">{conversations.map(id=><option value={"conversation/"+id} key={id}>{displayId(id)}</option>)}</optgroup>
        <optgroup label="Sequences">{sequences.map(id=><option value={"sequence/"+id} key={id}>{displayId(id)}</option>)}</optgroup>
      </select></label>
      {item?.conversation && <button onClick={()=>openConversation(item.conversation!)}>Edit conversation</button>}
      {item?.sequence && <button onClick={()=>openSequence(item.sequence!)}>Edit sequence</button>}
      <button onClick={()=>bind(item,"conversation")}>New conversation</button>
      <button onClick={()=>bind(item,"sequence")}>New sequence</button>
    </div>)}
  </TaskDisclosure>;
}
