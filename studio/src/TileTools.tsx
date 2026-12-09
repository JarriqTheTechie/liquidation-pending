import {useEffect,useRef,useState} from "react";
import {loadImage,type Region,type Tile,type TileSet} from "./data";
import {Num} from "./Num";
import {TaskDisclosure} from "./TaskDisclosure";
import {useMapDrawing} from "./MapDrawing";

type Point=[number,number];

function convex(points:Point[]) {
  if(points.length<3)return false;
  let winding=0;
  for(let i=0;i<points.length;i++){
    const [x,y]=points[i],[u,v]=points[(i+1)%points.length];
    for(let j=0;j<points.length;j++){
      if(j===i||j===(i+1)%points.length)continue;
      const [px,py]=points[j],side=Math.sign((u-x)*(py-y)-(v-y)*(px-x));
      if(!side||(winding&&side!==winding))return false;
      winding=side;
    }
  }
  return true;
}

export function TileCollisionPolygon({tile,set,url,change}:{tile:Tile;set:TileSet;url:string;change:(points?:Point[])=>void}){
  const [points,setPoints]=useState<Point[]>(tile.collision_polygon??[]);
  const [image,setImage]=useState<HTMLImageElement>();
  const el=useRef<HTMLCanvasElement>(null);
  const w=set.tile_width,h=set.tile_height,r:Region=tile.region;
  useEffect(()=>{let alive=true;loadImage(url).then(im=>{if(alive)setImage(im);}).catch(()=>{});return()=>{alive=false;};},[url]);
  useEffect(()=>{setPoints(tile.collision_polygon??[]);},[JSON.stringify(tile.collision_polygon)]);
  useEffect(()=>{
    const canvas=el.current,ctx=canvas?.getContext("2d");if(!canvas||!ctx)return;
    const scale=Math.min(220/w,180/h);
    canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
    ctx.scale(canvas.width/w,canvas.height/h);ctx.imageSmoothingEnabled=false;
    if(image)ctx.drawImage(image,r.x,r.y,r.width,r.height,0,0,w,h);
    if(!points.length)return;
    ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();
    ctx.fillStyle="rgba(255,178,99,.36)";ctx.fill();ctx.lineWidth=1.5/scale;ctx.strokeStyle="#ffe29c";ctx.stroke();
    ctx.fillStyle="white";for(const [x,y] of points){ctx.beginPath();ctx.arc(x,y,2.5/scale,0,Math.PI*2);ctx.fill();}
  },[w,h,r.x,r.y,r.width,r.height,points,image]);
  return <div><p className="quiet">Click the tile to mark the corners of a convex collision outline in order.</p>
    <canvas ref={el} aria-label="Tile collision outline" style={{maxWidth:"100%",cursor:"crosshair",outline:"1px solid var(--line)"}}
      onPointerDown={e=>{if(e.button!==0)return;const b=e.currentTarget.getBoundingClientRect();
        setPoints([...points,[Math.round((e.clientX-b.left)*w/b.width),Math.round((e.clientY-b.top)*h/b.height)]]);}}/>
    <div className="actions"><button disabled={!points.length} onClick={()=>setPoints(points.slice(0,-1))}>Undo corner</button>
      <button disabled={!convex(points)} onClick={()=>change(points)}>Apply outline</button>
      <button disabled={!points.length&&!tile.collision_polygon} onClick={()=>{setPoints([]);change(undefined);}}>Full tile</button></div>
  </div>;
}

export function StampTools({set,rows,grid,stamp,choose,save}:{set:TileSet;rows:number[][];grid:DOMMatrix;stamp:string;
  choose:(name:string)=>void;save:(stamps:Record<string,number[][]>)=>void}){
  const [name,setName]=useState(""),[x,setX]=useState(0),[y,setY]=useState(0),[w,setWidth]=useState(2),[h,setHeight]=useState(2);
  const stamps=set.stamps??{},label=name.trim(),width=rows[0]?.length??0,height=rows.length;
  const draw=useMapDrawing(rows);
  const canSave=label&&!Object.hasOwn(stamps,label)&&x+w<=width&&y+h<=height;
  return <TaskDisclosure scope="classic.build.tiles" name="Tile stamps" summary={stamp||undefined}>
    <label className="field">Paint brush<select value={stamp} onChange={e=>choose(e.target.value)}>
      <option value="">Single tile</option>{Object.keys(stamps).map(key=><option key={key}>{key}</option>)}
    </select></label>
    {stamp&&<button onClick={()=>{const next={...stamps};delete next[stamp];save(next);choose("");}}>Remove stamp</button>}
    <p className="quiet">Capture a rectangle of painted cells. Click the viewport with the stamp selected to place its top-left cell.</p>
    <label className="field">Stamp name<input value={name} onChange={e=>setName(e.target.value)}/></label>
    <button disabled={!width||!height||!Number.isFinite(grid.inverse().a)} onClick={()=>draw({kind:"stamp",grid,columns:width,rows:height,
      apply:rect=>{setX(rect.x);setY(rect.y);setWidth(rect.width);setHeight(rect.height);}})}>Select tiles on map</button>
    <div className="two-col">
      <Num label="Start column" value={x} min={0} change={v=>setX(Math.max(0,Math.round(v)))}/>
      <Num label="Start row" value={y} min={0} change={v=>setY(Math.max(0,Math.round(v)))}/>
      <Num label="Columns" value={w} min={1} change={v=>setWidth(Math.max(1,Math.round(v)))}/>
      <Num label="Rows" value={h} min={1} change={v=>setHeight(Math.max(1,Math.round(v)))}/>
    </div>
    <button disabled={!canSave} onClick={()=>{save({...stamps,[label]:rows.slice(y,y+h).map(row=>row.slice(x,x+w))});choose(label);setName("");}}>Capture stamp</button>
  </TaskDisclosure>;
}
