"""Render and validate Astra-authored production media for the Nassau campaign."""
from __future__ import annotations

import hashlib
import io
import json
import math
from pathlib import Path
import sys
import wave
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw
from scipy.signal import lfilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.vector import parse_svg

PROJECT = ROOT / "proj"
STORE = PROJECT / ".studio" / "asset-generation"
MEDIA = STORE / "media"
SOUNDS = ("payout", "alert", "impact", "ui", "drive", "footstep", "harbour")
CLIPS = ("idle", "walk", "run", "dodge", "strike", "interact")
BONES = {"hips","body","head","leg-left","leg-right","arm-left","arm-right"}


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def read(file: Path):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def encode(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def produce(relative: str, content: bytes, records: list[dict]) -> None:
    save(PROJECT / relative, content)
    proof = {
        "asset": relative, "sha256": hashlib.sha256(content).hexdigest(),
        "model": records[0]["model"], "effort": records[0]["effort"],
        "quality": records[0]["quality"], "references": records[0]["references"],
        "sources": [{"record": "media/" + r["id"] + ".json", "generationId": r["generationId"]} for r in records],
    }
    save(STORE/"outputs"/(relative.replace("/", "--")+".json"), encode(proof))


def draw_glyph(row) -> Image.Image:
    width = row["width"]
    require(type(width) is int and 6 <= width <= 40, "Invalid glyph advance")
    image = Image.new("L", (width * 8, 48 * 8))
    if row["code"] != 32:
        svg = ET.Element("svg", {"xmlns":"http://www.w3.org/2000/svg","width":str(width),"height":"48"})
        ET.SubElement(svg, "path", {"d":row["path"], "fill":"none","stroke":"#ffffff",
            "stroke-width":"4.4","stroke-linejoin":"round","stroke-linecap":"round"})
        mesh = parse_svg(ET.tostring(svg), name=f"letter {row['code']}").triangles(8)
        tris = np.frombuffer(mesh, dtype="float32").reshape(-1, 3, 6)
        require(len(tris) > 0, "Glyph needs visible pen strokes")
        pen = ImageDraw.Draw(image)
        for tri in tris:
            pen.polygon([tuple(map(float, vertex[:2] * 8)) for vertex in tri], fill=255)
        require(image.getbbox() is not None, "Glyph falls outside cell")
    return image.resize((width * 4, 192), Image.Resampling.LANCZOS)


def synthesize(record: dict) -> bytes:
    score = record["design"]
    rate = 48_000
    duration = score["duration"]
    require(0.04 <= duration <= 24, "Expected a short production sound")
    require(1 <= len(score["layers"]) <= 64, "Expected 1–64 sound layers")
    mix = np.zeros((round(duration * rate), 2))
    rng = np.random.default_rng(int(hashlib.sha256(record["id"].encode()).hexdigest()[:8],16))
    for layer in score["layers"]:
        length, start = layer["duration"], layer["start"]
        require(length > 0 and start >= 0 and start + length <= duration + .003, "Layer outside score duration")
        begin = round(start * rate)
        n = min(round(length * rate),len(mix)-begin)
        require(n>1,"Empty sound layer")
        t = np.arange(n) / rate
        f0, f1 = layer["frequency"], layer["endFrequency"]
        require(0 < f0 < rate/2 and 0 < f1 < rate/2,"Frequency outside audio range")
        phase = 2 * math.pi * (f0*t + .5*(f1-f0)/length*t*t)
        wave_type = layer["wave"]
        if wave_type == "noise":
            # Crossfade two band-limited noise colors as the authored cutoff changes.
            noise = rng.uniform(-1,1,n)
            a,b = np.exp(-2*math.pi*np.array([f0,f1])/rate)
            fade = t/length
            signal = lfilter([1-a],[1,-a],noise)*(1-fade) + lfilter([1-b],[1,-b],noise)*fade
        elif wave_type == "sine":
            signal = np.sin(phase)
        else:
            # Band-limited harmonic synthesis avoids aliased bright edges.
            signal = np.zeros(n)
            maximum = min(32, int(rate*.47/max(f0,f1)))
            for k in range(1, maximum+1):
                if wave_type == "saw":
                    signal += (-1)**(k+1)*np.sin(k*phase)/k
                elif k % 2:
                    signal += (-1)**((k-1)//2)*np.sin(k*phase)/(k*k)
        attack = max(1/rate,layer["attack"])
        release = max(1/rate,layer["release"])
        envelope = np.minimum(1,t/attack)*np.minimum(1,(length-t)/release)
        pan,level = layer["pan"],layer["level"]
        require(-1 <= pan <= 1 and 0 < level <= 1,"Invalid sound pan or level")
        mod = layer["pulseDepth"]
        require(0 <= mod <= 1 and 0<=layer["pulseHz"]<=40,"Invalid modulation depth or rate")
        modulation = 1-mod*.5*(1-np.cos(t*2*math.pi*layer["pulseHz"]))
        mono = level*envelope*modulation*signal
        angle = (pan+1)*math.pi/4
        mix[begin:begin+n] += mono[:,None]*np.array([math.cos(angle),math.sin(angle)])
    peak = np.max(np.abs(mix))
    require(np.isfinite(peak) and peak>.001, "Sound has no audible output")
    mix *= min(1,.86/peak)
    fade_size = min(round(rate*.004),len(mix)//4)
    fade = np.linspace(0,1,fade_size)[:,None]
    mix[:fade_size] *= fade
    mix[-fade_size:] *= fade[::-1]
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.rint(mix*32767).astype("<i2").tobytes())
    return buffer.getvalue()


def authored_clips(spec: dict) -> dict:
    tracks = {}
    for clip in spec["clips"]:
        duration, name = clip["duration"], clip["id"]
        require(0 < duration <= 6 and name not in tracks,"Invalid clip or duration")
        mapped = {}
        for track in clip["tracks"]:
            bone = track["bone"]
            require(bone in BONES and bone not in mapped,"Invalid or duplicate bone")
            keys = track["keys"]
            times = [k["time"] for k in keys]
            require(len(times)>=2 and times == sorted(set(times)) and times[0]==0 and abs(times[-1]-duration)<1e-5, "Keyframes must span the clip in increasing order")
            mapped[bone] = [{"time":min(k["time"],duration),"rotation_degrees":k["rotation"]} for k in keys]
        tracks[name]={"duration":duration,"loop":name in CLIPS[:3],"tracks":mapped}
    require(set(tracks)==set(CLIPS), "Some required motion clips are missing")
    return tracks


def controller_graph(bands) -> dict:
    idle,walk,run,slower = (bands[k] for k in ("walkBelow","walkAbove","runAbove","runBelow"))
    require(0 < idle < walk <= 12 and 100 <= slower < run <=145, "Expected separated, ordered walk and run bands")
    actions = CLIPS[3:]
    transitions = [{"id":"perform-"+action, "from":"*", "to":action, "event":action, "restart":True} for action in actions]
    def edge(src, dest, *tests):
        item = {"id":src+"-to-"+dest, "from":src,"to":dest,
                "conditions":[{"input":"speed","op":op,"value":value} for op,value in tests]}
        if src in actions:
            item["finished"]=True
        transitions.append(item)
    edge("idle","run",(">",run))
    edge("idle","walk",(">",walk))
    edge("walk","idle",("<=",idle))
    edge("walk","run",(">",run))
    edge("run","idle",("<=",idle))
    edge("run","walk",("<=",slower))
    for mode in actions:
        edge(mode,"run",(">",run))
        edge(mode,"walk",(">",walk),("<=",run))
        edge(mode,"idle",("<=",walk))
    return {"version":1,"initial":"idle","inputs":{"speed":"number"},"events":list(actions),
            "states":{name:name for name in CLIPS},"transitions":transitions}


def validate(record: dict) -> None:
    key, data = record["id"], record["design"]
    if key.startswith("letters-"):
        start=int(key.split("-")[1])
        require(sorted(g["code"] for g in data["glyphs"])==list(range(start,min(start+12,127))), "Missing or duplicate glyph code")
        for glyph in data["glyphs"]:
            draw_glyph(glyph)
    elif key.startswith("sound-"):
        synthesize(record)
    elif key=="controller":
        controller_graph(data)
    elif key=="animation":
        authored_clips(data)
    else:
        raise ValueError("Unknown media asset")


def finish() -> None:
    letters = [read(MEDIA/f"letters-{i}.json") for i in range(32,127,12)]
    # Six rows with enough bleed around each glyph for linear sampling.
    atlas = Image.new("L", (16*168,6*200))
    regions = {}
    for batch in letters:
        for glyph in batch["design"]["glyphs"]:
            index = glyph["code"]-32
            x,y = (index%16)*168+4, (index//16)*200+4
            pixels = draw_glyph(glyph)
            atlas.paste(pixels,(x,y))
            regions[chr(glyph["code"])]=[x,y,*pixels.size]
    rgba=Image.new("RGBA",atlas.size,"white")
    rgba.putalpha(atlas)
    buffer=io.BytesIO()
    rgba.save(buffer,format="PNG",optimize=True)
    produce("ui/letterforms.png", buffer.getvalue(), letters)
    produce("ui/advances.json",encode({"glyphs":regions,"lineHeight":192}),letters)
    for name in SOUNDS:
        source = read(MEDIA/f"sound-{name}.json")
        produce(f"sound/{name}.wav",synthesize(source),[source])
    animation=read(MEDIA/"animation.json")
    skeleton=read(PROJECT/"rigs/banker.json")
    skeleton["clips"]=authored_clips(animation["design"])
    produce("rigs/banker.json",encode(skeleton),[animation])
    controller=read(MEDIA/"controller.json")
    produce("controllers/banker.json",encode(controller_graph(controller["design"])),[controller])
    print("Rendered 95 original HUD glyphs, 7 stereo WAV assets, 6 motion clips and the controller.")


if __name__=="__main__":
    if sys.argv[1]=="validate":
        validate(read(Path(sys.argv[2])))
    elif sys.argv[1]=="finish":
        finish()
    else:
        raise SystemExit("Choose validate or finish")
