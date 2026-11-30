const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {spawnSync} = require('node:child_process');
const {CodexClient} = require('./desktop/codex.cjs');
const {write, json, read} = require('./desktop/files.cjs');
const root = path.resolve(__dirname, '../proj');
const store = path.join(root, '.studio/asset-generation');
const refs = fs.readdirSync(path.join(store, 'references')).sort().map(f => path.join(store, 'references', f));
const hash = b => crypto.createHash('sha256').update(b).digest('hex');
const references = refs.map(f => ({name:path.basename(f), sha256:hash(fs.readFileSync(f))}));
const model = 'gpt-6.2-astra', effort = 'ultra', quality = 'HIGH-RESOLUTION, HIGH-FIDELITY ASSETS ONLY.';
const sourceDir = path.join(store, 'media');
const record = properties => ({type:'object',additionalProperties:false,required:Object.keys(properties),properties});
const array = items => ({type:'array',items});
const num = {type:'number'}, str = {type:'string'};
const layer = record({wave:{type:'string',enum:['sine','triangle','saw','noise']},start:num,duration:num,frequency:num,endFrequency:num,level:num,attack:num,release:num,pan:num,pulseHz:num,pulseDepth:num});
const sound = record({duration:num,layers:array(layer)});
const glyph = record({code:{type:'integer'},width:{type:'integer'},path:str});
const bones = ['hips','body','head','arm-left','arm-right','leg-left','leg-right'];
const actions = ['idle','walk','run','dodge','strike','interact'];
const key = record({time:num,rotation:num});
const rig = record({clips:array(record({id:{type:'string',enum:actions},duration:num,tracks:array(record({bone:{type:'string',enum:bones},keys:array(key)}))}))});
const motion = record({walkAbove:num,runAbove:num,walkBelow:num,runBelow:num});
const sounds = {payout:'Clear optimistic two-to-four pitched plucks and the tactile settle of a bank stamp. 0.5 to 1.8 seconds.',
ui:'Short subtle menu focus/confirm tactile click with a tiny pitched body. 0.06 to 0.24 seconds.',
footstep:'A single shoe on a warm limestone quay, tiny gravel scuff and low thump, 0.12 to 0.32 seconds.',
drive:'Seamless two-to-four-second mild car-engine cycle, soft low harmonic vibration, subtle road rumble, low enough for dialogue.',
alert:'Clear but restrained, original two-stage alert motif, distinguishable from the positive payout. 0.35 to 1.1 seconds.',
impact:'Padded arcade contact transient, layered wood tap and short low body with no harsh sibilance. 0.1 to 0.45 seconds.',
harbour:'Eight-to-sixteen second seamless sunny harbour ambience with soft wave swells and distant gull-like calls. Stereo space. Keep ambience unobtrusive.'};
const jobs = [];
for (const [name,brief] of Object.entries(sounds)) {
  jobs.push({id:'sound-'+name,schema:sound,brief:'Design one original 48 kHz stereo game sound ('+name+'). '+brief+' Write a finished production score for a deterministic synth. Use 3 to 24 layers. Start, duration, attack and release are seconds. Frequencies are Hz and sweep smoothly between endpoints; for noise they are low-pass cutoff Hz. Level is 0.001 to 1, pan -1 to 1, pulseHz 0 to 32, pulseDepth 0 to 1. Fit all layers inside duration. Set pulseHz/depth to zero when unused. Aim for a warm, spacious mix in the illustrated Nassau depicted across the seven references.'});
}
for(let start=32;start<127;start+=12) {
  const codes=Array.from({length:Math.min(127-start,12)},(_,i)=>i+start);
  jobs.push({id:'letters-'+start,schema:record({glyphs:array(glyph)}),brief:'Draw original highly legible HUD lettering for this island game. Study the confident sans lettering across all 7 reference HUDs. Use continuous editable SVG centerline paths on a 40 by 48 local grid. Every glyph uses a shared white 4.4-unit stroke, rounded caps and joins, NO FILL. Cap top y=7, lowercase x-height y=17, baseline y=37, descenders to y=44; keep strokes within 3 units of neither adjacent edge, x begins at 4. Width is the actual advance between 9 and 40 including side bearings. Visually distinguish uppercase, lowercase, numerals and punctuation at 16px. No decorative flourish. Only the ASCII space gets an empty path. Supply exactly one glyph for each of these Unicode code points: '+JSON.stringify(codes.map(code=>[code,String.fromCharCode(code)]))});
}
jobs.push({id:'animation',schema:rig,brief:'From scratch choreograph six polished editable banker cutout clips. Express confident character proportions, brisk walking, overlapping shoulders, recoil, anticipation, follow-through as appropriate to this illustrated Nassau world. Required clips idle, walk, run, dodge, strike, interact. Each acts on the supplied bones, local rotations in degrees, pairs of keys for each moving bone. Clock in seconds. Body parts point down in rest pose. Preserve root registration, feet facing the camera in shallow three-quarter side view. Use 2–6 tracks per clip and 3–7 keys per track starting exactly zero and ending exactly at clip duration. Walk and run swing opposite limbs and wrap cleanly, idle breathes. Idle/walk/run loop, other actions return to rest. Approximately 1.8/.58/.36/.34/.35/.55 seconds respectively. Output all six clips, no rendering or alternative model.'});
jobs.push({id:'controller',schema:motion,brief:'Author motion-controller hysteresis thresholds in world units per second for this newly drawn Nassau banker player. Walking travels at 75–100 units/s, sprint at 155–190, idle is zero. Choose walkAbove in [2,12], walkBelow below walkAbove but above zero, runAbove in [105,145], runBelow in [100,runAbove). The runtime uses the same bands to exit one-shot actions. Consider matching the visual urgency of the supplied references.'});
const failure=[];
async function worker(){
  const client=new CodexClient();
  try{
    for(let j;(j=jobs.shift());){
      const dest=path.join(sourceDir,j.id+'.json');
      const prompt=quality+'\nUse all seven attached art-direction images for this game. Create original material. Only the explicitly selected Astra Ultra model may author it.\n'+j.brief;
      const key=hash(JSON.stringify([model,effort,prompt,references]));
      if(fs.existsSync(dest)&&read(dest).key===key)continue;
      let problem='';
      for(let attempt=0;attempt<3;attempt++)try{
        const actual=prompt+(problem?'\nCorrect this validation error: '+problem:'');
        const r=await client.propose({model,effort,images:refs,mediaDraft:true,schema:j.schema,prompt:actual});
        if(r.model!==model||r.effort!==effort||!r.generationId)throw Error('Missing model receipt');
        const file=path.join(sourceDir,j.id+'.pending.json');
        json(file,{id:j.id,model,effort,generationId:r.generationId,quality,prompt:actual,references,key,design:r.data});
        const validate=spawnSync(path.join(root,'../.venv/Scripts/python.exe'),[path.join(__dirname,'render_adventure_media.py'),'validate',file],{encoding:'utf8',windowsHide:true});
        if(validate.status!==0)throw Error((validate.stderr||validate.error?.message).slice(-680));
        write(dest,fs.readFileSync(file));fs.unlinkSync(file);
        console.log('Astra Ultra approved:',j.id);problem='';break;
      }catch(err){problem=err.message;console.error('Media retry',j.id,problem);}
      if(problem)failure.push(j.id+': '+problem);
    }
  }finally{client.close();}
}
fs.mkdirSync(sourceDir,{recursive:true});
Promise.all(Array.from({length:5},worker)).then(()=>{
  if(failure.length)throw Error(failure.join('\n'));
  const done=spawnSync(path.join(root,'../.venv/Scripts/python.exe'),[path.join(__dirname,'render_adventure_media.py'),'finish'],{stdio:'inherit',windowsHide:true});
  if(done.status!==0)throw Error('Rendering the Astra-authored game media failed.');
}).catch(err=>{console.error(err);process.exitCode=1;});
