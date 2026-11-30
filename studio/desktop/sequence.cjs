const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { png, write, imageInfo } = require("./files.cjs");

// Keep the old sheet at (0,0) so every other clip using it keeps its registered regions.
function assembleSequence(project, base, files, nativeImage) {
  if (!files.length || files.length > 256) throw Error("Choose 1 to 256 PNG frames.");
  const ordered = [...files].sort((a, b) =>
    path.basename(a).localeCompare(path.basename(b), "en", { numeric: true }),
  );
  const sources = [png(project.root, base), ...ordered].map((file) => {
    const bytes = fs.readFileSync(file),
      info = imageInfo(bytes);
    if (info.width > 8192 || info.height > 8192)
      throw Error("Frames and sheets must fit within 8192 pixels per side.");
    return { file, ...info };
  });
  const [original, first] = sources,
    cells = sources.slice(1);
  if (cells.some((c) => c.width !== first.width || c.height !== first.height))
    throw Error("Use a shared canvas size for all frames to preserve their registration.");
  const cols = Math.max(
    1,
    Math.min(
      cells.length,
      Math.floor(8192 / first.width),
      Math.max(Math.ceil(Math.sqrt(cells.length)), Math.floor(original.width / first.width)),
    ),
  );
  const width = Math.max(original.width, cols * first.width),
    height = original.height + Math.ceil(cells.length / cols) * first.height;
  if (height > 8192 || width * height > 32 * 1024 * 1024)
    throw Error("The packed sheet is too large. Use fewer or smaller frames.");
  const atlas = Buffer.alloc(width * height * 4);
  const regions = [];
  sources.forEach((item, index) => {
    const image = nativeImage.createFromBuffer(fs.readFileSync(item.file));
    if (image.isEmpty()) throw Error("Could not read " + path.basename(item.file));
    const pixels = image.toBitmap(),
      x = index ? ((index - 1) % cols) * first.width : 0,
      y = index ? original.height + Math.floor((index - 1) / cols) * first.height : 0;
    if (pixels.length !== item.width * item.height * 4)
      throw Error("Unsupported bitmap scale in " + path.basename(item.file));
    for (let row = 0; row < item.height; row++)
      pixels.copy(atlas, ((y + row) * width + x) * 4, row * item.width * 4, (row + 1) * item.width * 4);
    if (index) regions.push({ x, y, width: item.width, height: item.height });
  });
  const bytes = nativeImage.createFromBitmap(atlas, { width, height }).toPNG();
  const target =
    "art/" +
    path.parse(base).name.replace(/-sequence-[a-f0-9]{12}$/, "") +
    "-sequence-" +
    createHash("sha256").update(bytes).digest("hex").slice(0, 12) +
    ".png";
  project.import(ordered, nativeImage);
  write(png(project.root, target), bytes);
  return { target, regions, original: { x: 0, y: 0, width: original.width, height: original.height } };
}
module.exports = { assembleSequence };
