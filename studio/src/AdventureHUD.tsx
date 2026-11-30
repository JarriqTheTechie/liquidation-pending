import {byId,composeInstance,num,object,records,str,titleOf,type RecordData} from "./adventureData";

function Chart({data,x,y,width,height,full,sample}:{data:RecordData;x:number;y:number;width:number;height:number;full:boolean;sample:string}){
  const ds=records(data,"districts"),settings=object(data.settings)?data.settings:{};
  if(!ds.length)return null;
  const sx=num(settings.startX),sy=num(settings.startY);
  const places=records(data,"instances"),goal=byId(data,"instances",str(records(data,"missions")[0]?.target));
  const location=sample==="Pursuit"?places.find(r=>composeInstance(data,r).kind==="dock"):
    sample==="After payout"?places.find(r=>composeInstance(data,r).kind==="safehouse"):null;
  const px=num(location?.x,sx),py=num(location?.y,sy);
  const minX=Math.min(...ds.map(d=>num(d.x))),minY=Math.min(...ds.map(d=>num(d.y)));
  const maxX=Math.max(...ds.map(d=>num(d.x)+num(d.width))),maxY=Math.max(...ds.map(d=>num(d.y)+num(d.height)));
  const w=full?maxX-minX:740,h=full?maxY-minY:540,left=full?minX:px-w/2,top=full?minY:py-h/2;
  const marker=12*w/width, gx=Math.max(left+marker/2,Math.min(left+w-marker/2,num(goal?.x))),gy=Math.max(top+marker/2,Math.min(top+h-marker/2,num(goal?.y)));
  return <svg x={x} y={y} width={Math.max(1,width)} height={Math.max(1,height)} viewBox={[left,top,w,h].join(" ")} preserveAspectRatio="none" aria-label="City chart preview">
    <rect x={left} y={top} width={w} height={h} fill="#278080"/>
    {ds.map((d,i)=><g key={str(d.id)}><rect x={num(d.x)} y={num(d.y)} width={num(d.width)} height={num(d.height)} fill={["#A5A883","#ACAA82","#B7AD83","#A2A581"][i%4]}/>
      {Array.isArray(d.streets)&&d.streets.filter(Array.isArray).map((street,j)=><rect key={j} x={num(street[0])} y={num(street[1])} width={num(street[2])} height={num(street[3])}
        fill="#535F5D" stroke="#E3D7AC" strokeWidth={4}/>)}</g>)}
    {records(data,"routes").filter(r=>r.kind==="water"||r.kind==="road").map(r=><polyline key={str(r.id)} fill="none"
      points={Array.isArray(r.points)?r.points.filter(Array.isArray).map(p=>p.join(",")).join(" "):""}
      stroke={r.kind==="water"?"#399AA0":"#BBC4A8"} strokeWidth={r.kind==="water"?num(r.width,64):4}/>)}
    {places.map((r,i)=>{const p=composeInstance(data,r);if(!p.solid)return null;
      const rw=num(p.width),rh=num(p.height);
      return <rect key={str(r.id)} x={num(r.x)-rw/2} y={num(r.y)-rh/2} width={rw} height={rh}
        fill={["#CB9E78","#C99476","#B6AB81","#CAA784"][i%4]} stroke="#656F68" strokeWidth={4}/>;})}
    {goal&&<rect x={gx-marker/4} y={gy-marker/4} width={marker/2} height={marker/2} transform={`rotate(45 ${gx} ${gy})`} fill="#FFD173" stroke="#563D32" strokeWidth={marker/6}/>}
    <path d="M .55 0 L -.49 .44 L -.25 0 L -.49 -.44 Z" transform={`translate(${px} ${py}) scale(${marker})`} fill="#F1FFEC"/>
  </svg>;
}

export function AdventureHUD({row,data,sample,values,w,h}:{row:RecordData;data:RecordData;sample:string;values:Record<string,string>;w:number;h:number}){
  const layout=str(row.layout,"card"),accent=str(row.accent,"#F4CA79"),cream="#F7F0DA",muted="#B6C5B7";
  const fields=Array.isArray(row.fields)?row.fields.filter(object):[],read=(f:RecordData)=>values[str(f.binding)]||"—";
  function txt(key:string,x:number,y:number,size:number,fill:string,value:string){
    return <text key={key} x={x} y={y+size*.8} fill={fill} fontSize={size} fontWeight={600}>{value}</text>;
  }
  let content;
  if(row.kind==="menu"){
    content=<><rect width={w} height={4} fill={accent}/>{txt("page",22,13,17,accent,"LIQUIDATION PENDING")}
      {txt("title",22,37,33,cream,titleOf(row))}{fields.map((f,i)=>{const x=22+i%2*(w-46)/2,y=86+Math.floor(i/2)*37;
        return <g key={i}>{txt("label",x,y,12,muted,str(f.label).toUpperCase())}{txt("value",x,y+13,18,cream,read(f))}</g>;})}
      {row.id==="journal"&&<Chart data={data} sample={sample} x={22} y={95+Math.ceil(fields.length/2)*37} width={w-44} height={107} full/>}</>;
  }else if(layout==="map"){
    content=<><Chart data={data} sample={sample} x={3} y={3} width={w-6} height={h-23} full={false}/>{txt("map",6,h-18,14,cream,"TAB  Map & journal")}</>;
  }else if(layout==="ledger"){
    content=fields.map((f,i)=>{const y=5+i*(h-10)/fields.length;
      return <g key={i}>{txt("label",11,y+4,15,accent,str(f.label).toUpperCase())}{txt("value",w*.46,y,24,cream,read(f))}</g>;});
  }else if(layout==="bars"){
    content=fields.map((f,i)=>{const y=3+i*(h-6)/fields.length,ratio=Math.max(0,Math.min(100,parseFloat(read(f))||0))/100;
      return <g key={i}>{txt("label",9,y,12,cream,str(f.label))}<rect x={41} y={y+3} width={Math.max(0,w-52)} height={6} fill="#47605D"/>
        <rect x={41} y={y+3} width={Math.max(0,w-52)*ratio} height={6} fill={f.binding==="health"?"#F29670":"#76D3B4"}/></g>;});
  }else if(layout==="line"||layout==="pressures"){
    content=txt("line",10,3,16,muted,fields.map(f=>layout==="line"?read(f):str(f.label)+" "+read(f)).join(layout==="line"?"  /  ":"     "));
  }else{
    const line=Math.min(24,(h-23)/Math.max(1,fields.length));
    content=<><rect width={3} height={h} fill={accent}/>{txt("title",12,5,13,accent,titleOf(row))}
      {fields.map((f,i)=>["district","mission"].includes(str(f.binding))?txt(String(i),12,21+i*line,23,cream,read(f)):
        <g key={i}>{txt("label",12,20+i*line,Math.min(18,line+1),muted,str(f.label))}{txt("value",w*.46,20+i*line,Math.min(18,line+1),cream,read(f))}</g>)}</>;
  }
  return <svg width="100%" height="100%" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-label={layout+" layout preview"}
    style={{fontFamily:"Arial, sans-serif",pointerEvents:"none",display:"block",whiteSpace:"pre"}}>{content}</svg>;
}
