import { useRef, useState } from "react";
import { clone, errorText, invoke, uid } from "./data";
import { CheckField, ChoiceField } from "./StoryRoom";
import { revealAfterNavigation } from "./TaskDisclosure";
import {interactionUses, RemoveStoryRecord, sequenceUses} from "./StoryRemoval";
import { textAt, type Conversation, type Story, type StoryDraft, type StoryNode, type TextField } from "./storyData";

const blankLine = ():StoryNode => ({speaker:"Narrator",text:"A new line."});
const fieldKey = (field:TextField) => JSON.stringify([field.node,field.choice]);
function nearbyLines(conversation:Conversation, fields:TextField[]) {
  const selectedNodes = new Set(fields.map(field=>field.node));
  const adjacent = new Set<string>();
  for (const [id,node] of Object.entries(conversation.nodes)) {
    const next=[node.next,...(node.choices??[]).map(choice=>choice.next)].filter((link):link is string=>typeof link==="string");
    if (selectedNodes.has(id)) next.forEach(link=>adjacent.add(link));
    if (next.some(link=>selectedNodes.has(link))) adjacent.add(id);
  }
  return [...adjacent].filter(id=>!selectedNodes.has(id)&&conversation.nodes[id]).slice(0,8)
    .map(id=>({speaker:conversation.nodes[id].speaker,text:conversation.nodes[id].text}));
}

function NextNode({label,value,options,change}:{label:string;value:string|null|undefined;options:string[];change:(value:string|null)=>void}) {
  return <ChoiceField label={label} value={value??""} options={options} change={next=>change(next||null)} empty="End conversation"/>;
}

function BranchPreview({conversation}:{conversation:Conversation}) {
  const [at,setAt] = useState<string|null|undefined>();
  const [flags,setFlags] = useState<Record<string,boolean>>({});
  const node = at === null ? undefined : conversation.nodes[at??conversation.start];
  const choices = node?.choices?.filter(choice=>!choice.flag || (flags[choice.flag]??false)===(choice.value??true)) ?? [];
  const usedFlags = [...new Set(Object.values(conversation.nodes).flatMap(node=>node.choices?.flatMap(choice=>choice.flag?[choice.flag]:[])??[]))];
  return <section className="story-card" aria-label="Branch preview">
    <div className="story-action-row"><h3>Branch preview</h3><button onClick={()=>setAt(undefined)}>Restart preview</button></div>
    {usedFlags.length>0 && <div className="story-action-row">{usedFlags.map(flag=><CheckField key={flag} label={flag} value={flags[flag]??false}
      change={value=>setFlags(old=>({...old,[flag]:value}))}/>)}</div>}
    {node ? <>
      <div className="story-dialogue"><strong>{node.speaker}</strong><p>{node.text}</p></div>
      <div className="story-action-row">{choices.length>0 ? choices.map(choice=><button key={choice.id}
        onClick={()=>setAt(choice.next??null)}>{choice.text}</button>) : <button onClick={()=>setAt(node.next??null)}>{node.next?"Continue":"Finish"}</button>}</div>
    </> : <p className="quiet">Conversation ended.</p>}
  </section>;
}

