import {useEffect,useRef,useState} from "react";
import {errorText} from "./data";

export interface CheckRow {
  name:string;
  passed:boolean;
  warning?:boolean;
  detail?:string;
  open?:()=>void;
}

export function DraftChecks({run,revision,description,request}:{run:()=>Promise<CheckRow[]>;revision:string;description:string;request:number}) {
  const [report,setReport]=useState<{revision:string;rows:CheckRow[]}|null>(null);
  const [running,setRunning]=useState(false);
  const seen=useRef(request);
  async function check(){
    setRunning(true);
    try{setReport({revision,rows:await run()});}
    catch(error){setReport({revision,rows:[{name:"Draft check",passed:false,detail:errorText(error)}]});}
    finally{setRunning(false);}
  }
  useEffect(()=>{
    if(request===seen.current)return;
    seen.current=request;
    if(!running)void check();
  },[request]);
  const failures=report?.rows.filter(row=>!row.passed&&!row.warning)??[];
  const warnings=report?.rows.filter(row=>row.warning)??[];
  const passed=report?.rows.filter(row=>row.passed)??[];
  const stale=report && revision!==report.revision;
  return <div className="draft-checks">
    <div className="draft-check-head"><div><h3>Check current draft</h3><p>{description}</p></div>
      <button disabled={running} onClick={()=>void check()}>{running?"Checking…":"Run checks"}</button></div>
    {report && <><p role="status">{stale?"Draft changed since these checks. ": ""}{failures.length||warnings.length?
      [failures.length&&failures.length+" failed",warnings.length&&warnings.length+(warnings.length===1?" warning":" warnings"),passed.length+" passed"].filter(Boolean).join(" · "):
      "All "+passed.length+" checks passed"}</p>
      {[...failures,...warnings].map((row,i)=><div key={i} className="draft-check-failure"><strong>{row.warning?"Warning · ":""}{row.name}</strong>{row.detail&&<p>{row.detail}</p>}
        {row.open&&<button aria-label={"Open "+row.name} disabled={!!stale} onClick={row.open}>Open</button>}</div>)}
      {passed.length>0 && <details><summary>Passed checks ({passed.length})</summary>{passed.map((row,i)=><p key={i}>{row.name}{row.detail?" · "+row.detail:""}</p>)}</details>}
    </>}
  </div>;
}
