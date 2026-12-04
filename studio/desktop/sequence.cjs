const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { png, artwork, write, imageInfo } = require("./files.cjs");

const maxSheetSide = 8192;

function sequenceLayout(original, frame, count) {
  let best;
  const maxColumns = Math.min(count, Math.floor(maxSheetSide / frame.width));
  for (let columns = 1; columns <= maxColumns; columns++) {
    const width = Math.max(original.width, columns * frame.width);
    const height = original.height + Math.ceil(count / columns) * frame.height;
    if (height > maxSheetSide) continue;
    const area = width * height;
    if (!best || area < best.area || (area === best.area && Math.max(width, height) < Math.max(best.width, best.height)))
      best = { columns, width, height, area };
  }
  return best;
}

const regionKey = ({ x, y, width, height }) => [x, y, width, height].join(",");

function compactLayout(original, cells, selection) {
  if (!selection) return;
  const { region, clips, clip, initialClip, keepClipOnCountChange } = selection;
  const keepSelected = keepClipOnCountChange && clips[clip]?.length !== cells.length;
  const retainedClips = Object.entries(clips).filter(([name]) => keepSelected || name !== clip);
  const originalRegion = region ?? (initialClip ? undefined :
    { x: 0, y: 0, width: original.width, height: original.height });
  const retained = [...new Map([originalRegion, ...retainedClips.flatMap(([, frames]) => frames)]
    .filter(Boolean).map(frame => [regionKey(frame), frame])).values()];
  for (const frame of retained) {
    if (![frame.x, frame.y, frame.width, frame.height].every(Number.isInteger) ||
        frame.x<0 || frame.y<0 || frame.width<1 || frame.height<1 ||
        frame.x+frame.width>original.width || frame.y+frame.height>original.height)
      throw Error("A frame in another clip is outside the existing sheet. Fix that clip before importing.");
  }
  const items = [
    ...cells.map((frame, index) => ({ width: frame.width, height: frame.height, index })),
    ...retained.map((crop, index) => ({ width: crop.width, height: crop.height, index: cells.length + index })),
  ].sort((a,b) => b.height-a.height || b.width-a.width);
  const widths = new Set([maxSheetSide, original.width, Math.max(...items.map(item=>item.width))]);
  for (let width = cells[0].width; width <= maxSheetSide; width += cells[0].width) widths.add(width);
  let best;
  for (const limit of widths) {
    if (items[0].width > limit || items.some(item=>item.width>limit)) continue;
    const shelves = [];
    const placements = [];
    let width=0, height=0;
    for (const item of items) {
      let shelf = shelves.find(row=>row.width+item.width<=limit);
      if (!shelf) {
        shelf = { y:height, width:0 };
        shelves.push(shelf);
        height += item.height;
        if (height>maxSheetSide) break;
      }
      placements[item.index] = { x:shelf.width, y:shelf.y, width:item.width, height:item.height };
      shelf.width += item.width;
      width = Math.max(width,shelf.width);
    }
    if (height<=maxSheetSide && (!best || width*height<best.width*best.height))
      best = { width, height, placements };
  }
  if (!best) return;
  const regions = best.placements.slice(0,cells.length);
  const relocations = Object.fromEntries(retained.map((crop,index)=>[
    regionKey(crop), best.placements[cells.length+index],
  ]));
  return {
    width:best.width, height:best.height, regions, relocations, retained,
    originalRegion:originalRegion ? relocations[regionKey(originalRegion)] : regions[0],
  };
}

