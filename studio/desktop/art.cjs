const fs = require('node:fs');
const path = require('node:path');
const { isDeepStrictEqual } = require('node:util');
const { randomUUID, createHash } = require('node:crypto');
const { inside, write, read, json, png, artwork, artworkInfo, targetName } = require('./files.cjs');
const { isVector, checksum, inspectVectors } = require('./vector.cjs');
const { vectorDraft, schema } = require('./vector-draft.cjs');
const { maxReferences, maxTotal, loadReferences, decodePreview } = require('./art-references.cjs');
const {artPolicy,directionReferences,assertReferences,addDirection,removeDirection} = require('./art-direction.cjs');
const starter = {
  id: 'bellhop',
  name: 'Bellhop pixel art',
  direction:
    'Warm, readable rooftop pixel art. Simple silhouettes, hand-set clusters, old terracotta roofs and airy cloud banks.',
  palette: '#243641, #9c5042, #de8155, #ffd97d, #fff6cf, #7da7a3',
  scale: '16–32 px game sprites; nearest-neighbor pixels',
  outline: 'One dark slate pixel along the silhouette',
  shading: 'Upper-left warm light, three bands of value',
  references: [],
};
const fields = ['name', 'direction', 'palette', 'scale', 'outline', 'shading'];
function draftPlacement(value) {
  if (!value || typeof value.room !== 'string' || !value.room) return undefined;
  const {kind, room, entity, source} = value;
  if (kind === 'sprite' || kind === 'background') return {kind, room};
  if (kind === 'replace-sprite' && typeof entity === 'string' && entity && typeof source === 'string' && source)
    return {kind, room, entity, source};
}
const depot = {
  id: 'depot', name: 'Overhead depot pixel art',
  direction: 'Top-down orthographic game art. Clear walkable floors, equipment silhouettes and readable entrances.',
  palette: '#162735, #38525b, #69948e, #b5cdac, #e9b66c, #e4e3c6',
  scale: '16–32 px, crisp game pixels', outline: 'Dark outlines around interactive props',
  shading: 'Soft upper-left lighting, limited values', references: [],
};
const watercolor = {
  id: 'ink-and-watercolor', name: 'Ink and watercolor',
  direction: 'Expressive ink contours and translucent pigment washes with clear, readable silhouettes.',
  palette: 'Mineral blues, warm ochre and deep ink', scale: 'High-resolution painted artwork',
  outline: 'Selective fine pen contours', shading: 'Broad layered washes', references: [],
};
const promptDriven = {
  id: 'prompt-driven', name: 'Prompt and references',
  direction: 'Follow the artwork request and its references.',
  palette: '', scale: '', outline: '', shading: '', references: [],
};
function artProfile(root) {
  return read(path.join(root, 'game.json'), {}).artProfile ?? 'pixel-art';
}
const deco = {
  id:'orbital-deco', name:'Orbital Deco', direction:'Geometric Art Deco silhouettes, radial motifs, stepped brass borders.',
  palette:'Midnight blue, brass, vermilion and jade', scale:'SVG world artwork', outline:'Confident geometric contours',
  shading:'Solid fills and linear gradients', references:[],
};
const harbour = {
  id:'nassau-ink',name:'Illustrated Nassau',direction:'Warm Bahamian streets and harbour life in an elevated three-quarter view. Follow the attached project references for character proportions, storefront silhouettes, line weight and colour.',
  palette:'Coral, marigold, turquoise, limestone and navy ink',scale:'High-resolution scalable vectors',
  outline:'Hand-inked contours',shading:'Warm sunlight and shaped, colourful shadows',references:[],
};
function resizeArtwork(nativeImage, image, width, height, profile) {
  const source = image.getSize();
  if (source.width === width && source.height === height) return image;
  if (profile !== 'pixel-art') return image.resize({width, height, quality: 'best'});
  // Electron's resize quality presets all interpolate. Copy BGRA pixels to preserve the palette.
  const input = image.toBitmap();
  const output = Buffer.allocUnsafe(width * height * 4);
  const columns = Array.from({length: width}, (_, x) => Math.floor((x + 0.5) * source.width / width) * 4);
  for (let y = 0; y < height; y++) {
    const row = Math.floor((y + 0.5) * source.height / height) * source.width * 4;
    for (let x = 0; x < width; x++)
      output.writeUInt32LE(input.readUInt32LE(row + columns[x]), (y * width + x) * 4);
  }
  return nativeImage.createFromBitmap(output, {width, height});
}
class ArtStore {
  constructor(root, libraryRoot, url, client, starterId = 'bellhop') {
    this.root = root;
    this.libraryRoot = libraryRoot;
    this.url = url;
    this.client = client;
    fs.mkdirSync(libraryRoot, { recursive: true });
    this.libraryFile = path.join(libraryRoot, 'styles.json');
    this.file = inside(root, '.studio/art.json');
    const profile=artProfile(root);
    const groundedPainted = profile === 'hand-painted' &&
      read(path.join(root, 'game.json'), {}).fighterRules === 'grounded';
    const initial = groundedPainted ? promptDriven : starterId==='adventure' && artPolicy(root) ? harbour : profile==='vector' ? deco : profile === 'hand-painted' ? watercolor : starterId === 'depot' ? depot : starter;
    const library = read(this.libraryFile, []);
    const additions = [starter, depot, watercolor, deco,...(initial===harbour?[harbour]:[])].filter(preset => !library.some(s => s.id === preset.id));
    if (additions.length) json(this.libraryFile, [...library, ...additions]);
    if (!fs.existsSync(this.file))
      json(this.file, {
        styles: structuredClone(groundedPainted ? [initial, watercolor] : [initial]),
        versions: [],
        active: {},
        defaults: { model: '', effort: '', styleId: initial.id },
      });
    else if (groundedPainted) {
      const state = read(this.file);
      if (state.styles.some(style => style.id === promptDriven.id)) return;
      // Switch projects that still have the original factory settings.
      if (isDeepStrictEqual(state.styles, [watercolor]) &&
          isDeepStrictEqual(state.defaults, {model: '', effort: '', styleId: watercolor.id}))
        state.defaults.styleId = promptDriven.id;
      state.styles.push(structuredClone(promptDriven));
      json(this.file, state);
    }
  }
  state() {
    const state = read(this.file);
    if (!state.styles.some(style => style.id === promptDriven.id))
      state.styles.push(structuredClone(promptDriven));
    return state;
  }
  version(row) {
    return { ...row, url: this.url(row.file),
      ...(row.sourceFile ? {sourceURL: this.url(row.sourceFile)} : {}),
      requestReferences: (row.requestReferences || []).map(ref => ({...ref,url:this.url(ref.file)})) };
  }
  async describe() {
    let models = [],
      issue = null;
    try {
      models = await this.client.models();
      const policy=artPolicy(this.root);
      if (policy) models=models.filter(m=>m.id===policy.model && m.efforts.includes(policy.effort))
        .map(m=>({...m,defaultEffort:policy.effort,efforts:[policy.effort]}));
    } catch (e) {
      issue = e.message;
    }
    return { ...this.catalog(), models, issue };
  }
  catalog() {
    const state = this.state();
    const policy=artPolicy(this.root);
    return {
      ...state,
      styleReferenceURLs: Object.fromEntries(state.styles.flatMap(style =>
        (style.references || []).map(file => [file, this.url(file)]))),
      ...(policy ? {defaults:{...state.defaults,model:policy.model,effort:policy.effort},
        directionReferences:this.gallery()} : {}),
      requestReferences: (state.requestReferences || []).map(ref => ({...ref,url:this.url(ref.file)})),
      versions: state.versions.map((row) => this.version(row)),
      library: read(this.libraryFile),
      models: [],
      issue: null,
    };
  }
  gallery() {
    return directionReferences(this.root).map(row=>({...row,url:this.url(row.file)}));
  }
  async addDirection(paths,nativeImage) {
    if (!artPolicy(this.root)) throw Error('This project has no shared art direction.');
    await addDirection(this.root,paths,nativeImage);
    return this.gallery();
  }
  removeDirection(payload) {
    if (!artPolicy(this.root)) throw Error('This project has no shared art direction.');
    removeDirection(this.root,payload);
    return this.gallery();
  }
  saveStyle(input) {
    const style = { id: input.id || randomUUID(), references: [] };
    if (typeof style.id !== 'string' || !input.name?.trim()) throw new Error('A preset needs a name.');
    for (const field of fields)
      style[field] = Array.isArray(input[field]) ? input[field].join(', ') : String(input[field] || '');
    for (const ref of input.references || []) {
      const bytes = fs.readFileSync(artwork(this.root, ref));
      artworkInfo(bytes,ref);
      const name = checksum(bytes) + path.extname(ref).toLowerCase();
      write(inside(this.libraryRoot, 'references/' + name), bytes);
      style.references.push('references/' + name);
    }
    const library = read(this.libraryFile);
    json(this.libraryFile, [...library.filter((s) => s.id !== style.id), style]);
    return this.useStyle(style.id);
  }
  useStyle(id) {
    const preset = read(this.libraryFile).find((s) => s.id === id);
    if (!preset) throw new Error('Unknown library preset.');
    const refs = preset.references.map((ref) => {
      const dest = '.studio/style-refs/' + path.basename(ref);
      write(artwork(this.root, dest), fs.readFileSync(artwork(this.libraryRoot, ref)));
      return dest;
    });
    const state = this.state(),
      style = { ...preset, references: refs };
    state.styles = [...state.styles.filter((s) => s.id !== id), style];
    json(this.file, state);
    return style;
  }
  defaults(payload) {
    const s = this.state();
    const policy=artPolicy(this.root);
    s.defaults = {
      model: policy?.model || String(payload.model || ''),
      effort: policy?.effort || String(payload.effort || ''),
      styleId: String(payload.styleId || s.styles[0].id),
    };
    json(this.file, s);
    return s.defaults;
  }
  record(bytes, data) {
    const id = randomUUID(),
      file = '.studio/revisions/' + id + path.extname(data.target).toLowerCase();
    const info = artworkInfo(bytes,data.target);
    const entry = { id, file, created: new Date().toISOString(), ...info, ...data };
    write(artwork(this.root, file), bytes);
    const state = this.state();
    state.versions.push(entry);
    json(this.file, state);
    return this.version(entry);
  }
  pinReference(ref) {
    const bytes = fs.readFileSync(artwork(this.root, ref));
    artworkInfo(bytes,ref);
    const file = '.studio/style-refs/' + checksum(bytes) + path.extname(ref).toLowerCase();
    if (!fs.existsSync(artwork(this.root, file))) write(artwork(this.root, file), bytes);
    return file;
  }
  async importReferences(paths, nativeImage) {
    const imported = await loadReferences(paths, nativeImage, Boolean(artPolicy(this.root)));
    if (imported.reduce((size,item) => size + item.bytes.length,0) > maxTotal)
      throw Error('Decoded references must total 32 MB or less per request.');
    const s = this.state();
    const known = new Map((s.requestReferences || []).map(row => [row.id,row]));
    const picked = new Map();
    for (const {record,bytes} of imported) {
      const snapshot = known.get(record.id) || record;
      write(png(this.root, record.file), bytes);
      known.set(record.id,snapshot);
      picked.set(record.id,{...snapshot,url:this.url(snapshot.file)});
    }
    s.requestReferences = [...known.values()];
    json(this.file,s);
    return [...picked.values()];
  }
  async generate(p, nativeImage, onProgress = () => {}) {
    const started = Date.now();
    const progress = info => onProgress({...info,elapsedMs:Math.max(0,Date.now()-started)});
    progress({stage:'preparing',label:'Preparing artwork and references'});
    const s = this.state(), policy=artPolicy(this.root);
    const profile = ['pixel-art','hand-painted','vector'].includes(p.artProfile) ? p.artProfile : artProfile(this.root);
    const parent = p.versionId ? s.versions.find((v) => v.id === p.versionId) : null;
    if (p.versionId && !parent) throw new Error('The selected revision is missing.');
    const target = targetName(p.target || parent?.target || (profile==='vector'?'art/generated.svg':'art/generated.png'));
    const vector = isVector(target);
    const pixel = !vector && profile === 'pixel-art';
    const resize = !vector && (pixel || p.resizeOutput === true);
    const fixedCanvas = vector || pixel;
    const style = s.styles.find(a => a.id === (p.styleId || parent?.styleId || s.defaults.styleId));
    if (!style || !p.prompt?.trim()) throw new Error('Choose a project preset and describe the artwork.');
    const existing = fixedCanvas && p.baseAsset && fs.existsSync(artwork(this.root,p.baseAsset))
      ? artworkInfo(fs.readFileSync(artwork(this.root,p.baseAsset)),p.baseAsset) : null;
    const side = pixel ? 32 : 256;
    const width = p.width ?? (fixedCanvas ? parent?.width ?? existing?.width ?? side : undefined);
    const height = p.height ?? (fixedCanvas ? parent?.height ?? existing?.height ?? side : undefined);
    if ((width === undefined) !== (height === undefined) || (resize && width === undefined) ||
        ![width, height].every(v => v === undefined || Number.isInteger(v) && v >= 1 && v <= 8192))
      throw new Error('Choose whole-number image dimensions between 1 and 8192 pixels.');
    const base = parent?.file || (p.baseAsset ? this.pinReference(p.baseAsset) : null);
    const requested = p.requestReferenceIds ?? [];
    if (!Array.isArray(requested) || requested.length > maxReferences || requested.some(id=>typeof id !== 'string'))
      throw Error('Choose up to six imported references for this request.');
    const requestRefs = [...new Set(requested)].map(id => {
      const ref = (s.requestReferences || []).find(item => item.id === id);
      if (!ref || !/^[a-f0-9]{64}$/.test(id) || ref.file !== '.studio/request-refs/'+id+'.png' ||
          !fs.existsSync(png(this.root,ref.file))) throw Error('An imported reference is missing. Choose it again.');
      return ref;
    });
    if (requestRefs.reduce((size,row) => size + fs.statSync(png(this.root,row.file)).size,0) > maxTotal)
      throw Error('Choose reference images totaling 32 MB or less.');
    const projectRefs = (p.references || []).map(ref => this.pinReference(ref));
    const direction=policy ? directionReferences(this.root) : [];
    if (policy) assertReferences(direction);
    const directionPins=direction.map(row=>{
      const file='.studio/style-refs/'+row.id+path.extname(row.file).toLowerCase();
      if (!fs.existsSync(inside(this.root,file))) write(inside(this.root,file),fs.readFileSync(inside(this.root,row.file)));
      return {...row,file};
    });
    const refs = [], positions=new Map(), hashes=new Map();
    const byFile=new Map(requestRefs.map(r=>[r.file,r]));
    for (const ref of [...directionPins.map(r=>r.file),...(base?[base]:[]),...requestRefs.map(r=>r.file),...projectRefs,...style.references]) {
      const hash=policy?checksum(fs.readFileSync(inside(this.root,ref))):ref;
      const original=policy?byFile.get(ref)?.sourceSha256:undefined;
      const existing=hashes.get(hash) || hashes.get(original);
      const index=existing || refs.push(ref);
      hashes.set(hash,index);
      if (original) hashes.set(original,index);
      positions.set(ref,index);
    }
    const images = [];
    for (const ref of refs) {
      const file = inside(this.root,ref);
      if (!isVector(ref)) {images.push(file);continue;}
      const bytes = fs.readFileSync(file);
      const preview = png(this.root,'.studio/reference-previews/'+checksum(bytes)+'.png');
      if (!fs.existsSync(preview)) {
        const [{preview:svg}] = inspectVectors([{name:ref,bytes}]);
        write(preview, await decodePreview(Buffer.from(svg),'image/svg+xml'));
      }
      images.push(preview);
    }
    const prompt = [
      ...(policy?[policy.quality,'Use the project art direction boards '+directionPins.map(r=>'image '+positions.get(r.file)+' ('+r.name+')').join(', ')+'.']:[]),
      p.prompt,
      base ? 'Image '+positions.get(base)+' is the current artwork. Edit it.' : 'Generate new artwork.',
      requestRefs.length || projectRefs.length ? 'Use these attached images as visual references for this request: ' +
        [...requestRefs.map(ref=>ref.file),...projectRefs].map(ref=>'image '+positions.get(ref)).join(', ') + '.' : '',
      style.references.length ? 'Style preset examples: ' +
        style.references.map(ref=>'image '+positions.get(ref)).join(', ') + '.' : '',
      'Asset type: ' + (p.kind || 'sprite') + '.',
      ...(width === undefined ? [] : [
        (vector ? 'SVG viewBox: ' : resize ? 'Desired canvas: ' : 'Preferred frame proportions: ') +
          width + ' x ' + height + '.',
      ]),
      p.transparent ? 'Use a transparent background.' : '',
      p.grid ? 'Atlas layout: ' + String(p.grid).slice(0, 500) : '',
      vector ? 'Design scalable, editable vector artwork at an independent world size.'
        : pixel ? 'Designed for crisp nearest-neighbor pixel sampling.'
        : 'Render at high native resolution with smooth edges and clear details at the game camera scale.',
      ...(style.id === promptDriven.id && isDeepStrictEqual(style, promptDriven) ? [] : ['Style preset ' +
        style.name +
        ': ' +
        fields
          .slice(1)
          .map((k) => k + ' = ' + style[k])
          .join('; ')]),
    ].join('\n');
    const existingSVG = vector && base && isVector(base) ? fs.readFileSync(artwork(this.root,base),'utf8') : '';
    const effectivePrompt = vector ? [prompt,
      'Return editable vector paths grouped into logically named layers. All layer, path and gradient IDs must be unique XML identifiers. Fill and stroke take hex, none, or url(#gradient). Gradient coordinates are in viewBox units. Use transform "" for identity.',
      ...(existingSVG ? ['Current editable SVG source:\n' + existingSVG] : []),
    ].join('\n') : prompt;
    const request = {
      prompt: effectivePrompt,
      model: policy?.model || p.model || s.defaults.model,
      effort: policy?.effort || p.effort || s.defaults.effort,
      images,
      onProgress: progress,
    };
    const format = vector ? 'svg' : 'png';
    const result = vector ? await this.client.propose({...request,schema,vectorDraft:true})
      : await this.client.generate(request);
    if (policy && (result.model!==policy.model || result.effort!==policy.effort || !result.generationId))
      throw Error('The provider did not confirm the required model, effort and generation ID.');
    const metadata = {
      placement: draftPlacement(p.placement ?? (parent?.target === target ? parent.placement : undefined)),
      prompt: p.prompt,
      revisedPrompt: result.revisedPrompt,
      generationId: result.generationId,
      generationMethod: vector ? 'svg' : 'image',
      model: result.model,
      effort: result.effort,
      styleId: style.id,
      styleSnapshot: style,
      parentId: parent?.id ?? null,
      target,
      references: refs,
      baseReference: base,
      projectReferences: projectRefs,
      styleReferences: [...style.references],
      requestReferences: requestRefs,
      ...(policy ? {quality:policy.quality,effectivePrompt,directionReferences:directionPins} : {}),
      request: {width,height,artProfile:profile,kind:p.kind,format,resizeOutput:resize,
        transparent:p.transparent,grid:p.grid || undefined},
    };
    if (vector) {
      progress({stage:'processing',label:'Validating SVG paths and paint with the engine'});
      const bytes = vectorDraft(result.data,width,height);
      const [inspected] = inspectVectors([{name:'draft.svg',bytes}]);
      const sourceFile='.studio/sources/'+checksum(bytes)+'.svg';
      write(artwork(this.root,sourceFile),bytes);
      progress({stage:'saving',label:'Saving editable vector draft and references'});
      return this.record(bytes,{...metadata,sourceFile,sourceWidth:inspected.width,sourceHeight:inspected.height});
    }
    progress({stage:'processing',label:resize ? 'Decoding and sizing the generated image' : 'Checking the original PNG'});
    const sourceFile = '.studio/sources/' + createHash('sha256').update(result.bytes).digest('hex') + '.png';
    const source = nativeImage.createFromBuffer(result.bytes);
    if (source.isEmpty()) throw new Error('The generated PNG could not be decoded.');
    const {width:sourceWidth,height:sourceHeight} = source.getSize();
    const resized = resize ? resizeArtwork(nativeImage, source, width, height, profile) : source;
    const bytes = resized === source ? result.bytes : resized.toPNG();
    const bitmap = resized.toBitmap();
    let transparent = false;
    for (let offset = 3; offset < bitmap.length; offset += 4) {
      if (bitmap[offset] < 255) {
        transparent = true;
        break;
      }
    }
    progress({stage:'saving',label:'Saving the draft and its references'});
    write(png(this.root, sourceFile), result.bytes);
    return this.record(bytes, {
      ...metadata,
      sourceFile,
      sourceWidth,
      sourceHeight,
      transparent,
    });
  }
  async generateBatch(requests, nativeImage, onProgress = () => {}, isCancelled = () => false) {
    if (!Array.isArray(requests) || requests.length === 0 || requests.length > 12)
      throw new Error('Select between 1 and 12 images for this generation.');
    const versions = [];
    for (const [index, request] of requests.entries()) {
      if (isCancelled()) throw new Error('Generation cancelled.');
      onProgress(index + 1, requests.length, request.target);
      versions.push(await this.generate(request, nativeImage, info => onProgress(index + 1, requests.length, request.target, info)));
    }
    return versions;
  }
  crop(p, nativeImage) {
    const parent = this.state().versions.find((v) => v.id === p.versionId);
    const target = targetName(p.target || parent?.target || p.asset);
    if (isVector(p.target) || isVector(parent?.target)) throw Error('Choose Layers to edit vector artwork.');
    const src = png(this.root, parent?.file || p.asset);
    const image = nativeImage.createFromPath(src),
      dim = image.getSize(),
      r = p.rect;
    if (
      !r ||
      !['x', 'y', 'width', 'height'].every((k) => Number.isInteger(r[k])) ||
      r.x < 0 ||
      r.y < 0 ||
      r.width < 1 ||
      r.height < 1 ||
      r.x + r.width > dim.width ||
      r.y + r.height > dim.height
    )
      throw new Error('Crop must be inside the image.');
    return this.record(image.crop(r).toPNG(), {
      parentId: parent?.id || null,
      styleId: parent?.styleId || '',
      styleSnapshot: parent?.styleSnapshot,
      baseReference: parent?.file || p.asset,
      projectReferences: parent?.projectReferences || [],
      styleReferences: parent?.styleReferences || [],
      requestReferences: parent?.requestReferences || [],
      model: parent?.model || '',
      effort: parent?.effort || '',
      prompt: 'Crop ' + r.width + ' × ' + r.height,
      placement: parent?.target === target ? parent.placement : undefined,
      target,
    });
  }
  adopt(p) {
    let state = this.state();
    const row = state.versions.find((v) => v.id === p.versionId);
    if (!row) throw new Error('Unknown revision.');
    const target = targetName(p.target || row.target),
      dest = artwork(this.root, target);
    if (isVector(target)!==isVector(row.file)) throw Error('The destination and revision must use the same artwork format.');
    const source = fs.readFileSync(artwork(this.root, row.file));
    artworkInfo(source,target);
    if (fs.existsSync(dest)) {
      const current = fs.readFileSync(dest),
        last = state.versions.find((v) => v.id === state.active[target]);
      if (!last || !current.equals(fs.readFileSync(artwork(this.root, last.file)))) {
        this.record(current, {
          target,
          prompt: 'Original project artwork',
          model: '',
          effort: '',
          styleId: '',
          parentId: null,
        });
        state = this.state();
      }
    }
    write(dest, source);
    state.active[target] = row.id;
    json(this.file, state);
  }
  readVector(name) {
    const target = targetName(name);
    if(!isVector(target)) throw Error('Choose an SVG from the project.');
    const bytes = fs.readFileSync(artwork(this.root,target));
    artworkInfo(bytes,target);
    return {source:bytes.toString('utf8'),revision:checksum(bytes)};
  }
  saveVector({target,source,revision}) {
    const current=this.readVector(target);
    if(current.revision !== revision) throw Error('The SVG changed on disk. Reload it before saving.');
    if(typeof source!=='string') throw Error('Expected SVG markup.');
    const bytes=Buffer.from(source,'utf8');
    artworkInfo(bytes,target);
    if(checksum(bytes)===revision) return;
    const row=this.record(bytes,{target,prompt:'Edited vector layers',parentId:this.state().active[target]??null});
    this.adopt({versionId:row.id,target});
  }
}
module.exports = { ArtStore };
