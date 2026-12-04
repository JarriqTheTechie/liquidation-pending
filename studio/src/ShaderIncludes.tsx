import {useState} from "react";
import {invoke} from "./data";

export type ShaderSource = {file:string; text:string|null; revision:string|null};
type Props = {files:string[]; projectPath:string; disabled:boolean;
  onSave:(file:string,text:string,expected:string|null)=>Promise<boolean>};
const initial = "float3 adjust_color(float3 rgb) {\n    return rgb;\n}";

export function ShaderIncludes({files,projectPath,disabled,onSave}:Props) {
  const [file,setFile]=useState("shaders/helpers.hlsli");
  const [selected,setSelected]=useState("");
  const [text,setText]=useState(initial);
  const [expected,setExpected]=useState<string|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  async function open(name:string) {
    setError("");setSelected(name);
    if(!name){setFile("shaders/helpers.hlsli");setText(initial);setExpected(null);return;}
    setBusy(true);
    try{
      const value=await invoke<ShaderSource>("materialSourceRead",{projectPath,file:name});
      setFile(name);setExpected(value.revision);setText(value.text??"");
    }catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{setBusy(false);}
  }
  return <details><summary>Shader includes</summary>
    <fieldset disabled={busy||disabled}><label>Helper file<select value={selected} onChange={e=>void open(e.target.value)}>
      <option value="">New helper file</option>{files.filter(f=>/\.hlsli$/i.test(f)).map(f=><option key={f}>{f}</option>)}
    </select></label>
    {!selected&&<label>Helper path<input value={file} onChange={e=>setFile(e.target.value)}/></label>}
    <label>Helper declarations<textarea spellCheck={false} rows={5} value={text} onChange={e=>setText(e.target.value)}/></label>
    <button onClick={()=>void onSave(file,text,expected).then(saved=>{if(saved)void open(file);})}>Compile &amp; save helper</button>
    </fieldset>
    <small>Include helpers with <code>#include "helpers.hlsli"</code> relative to the shader file. Saving recompiles the materials that use them.</small>
    {error&&<output aria-live="polite">{error}</output>}
  </details>;
}