type Draft = StoryDraft & {base:string; fields:TextField[]};
function TextDraft({conversation,selected,update,activity}:{
  conversation:Conversation; selected:TextField[]; update:(apply:(previous:Conversation)=>Conversation)=>void;
  activity:(running:boolean)=>void;
}) {
  const [prompt,setPrompt] = useState("");
  const [draft,setDraft] = useState<Draft|null>(null);
  const [accepted,setAccepted] = useState<boolean[]>([]);
  const [running,setRunning] = useState(false);
  const [issue,setIssue] = useState("");
  const current = useRef(conversation);
  current.current=conversation;
  const stale = draft!==null && JSON.stringify(conversation)!==draft.base;
  async function request(revise:boolean) {
    const fields = revise && draft ? draft.fields : selected;
    const prior = revise ? draft?.text : undefined;
    const base = JSON.stringify(conversation);
    setRunning(true); activity(true); setIssue("");
    try {
      const result = await invoke<StoryDraft>("draftStoryText",{prompt,prior,context:nearbyLines(conversation,fields),fields:fields.map(field=>({
        kind:field.choice?"choice":"line",speaker:conversation.nodes[field.node]?.speaker??"",text:textAt(conversation,field),
      }))});
      setDraft({...result,fields,base});
      setAccepted(fields.map(()=>true));
    } catch(error) {setIssue(errorText(error));}
    finally {setRunning(false);activity(false);}
  }
  async function apply() {
    if (!draft || stale || !accepted.some(Boolean)) return;
    setIssue("");
    try {
      await invoke("checkStoryDraft",{revision:draft.revision});
      if(JSON.stringify(current.current)!==draft.base) throw Error("The conversation changed. Create a new text draft.");
      update(previous=>{
        if (JSON.stringify(previous)!==draft.base) throw Error("The conversation changed. Create a new text draft.");
        const result=clone(previous);
        draft.fields.forEach((field,index)=>{
          if(!accepted[index]) return;
          const node=result.nodes[field.node];
          if(field.choice) node.choices!.find(choice=>choice.id===field.choice)!.text=draft.text[index];
          else node.text=draft.text[index];
        });
        return result;
      });
      setDraft(null);
    } catch(error) {setIssue(errorText(error));}
  }
  return <section className="story-card" aria-label="Draft selected dialogue text">
    <h3>Draft selected text</h3>
    <p className="quiet">Select dialogue lines or choice labels, then describe the wording you want.</p>
    <label className="field">Revision brief<textarea value={prompt} maxLength={3000} onChange={event=>setPrompt(event.target.value)}/></label>
    {issue && <p role="alert">{issue}</p>}
    {stale && <p role="status">This conversation changed. Create a new draft to review the latest text.</p>}
    {draft && <div className="story-draft" aria-label="Text draft review">{draft.fields.map((field,index)=><div className="story-card" key={fieldKey(field)}>
      <CheckField label={`Apply ${field.node}${field.choice?` / ${field.choice}`:""}`} value={accepted[index]??false}
        change={value=>setAccepted(rows=>rows.map((old,i)=>i===index?value:old))}/>
      <p><small>Current</small><br/>{textAt(JSON.parse(draft.base) as Conversation,field)}</p>
      <label className="field">Proposed text<textarea maxLength={field.choice?100:640} value={draft.text[index]} disabled={stale||running}
        onChange={event=>{const value=event.target.value;setDraft({...draft,text:draft.text.map((text,i)=>i===index?value:text)});}}/></label>
    </div>)}</div>}
    <div className="story-action-row">
      <button disabled={running||!prompt.trim()||!selected.length||selected.length>32} onClick={()=>void request(false)}>{running?"Drafting…":`Draft selected text (${selected.length})`}</button>
      {running && <button onClick={()=>void invoke("cancelProposal")}>Cancel draft</button>}
      {draft && <>
        <button disabled={running||stale||!prompt.trim()} onClick={()=>void request(true)}>Revise draft</button>
        <button className="primary" disabled={running||stale||!accepted.some(Boolean)||draft.text.some((text,i)=>accepted[i]&&!text.trim())}
          onClick={()=>void apply()}>Apply selected text</button>
        <button disabled={running} onClick={()=>setDraft(null)}>Discard draft</button>
      </>}
    </div>
  </section>;
}

