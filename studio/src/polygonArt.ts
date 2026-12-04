import type {ArtVertex,PolygonArt,Region,XY} from "./data";

function cross(a:XY,b:XY,c:XY){return (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);}
function area(points:XY[]){return points.reduce((sum,p,i)=>{const q=points[(i+1)%points.length];return sum+p.x*q.y-q.x*p.y;},0);}

/** Ear clipping keeps concave, hand-traced silhouettes instead of filling their convex hull. */
export function meshFromOutline(points:XY[]):PolygonArt{
  const vertices=points.map(({x,y})=>({x,y,u:x,v:y}));
  if(points.length<3)throw Error("Mark at least three outline corners.");
  const remaining=points.map((_,i)=>i),triangles:PolygonArt["triangles"]=[];
  if(area(points)<0)remaining.reverse();
  for(let i=0;i<points.length;i++)for(let j=i+1;j<points.length;j++){
    const n=(i+1)%points.length,m=(j+1)%points.length;
    if(j===n||m===i)continue;
    const a=points[i],b=points[n],c=points[j],d=points[m];
    if(cross(a,b,c)*cross(a,b,d)<=0&&cross(c,d,a)*cross(c,d,b)<=0&&
      Math.max(a.x,b.x)>=Math.min(c.x,d.x)&&Math.max(c.x,d.x)>=Math.min(a.x,b.x)&&
      Math.max(a.y,b.y)>=Math.min(c.y,d.y)&&Math.max(c.y,d.y)>=Math.min(a.y,b.y))throw Error("Outline edges must form one simple boundary.");
  }
  while(remaining.length>2){
    let found=false;
    for(let i=0;i<remaining.length;i++){
      const a=remaining[(i+remaining.length-1)%remaining.length],b=remaining[i],c=remaining[(i+1)%remaining.length];
      if(cross(points[a],points[b],points[c])<=1e-10)continue;
      if(remaining.some(k=>k!==a&&k!==b&&k!==c&&cross(points[a],points[b],points[k])>=0&&
        cross(points[b],points[c],points[k])>=0&&cross(points[c],points[a],points[k])>=0))continue;
      triangles.push([a,b,c]);remaining.splice(i,1);found=true;break;
    }
    if(!found)throw Error("Outline corners must form a nonzero, simple boundary.");
  }
  return {vertices,triangles};
}
export function traceImage(image:HTMLImageElement,region?:Region):XY[]{
  const r=region??{x:0,y:0,width:image.width,height:image.height},s=Math.min(1,96/Math.max(r.width,r.height));
  const canvas=document.createElement("canvas"),w=canvas.width=Math.max(1,Math.round(r.width*s)),h=canvas.height=Math.max(1,Math.round(r.height*s));
  const ctx=canvas.getContext("2d")!;ctx.drawImage(image,r.x,r.y,r.width,r.height,0,0,w,h);
  const pixels=ctx.getImageData(0,0,w,h).data,solid=(x:number,y:number)=>x>=0&&x<w&&y>=0&&y<h&&pixels[(y*w+x)*4+3]>=32;
  const edges=new Map<number,number[]>(),stride=w+1;
  function edge(x:number,y:number,dx:number,dy:number){const a=x+y*stride,b=x+dx+(y+dy)*stride;
    const list=edges.get(a)??[];list.push(b);edges.set(a,list);}
  for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(solid(x,y)){
    if(!solid(x,y-1))edge(x,y,1,0);if(!solid(x+1,y))edge(x+1,y,0,1);
    if(!solid(x,y+1))edge(x+1,y+1,-1,0);if(!solid(x-1,y))edge(x,y+1,0,-1);
  }
  let best:XY[]=[],bestArea=0;
  while(edges.size){
    const start=edges.keys().next().value!,loop:XY[]=[];let at=start;
    do{
      loop.push({x:(at%stride)/w,y:Math.floor(at/stride)/h});
      const next=edges.get(at);if(!next?.length)break;
      const target=next.pop()!;if(!next.length)edges.delete(at);at=target;
    }while(at!==start);
    const size=area(loop);
    if(size>bestArea){best=loop;bestArea=size;}
  }
  if(!best.length)throw Error("The selected image area is transparent.");
  // Drop redundant grid corners before triangulation.
  return best.filter((p,i,all)=>Math.abs(cross(all[(i+all.length-1)%all.length],p,all[(i+1)%all.length]))>1e-10);
}
export function drawPolygon(ctx:CanvasRenderingContext2D,image:HTMLImageElement,region:Region|undefined,mesh:PolygonArt,
  width:number,height:number,positions:XY[]=mesh.vertices){
  const r=region??{x:0,y:0,width:image.width,height:image.height};
  for(const tri of mesh.triangles){
    const [a,b,c]=tri.map(i=>positions[i]),[s,t,u]=tri.map(i=>mesh.vertices[i]);
    const sx=(t.u-s.u)*r.width,sy=(t.v-s.v)*r.height,tx=(u.u-s.u)*r.width,ty=(u.v-s.v)*r.height;
    const det=sx*ty-sy*tx;if(Math.abs(det)<1e-10)continue;
    const ux=(b.x-a.x)*width,uy=(b.y-a.y)*height,vx=(c.x-a.x)*width,vy=(c.y-a.y)*height;
    const A=(ux*ty-vx*sy)/det,B=(uy*ty-vy*sy)/det,C=(vx*sx-ux*tx)/det,D=(vy*sx-uy*tx)/det;
    const ix=r.x+s.u*r.width,iy=r.y+s.v*r.height;
    ctx.save();ctx.beginPath();ctx.moveTo(a.x*width,a.y*height);ctx.lineTo(b.x*width,b.y*height);ctx.lineTo(c.x*width,c.y*height);
    ctx.closePath();ctx.clip();ctx.transform(A,B,C,D,a.x*width-A*ix-C*iy,a.y*height-B*ix-D*iy);ctx.drawImage(image,0,0);ctx.restore();
  }
}
export function subdivide(mesh:PolygonArt,bone?:string):PolygonArt{
  const vertices=[...mesh.vertices],cache=new Map<string,number>();
  function midpoint(i:number,j:number){
    const key=[Math.min(i,j),Math.max(i,j)].join("-");if(cache.has(key))return cache.get(key)!;
    const a=vertices[i],b=vertices[j],p:ArtVertex={x:(a.x+b.x)/2,y:(a.y+b.y)/2,u:(a.u+b.u)/2,v:(a.v+b.v)/2};
    if(bone){
      const weights:Record<string,number>={};
      for(const vertex of [a,b])for(const [key,w] of Object.entries(vertex.weights??{[bone]:1}))weights[key]=(weights[key]??0)+w/2;
      p.weights=weights;
    }
    const n=vertices.push(p)-1;cache.set(key,n);return n;
  }
  const triangles:PolygonArt["triangles"]=[];
  for(const [a,b,c] of mesh.triangles){const ab=midpoint(a,b),bc=midpoint(b,c),ca=midpoint(c,a);triangles.push([a,ab,ca],[b,bc,ab],[c,ca,bc],[ab,bc,ca]);}
  return {vertices,triangles};
}
