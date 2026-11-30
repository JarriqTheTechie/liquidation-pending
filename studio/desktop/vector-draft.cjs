// Codex supplies editable drawing data. Studio writes the SVG and validates it with the engine.
const string = {type:'string'}, number = {type:'number'};
const list = items => ({type:'array',items});
const object = properties => ({type:'object', properties, required:Object.keys(properties), additionalProperties:false});
const schema = object({
  gradients:list(object({id:string, x1:number,y1:number,x2:number,y2:number,
    stops:list(object({offset:number,color:string}))})),
  layers:list(object({id:string, transform:string,
    paths:list(object({id:string,d:string,fill:string,stroke:string,strokeWidth:number}))})),
});
const escape = value => String(value).replaceAll('&','&amp;').replaceAll('"','&quot;')
  .replaceAll('<','&lt;').replaceAll('>','&gt;');
function vectorDraft(data,width,height) {
  if (!Array.isArray(data?.layers) || !data.layers.length || data.layers.length > 128 ||
      !Array.isArray(data.gradients) || data.gradients.length > 128)
    throw Error('The vector draft needs named layers and valid gradients.');
  const names = new Set();
  function id(name) {
    if (!/^[A-Za-z_][A-Za-z0-9_.-]{0,61}$/.test(name) || names.has(name))
      throw Error('Give each vector layer, gradient and shape a unique name: '+name);
    names.add(name); return name;
  }
  const svg = [`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`];
  if (data.gradients.length) {
    svg.push('<defs>');
    for (const g of data.gradients) {
      svg.push(`<linearGradient id="${id(g.id)}" gradientUnits="userSpaceOnUse" x1="${escape(g.x1)}" y1="${escape(g.y1)}" x2="${escape(g.x2)}" y2="${escape(g.y2)}">`);
      if (!Array.isArray(g.stops)||g.stops.length>256) throw Error('Invalid gradient stops.');
      for (const s of g.stops) svg.push(`<stop offset="${escape(s.offset)}" stop-color="${escape(s.color)}"/>`);
      svg.push('</linearGradient>');
    }
    svg.push('</defs>');
  }
  let count=0;
  for (const layer of data.layers) {
    svg.push(`<g id="${id(layer.id)}"${layer.transform?` transform="${escape(layer.transform)}"`:''}>`);
    if (!Array.isArray(layer.paths) || (count+=layer.paths.length)>2048) throw Error('Vector draft has too many paths.');
    for (const p of layer.paths) svg.push(`<path id="${id(p.id)}" d="${escape(p.d)}" fill="${escape(p.fill)}" stroke="${escape(p.stroke)}" stroke-width="${escape(p.strokeWidth)}"/>`);
    svg.push('</g>');
  }
  if(!count) throw Error('The vector draft contains no geometry.');
  return Buffer.from([...svg,'</svg>'].join('\n'),'utf8');
}
module.exports={schema,vectorDraft};