function assembleSequence(project, base, files, nativeImage, selection, sheetCell, basePng) {
  if (!files.length || files.length > 256) throw Error("Choose 1 to 256 PNG frames.");
  const ordered = [...files].sort((a, b) =>
    path.basename(a).localeCompare(path.basename(b), "en", { numeric: true }),
  );
  const sources = [artwork(project.root, base), ...ordered].map((file, index) => {
    const bytes = index === 0 && basePng ? basePng : fs.readFileSync(file),
      info = imageInfo(bytes);
    if (info.width > maxSheetSide || info.height > maxSheetSide)
      throw Error("Frames and sheets must fit within 8192 pixels per side.");
    return { file, ...info };
  });
  const [original, source] = sources;
  let cells = sources.slice(1);
  if (sheetCell) {
    const {width, height} = sheetCell;
    if (ordered.length !== 1 || ![width,height].every(value=>Number.isInteger(value) && value>0) ||
        source.width % width || source.height % height)
      throw Error("Choose cell dimensions that divide the sprite sheet into whole frames.");
    const columns = source.width/width, count = columns*source.height/height;
    if (count > 256) throw Error("A single imported clip supports up to 256 frames.");
    cells = Array.from({length:count}, (_, index)=>({
      x:(index%columns)*width, y:Math.floor(index/columns)*height, width, height,
    }));
  }
  const first = cells[0];
  if (cells.some((c) => c.width !== first.width || c.height !== first.height))
    throw Error("Use a shared canvas size for all frames to preserve their registration.");
  // Keep existing coordinates when the whole sheet fits. Otherwise retain only the regions the sprite still uses.
  const layout = sequenceLayout(original, first, cells.length);
  const compact = layout ? undefined : compactLayout(original,cells,selection);
  const packed = layout ?? compact;
  if (!packed) throw Error("The new frames and remaining clips cannot fit on one 8192 × 8192 sheet. Use fewer or smaller frames.");
  const { width, height } = packed;
  const atlas = Buffer.alloc(width * height * 4);
  function bitmap(item) {
    const image = nativeImage.createFromBuffer(item === original && basePng ? basePng : fs.readFileSync(item.file));
    if (image.isEmpty()) throw Error("Could not read " + path.basename(item.file));
    const pixels = image.toBitmap();
    if (pixels.length !== item.width * item.height * 4)
      throw Error("Unsupported bitmap scale in " + path.basename(item.file));
    return pixels;
  }
  function blit(pixels, stride, crop, destination) {
    for (let row=0; row<crop.height; row++) {
      const start = ((crop.y+row)*stride+crop.x)*4;
      pixels.copy(atlas, ((destination.y+row)*width+destination.x)*4, start, start+crop.width*4);
    }
  }
  const oldRegion = { x:0, y:0, width:original.width, height:original.height };
  const regions = compact?.regions ?? cells.map((item,index)=>({
    x:(index%layout.columns)*item.width, y:original.height+Math.floor(index/layout.columns)*item.height,
    width:item.width, height:item.height,
  }));
  if (compact) {
    const pixels = bitmap(original);
    for (const crop of compact.retained) blit(pixels,original.width,crop,compact.relocations[regionKey(crop)]);
  } else {
    blit(bitmap(original),original.width,oldRegion,oldRegion);
  }
  if (sheetCell) {
    const pixels = bitmap(source);
    cells.forEach((cell,index)=>blit(pixels,source.width,cell,regions[index]));
  } else {
    cells.forEach((item,index)=>blit(bitmap(item),item.width,
      { x:0, y:0, width:item.width, height:item.height },regions[index]));
  }
  const bytes = nativeImage.createFromBitmap(atlas, { width, height }).toPNG();
  const target =
    "art/" +
    path.parse(base).name.replace(/-sequence-[a-f0-9]{12}$/, "") +
    "-sequence-" +
    createHash("sha256").update(bytes).digest("hex").slice(0, 12) +
    ".png";
  project.import(ordered, nativeImage);
  write(png(project.root, target), bytes);
  return { target, regions, original:compact?.originalRegion ?? oldRegion, relocations:compact?.relocations };
}
function importDrawings(project,files,nativeImage) {
  const ordered=[...files].sort((a,b)=>path.basename(a).localeCompare(path.basename(b),"en",{numeric:true}));
  const dimensions=ordered.map(file=>{
    if(path.extname(file).toLowerCase()!==".png")throw Error("Choose PNG drawings.");
    const {width,height}=imageInfo(fs.readFileSync(file));
    return {x:0,y:0,width,height};
  });
  // Import one drawing at a time so a long sequence never requires one giant bitmap.
  const sources=ordered.map(file=>project.import([file],nativeImage)[0]);
  return {regions:dimensions,sources};
}
module.exports = { assembleSequence, importDrawings };