function ConversationEditor({conversation,update,flags,activity}:{
  conversation:Conversation; update:(apply:(previous:Conversation)=>Conversation)=>void; flags:string[]; activity:(running:boolean)=>void;
}) {
  const [selection,setSelection] = useState<TextField[]>([]);
  const ids=Object.keys(conversation.nodes);
  function edit(action:(draft:Conversation)=>void) {update(previous=>{const next=clone(previous);action(next);return next;});}
  function select(field:TextField,value:boolean) {
    setSelection(previous=>value?[...previous,field]:previous.filter(other=>fieldKey(other)!==fieldKey(field)));
  }
  function draftCheck(field:TextField) {
    return <CheckField label={field.choice?"Select choice label for AI draft":"Select line for AI draft"}
      value={selection.some(other=>fieldKey(other)===fieldKey(field))} change={value=>select(field,value)}/>;
  }
  function nodeUses(id:string) {
    const prefix = ".story-workspace:not([hidden]) ";
    const focus = (selector: string) => revealAfterNavigation(() => document.querySelector<HTMLElement>(prefix + selector));
    return [
      ...(conversation.start===id ? [{label:"Starting node",open:()=>focus('[aria-label="Starting node"]')}] : []),
      ...Object.entries(conversation.nodes).flatMap(([from,node]) => {
        if (from===id) return [];
        const section = 'section[aria-label="' + CSS.escape(from) + '"] ';
        return [
          ...(node.next===id ? [{label:"Next node from "+from,open:()=>focus(section + '[aria-label="Next node"], ' +
            prefix + section + '[aria-label="If no choices are available"]')}] : []),
          ...(node.choices??[]).flatMap((choice,index)=>choice.next===id ? [{
            label:"Choice · "+from+" / "+choice.text,
            open:()=>revealAfterNavigation(()=>document.querySelectorAll<HTMLElement>(
              prefix + section + '[aria-label="Choice destination"]',
            )[index]),
          }] : []),
        ];
      }),
    ];
  }
  return <div className="story-columns">
    <div className="story-stack">
      <div className="story-action-row">
        <ChoiceField label="Starting node" value={conversation.start} options={ids} change={start=>edit(draft=>{draft.start=start;})}/>
        <button onClick={()=>edit(draft=>{draft.nodes[uid("line",ids)]=blankLine();})}>Add dialogue node</button>
      </div>
      {Object.entries(conversation.nodes).map(([id,node])=><section className="story-card" aria-label={id} key={id}>
        <div className="story-action-row"><h3>{id}</h3><RemoveStoryRecord label="Remove node" uses={nodeUses(id)}
          disabled={ids.length===1} remove={()=>edit(draft=>{delete draft.nodes[id];})}/></div>
        <label className="field">Speaker<input value={node.speaker} maxLength={60} onChange={event=>edit(draft=>{draft.nodes[id].speaker=event.target.value;})}/></label>
        <label className="field">Dialogue line<textarea value={node.text} maxLength={640} onChange={event=>edit(draft=>{draft.nodes[id].text=event.target.value;})}/></label>
        {draftCheck({node:id})}
        <NextNode label={node.choices?.length?"If no choices are available":"Next node"} value={node.next} options={ids} change={next=>edit(draft=>{draft.nodes[id].next=next;})}/>
        {node.choices?.map((choice,index)=><div className="story-card story-choice" key={choice.id}>
          <label className="field">Choice label<input maxLength={100} value={choice.text} onChange={event=>edit(draft=>{draft.nodes[id].choices![index].text=event.target.value;})}/></label>
          {draftCheck({node:id,choice:choice.id})}
          <NextNode label="Choice destination" value={choice.next} options={ids} change={next=>edit(draft=>{draft.nodes[id].choices![index].next=next;})}/>
          <ChoiceField label="Choice required flag" value={choice.flag??""} options={flags} empty="None" change={flag=>edit(draft=>{
            const line=draft.nodes[id],option=line.choices![index];
            if(flag) {option.flag=flag;line.next??=null;}
            else {delete option.flag;delete option.value;}
          })}/>
          {choice.flag&&<CheckField label="Flag must be set" value={choice.value??true} change={value=>edit(draft=>{draft.nodes[id].choices![index].value=value;})}/>}
          <button onClick={()=>edit(draft=>{draft.nodes[id].choices!.splice(index,1);})}>Remove choice</button>
        </div>)}
        <button disabled={(node.choices?.length??0)>=4} onClick={()=>edit(draft=>{
          const choices=draft.nodes[id].choices??=[];
          choices.push({id:uid("choice",Object.values(draft.nodes).flatMap(other=>other.choices?.map(option=>option.id)??[])),text:"Continue",next:null});
        })}>Add choice</button>
      </section>)}
    </div>
    <div className="story-stack">
      <BranchPreview conversation={conversation}/>
      <TextDraft conversation={conversation} selected={selection.filter(field=>textAt(conversation,field)!==undefined)} update={update} activity={activity}/>
    </div>
  </div>;
}

export function StoryConversations({story,change,flags,activity,openSequence,openInteraction}:{
  story:Story;change:(edit:(draft:Story)=>void)=>void;flags:string[];activity:(running:boolean)=>void;
  openSequence?:(id:string)=>void;openInteraction?:(room:string,id:string)=>void;
}) {
  const [selected,setSelected] = useState("");
  const [name,setName] = useState("");
  const ids=Object.keys(story.conversations);
  const id=ids.includes(selected)?selected:ids[0]??"";
  const conversation=story.conversations[id];
  const used=[...interactionUses(story,"conversation",id,openInteraction),...sequenceUses(story,"dialogue",id,{openSequence})];
  function add() {
    const preferred=name.toLowerCase().trim().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
    const newId=preferred&&!ids.includes(preferred)?preferred:uid(preferred||"conversation",ids);
    change(draft=>{draft.conversations[newId]={start:"start",nodes:{start:blankLine()}};});
    setSelected(newId);setName("");
  }
  return <>
    <h2>Conversations</h2>
    <div className="story-action-row">
      <ChoiceField label="Conversation" value={id} options={ids} change={setSelected} empty={ids.length?undefined:"No conversations"}/>
      <label className="field">New conversation name<input value={name} onChange={event=>setName(event.target.value)}/></label>
      <button onClick={add}>Add conversation</button>
      {conversation&&<RemoveStoryRecord label="Remove conversation" uses={used}
        remove={()=>change(draft=>{delete draft.conversations[id];})}/>}
    </div>
    {conversation&&<ConversationEditor key={id} conversation={conversation} flags={flags} activity={activity} update={apply=>change(draft=>{
      if(!Object.hasOwn(draft.conversations,id)) throw Error("This conversation was removed.");
      draft.conversations[id]=apply(draft.conversations[id]);
    })}/>}
  </>;
}
