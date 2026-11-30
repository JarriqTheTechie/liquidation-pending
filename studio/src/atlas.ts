import type { Region } from "./data";

// A smooth drawImage can read adjacent atlas texels. Isolate each source rectangle
// before filtering it, and reuse the cropped canvas while its image is alive.
const cropped = new WeakMap<HTMLImageElement, Map<string, HTMLCanvasElement>>();
export function drawRegion(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  rect: Region | undefined,
  x: number,
  y: number,
  w: number,
  h: number,
) {
  if (!rect || (rect.x === 0 && rect.y === 0 && rect.width === image.width && rect.height === image.height)) {
    ctx.drawImage(image, x, y, w, h);
    return;
  }
  if (/\.svg(?:[?#]|$)/i.test(image.src)) {
    // Let Chromium paint the SVG at the destination transform, including sheet crops.
    ctx.save();
    ctx.beginPath();
    ctx.rect(x,y,w,h);
    ctx.clip();
    ctx.drawImage(image, x - rect.x*w/rect.width, y - rect.y*h/rect.height,
      image.width*w/rect.width, image.height*h/rect.height);
    ctx.restore();
    return;
  }
  if (!ctx.imageSmoothingEnabled) {
    ctx.drawImage(image, rect.x, rect.y, rect.width, rect.height, x, y, w, h);
    return;
  }
  let cells = cropped.get(image);
  if (!cells) {
    cells = new Map();
    cropped.set(image, cells);
  }
  const key = [rect.x, rect.y, rect.width, rect.height].join("/");
  let cell = cells.get(key);
  if (!cell) {
    cell = document.createElement("canvas");
    cell.width = rect.width;
    cell.height = rect.height;
    cell
      .getContext("2d")!
      .drawImage(image, rect.x, rect.y, rect.width, rect.height, 0, 0, rect.width, rect.height);
    cells.set(key, cell);
  }
  ctx.drawImage(cell, x, y, w, h);
}
