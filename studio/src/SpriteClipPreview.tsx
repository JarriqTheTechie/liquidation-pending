import {useEffect,useLayoutEffect,useRef,useState} from "react";
import {loadImage,type ClipFrame,type Region,type XY} from "./data";
import {PreviewZoomControls,usePreviewZoom} from "./PreviewZoom";

type Size = Pick<Region, "width" | "height">;
type RegisteredBounds=Size&{left?:number;right?:number;top?:number;bottom?:number};
export function registeredBounds(frames:ClipFrame[],pivot?:XY):RegisteredBounds{
  let left=0,right=0,top=0,bottom=0;
  for(const frame of frames){
    const x=frame.pivot?.x??pivot?.x??.5,y=frame.pivot?.y??pivot?.y??.5;
    left=Math.max(left,frame.region.width*x);right=Math.max(right,frame.region.width*(1-x));
    top=Math.max(top,frame.region.height*y);bottom=Math.max(bottom,frame.region.height*(1-y));
  }
  return {width:left+right,height:top+bottom,left,right,top,bottom};
}
type Props = {
  src?: string;
  region?: Region;
  previous?: Region;
  previousSrc?: string;
  previousPivot?: XY;
  pivot?: XY;
  bounds?: RegisteredBounds;
  smooth: boolean;
  flipX?: boolean;
  flipY?: boolean;
};

export function SpriteClipPreview({src,region,previous,previousSrc,previousPivot,pivot,bounds,smooth,flipX,flipY}: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const zoom = usePreviewZoom(canvas, true);
  const {factor,x,y} = zoom.camera;
  const [size, setSize] = useState({width: 1, height: 1, density: 1});
  const [loaded, setLoaded] = useState<{src: string; image: HTMLImageElement}>();
  const [onion, setOnion] = useState<{src:string;image:HTMLImageElement}>();
  useEffect(() => {
    if (!previous || !previousSrc || previousSrc === src) return;
    let current=true;
    loadImage(previousSrc).then(image=>{if(current)setOnion({src:previousSrc,image});}).catch(()=>{});
    return ()=>{current=false;};
  },[previous,previousSrc,src]);

  useLayoutEffect(() => {
    const element = viewport.current!;
    function resize({width,height}: Size) {
      if (width <= 0 || height <= 0) return;
      const density = element.ownerDocument.defaultView?.devicePixelRatio ?? 1;
      const pixels = {width: Math.max(1, Math.round(width * density)), height: Math.max(1, Math.round(height * density)), density};
      setSize(prior => prior.width === pixels.width && prior.height === pixels.height && prior.density === density ? prior : pixels);
    }
    resize(element.getBoundingClientRect());
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect));
    observer.observe(element, {box: "device-pixel-content-box"});
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!src) return;
    let current = true;
    loadImage(src).then(image => { if (current) setLoaded({src,image}); }).catch(() => {});
    return () => { current = false; };
  }, [src]);

  useLayoutEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const {width,height,density} = size;
    context.resetTransform();
    context.clearRect(0, 0, width, height);
    if (!loaded || loaded.src !== src) return;
    const {image} = loaded;
    const frame = region ?? {x: 0, y: 0, width: image.naturalWidth, height: image.naturalHeight};
    const left=bounds?.left??Math.max(frame.width*(pivot?.x??.5),(previous?.width??0)*(previousPivot?.x??.5));
    const right=bounds?.right??Math.max(frame.width*(1-(pivot?.x??.5)),(previous?.width??0)*(1-(previousPivot?.x??.5)));
    const top=bounds?.top??Math.max(frame.height*(pivot?.y??.5),(previous?.height??0)*(previousPivot?.y??.5));
    const bottom=bounds?.bottom??Math.max(frame.height*(1-(pivot?.y??.5)),(previous?.height??0)*(1-(previousPivot?.y??.5)));
    const fitWidth = Math.max(left+right, bounds?.width ?? 0, 1);
    const fitHeight = Math.max(top+bottom, bounds?.height ?? 0, 1);
    const scale = Math.min(Math.max(1, width - 28 * density) / fitWidth, Math.max(1, height - 28 * density) / fitHeight) * factor;
    context.imageSmoothingEnabled = smooth;
    context.translate(width / 2 + x * density, height / 2 + y * density);
    context.scale(flipX ? -scale : scale, flipY ? -scale : scale);
    context.translate((left-right)/2,(top-bottom)/2);
    const draw = (picture: HTMLImageElement, crop: Region, anchor: XY|undefined, alpha: number) => {
      if (crop.width <= 0 || crop.height <= 0) return;
      context.globalAlpha = alpha;
      context.drawImage(picture, crop.x, crop.y, crop.width, crop.height, -crop.width*(anchor?.x??.5), -crop.height*(anchor?.y??.5), crop.width, crop.height);
    };
    const prior=!previousSrc || previousSrc===src ? image : onion?.src===previousSrc ? onion.image : undefined;
    if (previous && prior) draw(prior, previous, previousPivot, .32);
    draw(image, frame, pivot, 1);
  }, [src,loaded,size,region,previous,previousSrc,onion,pivot,previousPivot,bounds,smooth,flipX,flipY,factor,x,y]);

  return <div className="animation-stage-sprite">
    <div ref={viewport} className="sprite-preview-region" role="img" aria-label="Sprite clip preview">
      <canvas ref={canvas} width={size.width} height={size.height} aria-hidden="true" {...zoom.bind}
        style={{cursor:zoom.dragging?"grabbing":factor>1?"grab":"default"}}/>
    </div>
    <PreviewZoomControls zoom={zoom}/>
  </div>;
}
