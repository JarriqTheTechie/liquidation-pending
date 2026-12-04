import {useState} from "react";
const widths={float:1,int:1,bool:1,vec2:2,vec3:3,vec4:4,color:4};
export type UniformField={name:string;type:keyof typeof widths};
export function MaterialUniforms({fields,change,values,changeValues}:{fields:UniformField[];change:(f:UniformField[])=>void;
  values:string[];changeValues:(values:string[])=>void}){
  const [type,setType]=useState<UniformField["type"]>("float"),[name,setName]=useState("");
  const used=fields.reduce((n,f)=>n+widths[f.type],0);
  const set=(index:number,value:string)=>changeValues(values.map((v,i)=>i===index?value:v));
  let slot=0;
  return <details><summary>Named uniforms</summary>
    {fields.map((field,index)=>{const first=slot,count=widths[field.type];slot+=count;
      return <fieldset key={index}><legend>{field.name} · {field.type}</legend>
        {field.type==="bool"?<label>Enabled<input type="checkbox" checked={!!Number(values[first])} onChange={e=>set(first,e.target.checked?"1":"0")}/></label>:
          field.type==="color"?<><label>RGB<input type="color" value={"#"+values.slice(first,first+3).map(v=>Math.round(Math.max(0,Math.min(1,Number(v)||0))*255).toString(16).padStart(2,"0")).join("")}
            onChange={e=>{const next=values.slice();for(let i=0;i<3;i++)next[first+i]=String(parseInt(e.target.value.slice(1+2*i,3+2*i),16)/255);changeValues(next);}}/></label>
            <label>Alpha<input type="number" min={0} max={1} step="any" value={values[first+3]} onChange={e=>set(first+3,e.target.value)}/></label></>:
          Array.from({length:count},(_,i)=><label key={i}>{count===1?"Value":"XYZW"[i]}<input type="number" step={field.type==="int"?1:"any"}
            value={values[first+i]} onChange={e=>set(first+i,e.target.value)}/></label>)}
        <button onClick={()=>change(fields.filter((_,i)=>i!==index))}>Remove uniform</button></fieldset>;
    })}
    {used<4&&<div className="shader-actions"><label>Uniform name<input value={name} onChange={e=>setName(e.target.value)}/></label>
      <label>Uniform type<select value={type} onChange={e=>setType(e.target.value as typeof type)}>
        {Object.entries(widths).map(([k,w])=><option key={k} disabled={w+used>4}>{k}</option>)}</select></label>
      <button disabled={!/^[A-Za-z_][A-Za-z0-9_]{0,39}$/.test(name)||fields.some(f=>f.name===name)||used+widths[type]>4}
        onClick={()=>{change([...fields,{name,type}]);setName("");setType("float");}}>Add uniform</button></div>}
  </details>;
}
