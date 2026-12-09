export type FontBakeInput = {
  base64: string;
  fontId: string;
  name: string;
  source: string;
  sourcePath?: string;
  starterId?: string;
  size: number;
  scale?: number;
  outline?: number;
  outlineColor?: string;
  shadow?: boolean;
};

export type BakedFontPayload = {
  fontId: string;
  pngBase64: string;
  meta: {
    version: 1;
    id: string;
    name: string;
    source: string;
    sourcePath?: string;
    starterId?: string;
    texture: string;
    size: number;
    scale: number;
    outline: number;
    outlineColor: string;
    shadow: boolean;
    glyphs: Record<string, { x: number; y: number; w: number; h: number }>;
  };
};

function decodeBase64(b64: string): Uint8Array {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

function roundUp(value: number, step: number): number {
  return Math.max(step, Math.ceil(value / step) * step);
}

/**
 * Bake a TrueType/OpenType font into a 2x high-DPI PNG glyph atlas + glyph map
 * compatible with `engine.ui.FontAtlas` using Chromium's native FontFace + Canvas2D.
 * Zero Python/Pillow runtime dependency required.
 */
export async function bakeFontInBrowser(input: FontBakeInput): Promise<BakedFontPayload> {
  const scale = Math.max(1, Math.round(input.scale ?? 2));
  const size = Math.max(8, Math.min(128, Math.round(input.size || 32)));
  const outline = Math.max(0, Math.min(8, Math.round(input.outline ?? 0)));
  const outlineColor = /^#[0-9a-fA-F]{6}$/.test(input.outlineColor ?? "") ? input.outlineColor! : "#141412";
  const shadow = Boolean(input.shadow);

  const family = `StudioBake_${input.fontId.replace(/[^a-z0-9]/gi, "_")}_${Date.now()}`;
  const bytes = decodeBase64(input.base64);
  const face = new FontFace(family, bytes.buffer as ArrayBuffer);
  await face.load();
  document.fonts.add(face);

  try {
    const px = size * scale;
    const strokePx = outline * scale;
    const shadowX = shadow ? scale : 0;
    const shadowY = shadow ? scale * 2 : 0;
    const padX = strokePx + Math.max(scale, shadowX);
    const padTop = strokePx + scale;
    const padBottom = strokePx + Math.max(scale, shadowY);

    const measureCanvas = document.createElement("canvas");
    const mctx = measureCanvas.getContext("2d");
    if (!mctx) throw Error("Could not initialize 2D canvas for font baking.");
    const fontCss = `${px}px "${family}", sans-serif`;
    mctx.font = fontCss;
    mctx.textBaseline = "alphabetic";

    const chars: string[] = [];
    for (let code = 32; code <= 126; code++) chars.push(String.fromCharCode(code));

    let maxAscent = Math.ceil(px * 0.82);
    let maxDescent = Math.ceil(px * 0.24);
    const advances = new Map<string, number>();

    for (const ch of chars) {
      const m = mctx.measureText(ch);
      if (Number.isFinite(m.actualBoundingBoxAscent) && m.actualBoundingBoxAscent > maxAscent) {
        maxAscent = Math.ceil(m.actualBoundingBoxAscent);
      }
      if (Number.isFinite(m.actualBoundingBoxDescent) && m.actualBoundingBoxDescent > maxDescent) {
        maxDescent = Math.ceil(m.actualBoundingBoxDescent);
      }
      const left = Math.max(0, Math.ceil(m.actualBoundingBoxLeft || 0));
      const right = Math.max(m.width, Math.ceil(m.actualBoundingBoxRight || 0));
      const rawW = Math.ceil(Math.max(m.width, left + right)) + padX * 2;
      advances.set(ch, roundUp(Math.max(scale * 4, rawW), scale));
    }

    const cellH = roundUp(maxAscent + maxDescent + padTop + padBottom, scale);
    const baselineY = padTop + maxAscent;
    const gap = scale * 2;
    const cols = 16;

    // Pack into rows of up to `cols` glyphs
    const rows: { chars: string[]; width: number }[] = [];
    for (let i = 0; i < chars.length; i += cols) {
      const slice = chars.slice(i, i + cols);
      const width = slice.reduce((acc, ch) => acc + (advances.get(ch) ?? scale * 8) + gap, gap);
      rows.push({ chars: slice, width });
    }

    const atlasW = roundUp(Math.max(...rows.map(r => r.width)), scale);
    const atlasH = roundUp(rows.length * (cellH + gap) + gap, scale);

    const canvas = document.createElement("canvas");
    canvas.width = atlasW;
    canvas.height = atlasH;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw Error("Could not initialize atlas canvas for font baking.");
    ctx.clearRect(0, 0, atlasW, atlasH);
    ctx.font = fontCss;
    ctx.textBaseline = "alphabetic";
    ctx.lineJoin = "round";
    ctx.lineCap = "round";

    const glyphs: Record<string, { x: number; y: number; w: number; h: number }> = {};
    let y = gap;
    for (const row of rows) {
      let x = gap;
      for (const ch of row.chars) {
        const w = advances.get(ch) ?? scale * 8;
        const m = ctx.measureText(ch);
        const leftOverflow = Math.max(0, Math.ceil(m.actualBoundingBoxLeft || 0));
        const drawX = x + padX + leftOverflow;
        const drawY = y + baselineY;

        if (ch !== " ") {
          if (shadow) {
            ctx.save();
            ctx.fillStyle = "rgba(0, 0, 0, 0.58)";
            ctx.fillText(ch, drawX + shadowX, drawY + shadowY);
            ctx.restore();
          }
          if (strokePx > 0) {
            ctx.save();
            ctx.strokeStyle = outlineColor;
            ctx.lineWidth = strokePx * 2;
            ctx.strokeText(ch, drawX, drawY);
            ctx.restore();
          }
          ctx.fillStyle = "#ffffff";
          ctx.fillText(ch, drawX, drawY);
        }

        glyphs[ch] = { x, y, w, h: cellH };
        x += w + gap;
      }
      y += cellH + gap;
    }

    const dataUrl = canvas.toDataURL("image/png");
    const pngBase64 = dataUrl.replace(/^data:image\/png;base64,/, "");

    return {
      fontId: input.fontId,
      pngBase64,
      meta: {
        version: 1,
        id: input.fontId,
        name: input.name,
        source: input.source,
        ...(input.sourcePath ? { sourcePath: input.sourcePath } : {}),
        ...(input.starterId ? { starterId: input.starterId } : {}),
        texture: `fonts/${input.fontId}.png`,
        size,
        scale,
        outline,
        outlineColor,
        shadow,
        glyphs,
      },
    };
  } finally {
    document.fonts.delete(face);
  }
}
