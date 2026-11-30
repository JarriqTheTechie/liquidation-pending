const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { imageInfo } = require('./files.cjs');

const maxReferences = 6;
const maxBytes = 12 * 1024 * 1024;
const maxTotal = 32 * 1024 * 1024;
const maxPixels = 12 * 1024 * 1024;

function dimensions(bytes, type) {
  if (type === 'png') return imageInfo(bytes);
  if (type === 'jpeg' && bytes.readUInt16BE(0) === 0xffd8) {
    let offset = 2;
    while (offset + 4 < bytes.length && bytes[offset++] === 0xff) {
      while (bytes[offset] === 0xff) offset++;
      const marker = bytes[offset++];
      if (marker === 0xda || marker === 0xd9 || offset + 2 > bytes.length) break;
      const length = bytes.readUInt16BE(offset);
      if (length < 2 || offset + length > bytes.length) break;
      if ([0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf].includes(marker) && length >= 8)
        return {width: bytes.readUInt16BE(offset + 5), height: bytes.readUInt16BE(offset + 3)};
      offset += length;
    }
  }
  if (type === 'webp' && bytes.toString('ascii',0,4) === 'RIFF' && bytes.toString('ascii',8,12) === 'WEBP' &&
      bytes.readUInt32LE(4) + 8 === bytes.length) {
    let offset = 12;
    while (offset + 8 <= bytes.length) {
      const tag = bytes.toString('ascii',offset,offset+4);
      const length = bytes.readUInt32LE(offset+4);
      offset += 8;
      if (length > bytes.length-offset) break;
      if (tag === 'VP8X' && length >= 10)
        return {width: 1+bytes.readUIntLE(offset+4,3), height: 1+bytes.readUIntLE(offset+7,3)};
      if (tag === 'VP8L' && length >= 5 && bytes[offset] === 0x2f) {
        const size = bytes.readUInt32LE(offset+1);
        return {width: (size & 0x3fff)+1, height: ((size >>> 14) & 0x3fff)+1};
      }
      if (tag === 'VP8 ' && length >= 10 && bytes.readUIntBE(offset+3,3) === 0x9d012a)
        return {width: bytes.readUInt16LE(offset+6) & 0x3fff, height: bytes.readUInt16LE(offset+8) & 0x3fff};
      offset += length + (length & 1);
    }
  }
  throw Error('The reference contents do not match its image format.');
}

function checkSize({width, height}) {
  if (!width || !height || width > 8192 || height > 8192 || width * height > maxPixels)
    throw Error('References must fit within 8,192 pixels per side and 12 megapixels.');
}

// Electron's nativeImage backend varies by platform. Chromium's image decoder
// supplies the first frame for WebP on installations that only decode PNG/JPEG natively.
async function decodePreview(bytes, type='image/webp') {
  const { BrowserWindow } = require('electron');
  const view = new BrowserWindow({show:false,webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false}});
  try {
    await view.loadURL('data:text/html,' + encodeURIComponent('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data: blob:">'));
    const uri = 'data:'+type+';base64,' + bytes.toString('base64');
    const output = await view.webContents.executeJavaScript(`(async () => {
      const image = new Image();
      image.src = ${JSON.stringify(uri)};
      await image.decode();
      const canvas = document.createElement('canvas');
      canvas.width = image.naturalWidth;
      canvas.height = image.naturalHeight;
      if (!canvas.width || !canvas.height || canvas.width > 8192 || canvas.height > 8192 || canvas.width * canvas.height > ${maxPixels})
        throw Error('Invalid reference dimensions.');
      canvas.getContext('2d').drawImage(image, 0, 0);
      return canvas.toDataURL('image/png').split(',')[1];
    })()`);
    return Buffer.from(output,'base64');
  } finally {
    view.destroy();
  }
}

async function loadReferences(paths, nativeImage, preservePng=false) {
  if (!Array.isArray(paths) || paths.length > maxReferences)
    throw Error('Choose up to six reference images per request.');
  let total = 0;
  const results = [];
  for (const filename of paths) {
    if (typeof filename !== 'string' || !path.isAbsolute(filename)) throw Error('Choose a local reference image.');
    const type = ({'.png':'png','.jpeg':'jpeg','.jpg':'jpeg','.webp':'webp'})[path.extname(filename).toLowerCase()];
    if (!type) throw Error('Choose PNG, JPEG, or WebP reference images.');
    const fd = fs.openSync(filename,'r');
    let bytes;
    try {
      const stat = fs.fstatSync(fd);
      total += stat.size;
      if (!stat.isFile() || stat.size < 12 || stat.size > maxBytes || total > maxTotal)
        throw Error('Each reference must be a readable image up to 12 MB, with up to 32 MB per request.');
      bytes = Buffer.alloc(stat.size);
      let count = 0;
      while (count < bytes.length) {
        const read = fs.readSync(fd,bytes,count,bytes.length-count,null);
        if (!read) throw Error('The reference changed during import.');
        count += read;
      }
    } finally {
      fs.closeSync(fd);
    }
    checkSize(dimensions(bytes,type));
    const source = nativeImage.createFromBuffer(bytes);
    let normalized;
    if (!source.isEmpty()) normalized = preservePng && type === 'png' ? bytes : source.toPNG();
    else if (type === 'webp') normalized = await decodePreview(bytes);
    else throw Error('The reference could not be decoded.');
    const {width,height} = imageInfo(normalized);
    checkSize({width,height});
    if (normalized.length > maxBytes) throw Error('The decoded reference exceeds 12 MB. Resize it before importing.');
    const id = createHash('sha256').update(normalized).digest('hex');
    results.push({bytes:normalized,record:{id,sourceSha256:createHash('sha256').update(bytes).digest('hex'),
      name:path.basename(filename),file:'.studio/request-refs/'+id+'.png',width,height}});
  }
  return results;
}

module.exports = { maxReferences, maxTotal, loadReferences, decodePreview, dimensions };
