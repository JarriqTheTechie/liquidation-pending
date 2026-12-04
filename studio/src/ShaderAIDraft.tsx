import {useEffect,useRef,useState} from "react";
import {errorText,invoke} from "./data";
import type {UniformField} from "./MaterialUniforms";

type Draft={source:string;summary:string;diagnostics:string};
export function ShaderAIDraft({projectPath,sourceFile,source,uniforms,onReview}:{projectPath:string;sourceFile:string;source:string;uniforms:UniformField[];onReview:(code:string)=>void}){
  const [prompt,setPrompt]=useState(""),[draft,setDraft]=useState<Draft>(),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const request=useRef(0);
  useEffect(()=>{request.current++;setBusy(false);setDraft(undefined);setError("");},[source,sourceFile,projectPath]);
  async function generate(){
    const id=++request.current;setBusy(true);setError("");
    try{const result=await invoke<Draft>("draftShader",{projectPath,sourceFile,source,uniforms,prompt});
      if(id===request.current)setDraft(result);
    }catch(e){if(id===request.current)setError(errorText(e));}
    finally{if(id===request.current)setBusy(false);}
  }
  return <details><summary>Draft shader with AI</summary>
    <label>Desired effect<textarea rows={2} value={prompt} onChange={e=>setPrompt(e.target.value)}/></label>
    <button disabled={!prompt.trim()||busy} onClick={()=>void generate()}>{busy?"Drafting…":"Generate draft"}</button>
    {draft&&<><p>{draft.summary}</p><pre>{draft.source}</pre>
      {draft.diagnostics&&<p role="alert">{draft.diagnostics}</p>}
      <button onClick={()=>{onReview(draft.source);setDraft(undefined);}}>Use draft in shader editor</button>
      <button onClick={()=>setDraft(undefined)}>Discard draft</button></>}
    {error&&<p role="alert">{error}</p>}
  </details>;
}
