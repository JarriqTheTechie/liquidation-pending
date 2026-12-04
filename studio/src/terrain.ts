import {tilePalette,type Tile,type XY} from "./data";

export const terrainNeighbors=[
  {label:"North",x:0,y:-1,bit:1},{label:"East",x:1,y:0,bit:2},
  {label:"South",x:0,y:1,bit:4},{label:"West",x:-1,y:0,bit:8},
] as const;

/** Reconnect painted cells and their old neighbors after a paint or erase operation. */
export function connectTerrain(rows:number[][],tiles:Tile[],edited:XY[]) {
  const width=rows[0]?.length??0,affected=new Set<number>();
  function mark(x:number,y:number){if(x>=0&&x<width&&y>=0&&y<rows.length)affected.add(y*width+x);}
  for(const {x,y} of edited){
    mark(x,y);
    for(const delta of terrainNeighbors)mark(x+delta.x,y+delta.y);
  }
  const variants=new Map<string,number[]>();
  const palette=tilePalette(tiles);
  palette.forEach((tile,id)=>{
    if(!tile.terrain)return;
    const group=variants.get(tile.terrain)??[];
    group.push(id);variants.set(tile.terrain,group);
  });
  for(const cell of affected){
    const x=cell%width,y=Math.floor(cell/width),id=rows[y][x],terrain=palette.get(id)?.terrain;
    if(!terrain)continue;
    let mask=0;
    for(const delta of terrainNeighbors)if(palette.get(rows[y+delta.y]?.[x+delta.x])?.terrain===terrain)mask|=delta.bit;
    // Favor the current variant on ties so incomplete palettes remain stable.
    function distance(candidate:number){
      const difference=(palette.get(candidate)!.connections??0)^mask;
      return terrainNeighbors.reduce((score,{bit})=>score+Number((difference&bit)!==0),0);
    }
    let best=id,score=distance(id);
    for(const candidate of variants.get(terrain)??[]){
      const error=distance(candidate);
      if(error<score){best=candidate;score=error;if(!score)break;}
    }
    rows[y][x]=best;
  }
}
