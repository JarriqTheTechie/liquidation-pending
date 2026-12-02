import {useMemo,useRef,useState} from "react";
import type {PointerEvent,ReactNode} from "react";
import {Icon} from "./Icon";
import {byId,composeInstance,nextId,num,records,str,titleOf,type CityMapView,type Edit,type Location,type RecordData} from "./adventureData";

type Point=[number,number];
type View={x:number;y:number;width:number;height:number};
type Drag={pointer:number;origin:Point;latest:Point;view:View;section:string;id:string;point?:number};
type ArtworkPlacement={name:string;place:(position:Point)=>void;cancel:()=>void};
const palette=["#305653","#366173","#49586a","#675551","#486657","#615d49","#555369"];
const routeColor:Record<string,string>={road:"#e8b376",walk:"#a5d4bd",water:"#75ccf1"};
const mapLayers=[
  {key:"art",label:"Art",icon:"paintbox",tool:"place"},
  {key:"routes",label:"Routes",icon:"arrow",tool:"route"},
  {key:"guides",label:"District guides",icon:"map",tool:null},
] as const;
const asPoints=(row:RecordData):Point[]=>Array.isArray(row.points)?row.points.filter(Array.isArray).map(v=>[num(v[0]),num(v[1])]):[];
function bounds(rows:RecordData[]):View {
  if(!rows.length)return {x:0,y:0,width:1200,height:800};
  const x=Math.min(...rows.map(r=>num(r.x))),y=Math.min(...rows.map(r=>num(r.y)));
  return {x,y,width:Math.max(1,...rows.map(r=>num(r.x)+num(r.width,300)-x)),
    height:Math.max(1,...rows.map(r=>num(r.y)+num(r.height,300)-y))};
}
export function AdventureMap({data,urls,location,navigate,edit,notice,changeView,controls,artworkPlacement}:{data:RecordData;urls:Record<string,string>;
  controls?:ReactNode;
  artworkPlacement?:ArtworkPlacement;
  location:Location;navigate:(section:string,id:string,inspect?:boolean)=>void;edit:Edit;notice:(s:string)=>void;changeView:(patch:CityMapView)=>void}) {
  const svg=useRef<SVGSVGElement>(null),drag=useRef<Drag|null>(null);
  const [live,setLive]=useState<Point|null>(null);
  const [prefabFilter,setPrefabFilter]=useState("");
  const map=location.map||{},offset=map.offset;
  const guides=map.guides!==false,routesVisible=map.routes!==false,artVisible=map.art!==false;
  const activeTool=(map.tool==="route"&&(location.section!=="routes"||!routesVisible)||map.tool==="place"&&!artVisible)
    ?"select":map.tool||"select";
  const tool=artworkPlacement?"artwork":activeTool;
  const setOffset=(next:View|null)=>changeView({offset:next});
  const ds=records(data,"districts"),rs=records(data,"routes"),prefabs=records(data,"prefabs");
  const stamp=map.stamp;
  const choices=prefabs.filter(r=>[titleOf(r),str(r.id),str(r.kind)].join(" ").toLowerCase().includes(prefabFilter.trim().toLowerCase()));
  const preferred=stamp||(location.section==="prefabs"?location.id:"");
  const prefab=str(choices.find(r=>r.id===preferred)?.id??choices[0]?.id);
  const whole=bounds(ds),pad=Math.max(whole.width,whole.height)*.035;
  const view=offset||{x:whole.x-pad,y:whole.y-pad,width:whole.width+2*pad,height:whole.height+2*pad};
  const unit=Math.max(view.width/1000,view.height/700);
  const entries=useMemo(()=>records(data,"instances").map(row=>({row,display:composeInstance(data,row)}))
    .sort((a,b)=>num(a.display.layer)-num(b.display.layer)||num(a.row.y)-num(b.row.y)),[data]);
  function coords(e:PointerEvent):Point {
    const matrix=svg.current?.getScreenCTM();
    if(!matrix)return [0,0];
    const pt=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());
    return [Math.round(pt.x),Math.round(pt.y)];
  }
  function zoom(factor:number) {
    const width=Math.max(whole.width/25,Math.min(whole.width*2,view.width*factor)),height=view.height*width/view.width;
    setOffset({width,height,x:view.x+(view.width-width)/2,y:view.y+(view.height-height)/2});
  }
  function down(e:PointerEvent<SVGSVGElement>) {
    if(!svg.current || e.button!==0&&e.button!==1)return;
    const pos=coords(e),target=(e.target as Element).closest("[data-map-section]") as SVGElement|null;
    if(artworkPlacement&&e.button===0){artworkPlacement.place(pos);return;}
    if(tool==="place"&&e.button===0){
      const definition=byId(data,"prefabs",prefab);
      if(!definition){notice("Choose a prefab to place.");return;}
      const id=nextId(data,"instances",prefab);
      edit(d=>{(d.instances as RecordData[]).push({id,name:titleOf(definition),prefab,x:pos[0],y:pos[1],overrides:{}});});
      navigate("instances",id);return;
    }
    if(tool==="route"&&e.button===0){
      if(location.section!=="routes"||!location.id){notice("Select a route to add a point.");return;}
      edit(d=>{const r=byId(d,"routes",location.id);if(r)r.points=[...asPoints(r),pos];});return;
    }
    const section=e.button===1||tool==="pan"?"pan":target?.dataset.mapSection||"pan";
    const id=target?.dataset.mapId||"";
    if(section==="routes"&&target?.dataset.point===undefined){navigate(section,id,true);return;}
    if(section!=="pan")navigate(section,id);
    drag.current={pointer:e.pointerId,origin:pos,latest:pos,view:{...view},section,id,point:target?.dataset.point!==undefined?Number(target.dataset.point):undefined};
    svg.current.setPointerCapture(e.pointerId);
  }
  function move(e:PointerEvent<SVGSVGElement>) {
    const d=drag.current;
    if(!d||e.pointerId!==d.pointer)return;
    const pos=coords(e);
    if(d.section==="pan"){
      setOffset({...d.view,x:view.x+d.origin[0]-pos[0],y:view.y+d.origin[1]-pos[1]});
    }else{d.latest=pos;setLive(pos);}
  }
  function up(e:PointerEvent<SVGSVGElement>,cancel=false) {
    const d=drag.current;
    if(!d||e.pointerId!==d.pointer)return;
    drag.current=null;setLive(null);
    if(cancel||d.section==="pan")return;
    if(d.origin.every((n,i)=>n===d.latest[i])){navigate(d.section,d.id,true);return;}
    edit(doc=>{const r=byId(doc,d.section,d.id);if(!r)return;
      if(d.point!==undefined){const points=asPoints(r);points[d.point]=d.latest;r.points=points;}
      else{r.x=num(r.x)+d.latest[0]-d.origin[0];r.y=num(r.y)+d.latest[1]-d.origin[1];}
    });
  }
  const selected=(section:string,id:unknown)=>location.section===section&&location.id===id;
  function position(section:string,row:RecordData):Point {
    const d=drag.current;
    if(d&&live&&d.section===section&&d.id===row.id)return [num(row.x)+live[0]-d.origin[0],num(row.y)+live[1]-d.origin[1]];
    return [num(row.x),num(row.y)];
  }
  const line=(qty:number)=>Math.max(.15,unit*qty);
  return <div className="adv-map-area">
    <div className="adv-maptools">
      {controls}
      <div className="adv-toolset" role="group" aria-label="Map tools">
        {[["select","Select and move","select"],["pan","Pan map","pan"],["place","Place object","place"],...(location.section==="routes"?[["route","Add route point","plus"]]:[])].map(([id,label,icon])=>
          <button key={id} type="button" title={label} aria-label={label} aria-pressed={tool===id}
            disabled={id==="route"&&!location.id||id==="place"&&!prefabs.length}
            onClick={()=>{
              if(id==="place")setPrefabFilter("");
              changeView(id==="place"?{tool:id,art:true}:id==="route"?{tool:id,routes:true}:{tool:id});
            }}><Icon name={icon}/></button>)}
      </div>
      {tool==="place"?<><input type="search" aria-label="Find prefab" placeholder="Find prefab…" value={prefabFilter} onChange={e=>setPrefabFilter(e.target.value)}/>
        <select aria-label="Placement prefab" value={prefab} disabled={!choices.length} onChange={e=>{changeView({stamp:e.target.value});}}>
        {!choices.length&&<option value="">No matching prefabs</option>}
        {choices.map(r=><option key={str(r.id)} value={str(r.id)}>{titleOf(r)}</option>)}</select></>:null}
      <span className="grow"/>
      <div className="adv-toolset adv-map-layers" role="group" aria-label="Map layers">
        {mapLayers.map(layer=>{
          const checked=map[layer.key]!==false;
          return <button key={layer.key} type="button" aria-label={layer.label}
            title={(checked?"Hide ":"Show ")+layer.label.toLowerCase()} aria-pressed={checked}
            onClick={()=>changeView({[layer.key]:!checked,...(checked&&tool===layer.tool?{tool:"select"}:{})})}>
            <Icon name={layer.icon}/>
          </button>;
        })}
      </div>
      <div className="adv-toolset adv-map-zoom" role="group" aria-label="Map zoom">
        <button type="button" title="Zoom out" aria-label="Zoom out" onClick={()=>zoom(1.35)}><Icon name="minus"/></button>
        <button type="button" title="Fit city" aria-label="Fit city" onClick={()=>setOffset(null)}><Icon name="fit"/></button>
        <button type="button" title="Zoom in" aria-label="Zoom in" onClick={()=>zoom(1/1.35)}><Icon name="plus"/></button>
        <span className="adv-map-zoom-value">{Math.round(whole.width/view.width*100)}%</span>
      </div>
    </div>
    {artworkPlacement&&<div className="canvas-instruction">
      <span role="status">Click the map to place {artworkPlacement.name}.</span>
      <button onClick={artworkPlacement.cancel}>Cancel</button>
    </div>}
    {(tool==="place"||tool==="route")&&<div className="canvas-instruction"><span>
      {tool==="place"?(prefab?"Click the map to place "+titleOf(byId(data,"prefabs",prefab)!)+".":"Search for a prefab to place."):"Click the map to add a point to this route."}</span>
      <button onClick={()=>changeView({tool:"select"})}>Cancel</button></div>}
    <div className="adv-mapboard">
      <svg ref={svg} role="img" aria-label="Adventure world map" className={"adv-canvas tool-"+tool}
        viewBox={[view.x,view.y,view.width,view.height].join(" ")}
        onPointerDown={down} onPointerMove={move} onPointerUp={e=>up(e)} onPointerCancel={e=>up(e,true)}
        onWheel={e=>zoom(e.deltaY>0?1.15:1/1.15)}>
        <defs><pattern id="adv-water" width={line(32)} height={line(32)} patternUnits="userSpaceOnUse">
          <path d={`M0 ${line(14)}q${line(4)} ${-line(2)} ${line(8)} 0t${line(8)} 0`} fill="none" stroke="#39606b" strokeWidth={line(.8)}/>
        </pattern></defs>
        <rect x={view.x-view.width} y={view.y-view.height} width={view.width*3} height={view.height*3} fill="url(#adv-water)"/>
        {guides&&ds.map((r,i)=>{const [x,y]=position("districts",r);return <rect key={str(r.id)} data-map-section="districts" data-map-id={str(r.id)}
          x={x} y={y} width={Math.max(1,num(r.width))} height={Math.max(1,num(r.height))}
          fill={str(r.color,palette[i%palette.length])} stroke="#193e45" strokeWidth={line(1.8)}/>;})}
        {artVisible&&entries.map(({row:r,display:p})=>{const [x,y]=position("instances",r),w=num(p.width,20),h=num(p.height,20),url=urls[str(p.art)];
          const crop=Array.isArray(p.sourceRegion)&&p.sourceRegion.length===4?p.sourceRegion.map(n=>num(n)):null;
          return <g key={str(r.id)} data-map-section="instances" data-map-id={str(r.id)} transform={`translate(${x} ${y}) rotate(${num(p.angle)})`}>
            {url&&crop?<svg x={-w/2} y={-h/2} width={w} height={h} viewBox={crop.join(" ")} preserveAspectRatio="none" overflow="hidden">
              <image href={url}/></svg>:url?<image href={url} width={w} height={h} x={-w/2} y={-h/2} preserveAspectRatio="none"/>:<circle r={line(3.2)} fill="#e1bc83"/>}
            {selected("instances",r.id)&&<rect x={-w/2} y={-h/2} width={w} height={h} fill="none" stroke="#ffdd8f" strokeWidth={line(2.4)}/>}
          </g>;})}
        {routesVisible&&rs.map(r=>{const active=selected("routes",r.id),pts=asPoints(r);
          if(active&&drag.current?.point!==undefined&&live)pts[drag.current.point]=live;
          const ps=pts.map(p=>p.join(",")).join(" "),color=routeColor[str(r.kind)]||routeColor.road;
          return <g key={str(r.id)} data-map-section="routes" data-map-id={str(r.id)}>
            <polyline points={ps} fill="none" stroke="transparent" strokeWidth={line(9)}/>
            <polyline points={ps} fill="none" stroke={active?"#ffe2a3":color} strokeOpacity={active?1:.72}
              strokeWidth={line(active?3:1.6)} strokeDasharray={active?undefined:`${line(5)} ${line(3)}`}/>
            {active&&pts.map(([x,y],i)=><circle key={i} data-map-section="routes" data-map-id={str(r.id)} data-point={i}
              cx={x} cy={y} r={line(4.2)} fill="#152f33" stroke="#ffdd8f" strokeWidth={line(2)}/>)}
          </g>;})}
        {guides&&ds.map(r=>{const [x,y]=position("districts",r),active=selected("districts",r.id);return <g key={str(r.id)} pointerEvents="none">
          <rect x={x} y={y} width={num(r.width)} height={num(r.height)} fill="none" stroke={active?"#ffe3af":"#b9d7ca"}
            strokeOpacity={active?1:.35} strokeWidth={line(active?2.3:1)}/>
          <text x={x+num(r.width)/2} y={y+line(22)} textAnchor="middle" style={{fontSize:line(10.5),strokeWidth:line(3.5)}}>{titleOf(r)}</text>
        </g>;})}
      </svg>
    </div>
  </div>;
}
