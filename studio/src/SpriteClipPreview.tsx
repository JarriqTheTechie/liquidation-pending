import {useEffect,useLayoutEffect,useRef,useState} from "react";
import {loadImage,type Region} from "./data";
import {PreviewZoomControls,usePreviewZoom} from "./PreviewZoom";

type Size = Pick<Region, "width" | "height">;
type Props = {
  src?: string;
  region?: Region;
  previous?: Region;
  bounds?: Size;
  smooth: boolean;
  flipX?: boolean;
  flipY?: boolean;
};

export function SpriteClipPreview({src,region,previous,bounds,smooth,flipX,flipY}: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const zoom = usePreviewZoom(canvas, true);
  const {factor,x,y} = zoom.camera;
  const [size, setSize] = useState({width: 1, height: 1, density: 1});
  const [loaded, setLoaded] = useState<{src: string; image: HTMLImageElement}>();

  useLayoutEffect(() => {
    const element = viewport.current!;
    function resize({width,height}: Size) {
      if (width <= 0 || height <= 0) return;
      const density = window.devicePixelRatio;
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
    const fitWidth = Math.max(frame.width, bounds?.width ?? 0, previous?.width ?? 0, 1);
    const fitHeight = Math.max(frame.height, bounds?.height ?? 0, previous?.height ?? 0, 1);
    const scale = Math.min(Math.max(1, width - 28 * density) / fitWidth, Math.max(1, height - 28 * density) / fitHeight) * factor;
    context.imageSmoothingEnabled = smooth;
    context.translate(width / 2 + x * density, height / 2 + y * density);
    context.scale(flipX ? -scale : scale, flipY ? -scale : scale);
    const draw = (crop: Region, alpha: number) => {
      if (crop.width <= 0 || crop.height <= 0) return;
      context.globalAlpha = alpha;
      context.drawImage(image, crop.x, crop.y, crop.width, crop.height, -crop.width / 2, -crop.height / 2, crop.width, crop.height);
    };
    if (previous) draw(previous, .32);
    draw(frame, 1);
  }, [src,loaded,size,region,previous,bounds,smooth,flipX,flipY,factor,x,y]);

  return <div className="animation-stage-sprite">
    <div ref={viewport} className="sprite-preview-region" role="img" aria-label="Sprite clip preview">
      <canvas ref={canvas} width={size.width} height={size.height} aria-hidden="true" {...zoom.bind}
        style={{cursor:zoom.dragging?"grabbing":factor>1?"grab":"default"}}/>
    </div>
    <PreviewZoomControls zoom={zoom}/>
  </div>;
}
