import {useState} from "react";
const widths={float:1,int:1,bool:1,vec2:2,vec3:3,vec4:4,color:4};
export type UniformField={name:string;type:keyof typeof widths};
export type ControlField=UniformField & {min?:number;max?:number;step?:number;rgb?:boolean};
export function UniformValues({fields,hints,values,change}:{fields:UniformField[];hints?:ControlField[];values:string[];change:(v:string[])=>void}) {
  let slot=0;
  return fields.map(field=>{
    const first=slot,width=widths[field.type];
    slot+=width;
    const hint=hints?.find(h=>h.name===field.name && h.type===field.type);
    const title=field.name.replaceAll("_"," ").replace(/^./,s=>s.toUpperCase());
    const set=(index:number,value:string)=>change(values.map((v,i)=>i===index?value:v));
    if(field.type==="bool")return <label key={field.name}>{title}<input type="checkbox" checked={!!Number(values[first])}
      onChange={e=>set(first,e.target.checked?"1":"0")}/></label>;
    if(field.type==="color" || hint?.rgb)return <div key={field.name}><label>{title}<input type="color"
      aria-label={title} value={"#"+values.slice(first,first+3).map(v=>Math.round(Math.max(0,Math.min(1,Number(v)||0))*255).toString(16).padStart(2,"0")).join("")}
      onChange={e=>{const next=values.slice();for(let i=0;i<3;i++)next[first+i]=String(parseInt(e.target.value.slice(1+2*i,3+2*i),16)/255);change(next);}}/></label>
      {width===4 && <label>Opacity<input aria-label={title+" opacity"} type="number" min={0} max={1} step=".01" value={values[first+3]}
        onChange={e=>set(first+3,e.target.value)}/></label>}</div>;
    return Array.from({length:width},(_,i)=>{
      const label=width===1?title:title+" "+"XYZW"[i];
      return <label key={field.name+i}>{label}
        {hint?.min!==undefined && <input type="range" aria-label={label+" slider"} min={hint.min} max={hint.max} step={hint.step}
          value={values[first+i]} onChange={e=>set(first+i,e.target.value)}/>}
        <input type="number" aria-label={label} step={field.type==="int"?1:"any"} value={values[first+i]} onChange={e=>set(first+i,e.target.value)}/>
      </label>;
    });
  });
}
export function MaterialUniforms({fields,change}:{fields:UniformField[];change:(f:UniformField[])=>void}){
  const [type,setType]=useState<UniformField["type"]>("float"),[name,setName]=useState("");
  const used=fields.reduce((n,f)=>n+widths[f.type],0);
  return <details><summary>Named uniforms</summary>
    {fields.map((field,index)=><div key={field.name} className="shader-actions"><span>{field.name} · {field.type}</span>
      <button onClick={()=>change(fields.filter((_,i)=>i!==index))}>Remove uniform</button></div>)}
    {used<4&&<div className="shader-actions"><label>Uniform name<input value={name} onChange={e=>setName(e.target.value)}/></label>
      <label>Uniform type<select value={type} onChange={e=>setType(e.target.value as typeof type)}>
        {Object.entries(widths).map(([k,w])=><option key={k} disabled={w+used>4}>{k}</option>)}</select></label>
      <button disabled={!/^[A-Za-z_][A-Za-z0-9_]{0,39}$/.test(name)||fields.some(f=>f.name===name)||used+widths[type]>4}
        onClick={()=>{change([...fields,{name,type}]);setName("");setType("float");}}>Add uniform</button></div>}
  </details>;
}
