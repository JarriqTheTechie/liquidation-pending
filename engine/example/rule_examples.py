"""Install the published rules walkthroughs into a staged Depot or Bellhop project."""

from pathlib import Path
import json
import math
import struct
import tomllib
from typing import Any
import wave

from engine.rules import empty_rules, instantiate_template


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _vault_chime(path: Path) -> None:
    """Compose a short ascending airlock confirmation tone as a portable PCM asset."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 22050
    samples = bytearray()
    for note in (523.25, 659.25, 783.99):
        for index in range(round(rate * .12)):
            t = index / rate
            envelope = min(t / .008, 1., max(0., (.12 - t) / .045))
            samples.extend(struct.pack("<h", round(8200 * envelope * math.sin(2 * math.pi * note * t))))
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(samples)


def install_demo(root: Path) -> None:
    """Build the example with the same portable templates available in the Studio."""
    root = Path(root)
    config = json.loads((root / "game.json").read_bytes())
    starter = config.get("starter", "bellhop")
    if starter not in ("bellhop", "depot"):
        raise ValueError("The examples require the stock Depot or Bellhop rooms.")
    depot = starter == "depot"
    room = "dispatch" if depot else "rooftops"
    door = room + ("/to-sorting" if depot else "/to-clocktower")
    pickups = [f"{room}/{'parcel' if depot else 'chime'}-{i}" for i in range(1, 4)]
    hint = ("Vault locked. Find three Dispatch samples." if depot else
            "Door locked. Collect the first three rooftop chimes.")
    group = instantiate_template("collectible-gate", dict(door=door, pickups=pickups, hint=hint), "vault")
    cue = "sound/unlock.wav" if depot else "sound/checkpoint.wav"
    group["rules"][0]["then"].extend([dict(type="message.show", value="Vault unlocked!" if depot else "Tower door unlocked!"),
                                      dict(type="sound.play", target=cue)])
    document = empty_rules()
    document["persistence"] = "checkpoint"
    scenarios: list[dict[str, Any]] = []
    def add(fragment: dict[str, Any]) -> None:
        for key in ("rules", "variables", "groups"):
            document[key].extend(fragment[key])
        for key, values in fragment["initial"].items():
            document["initial"].setdefault(key, {}).update(values)
        scenarios.extend(fragment["scenarios"])
    add(group)
    scenarios.append(dict(id="vault.duplicate", name="Two distinct pickups keep the door locked", room=room,
                          when=[dict(event="pickup.collected", source=p) for p in (pickups[0],pickups[1],pickups[0])],
                          then=[dict(op="eq",left=dict(kind="door", key=door),right=dict(kind="literal",value=False))]))
    if depot:
        _vault_chime(root / cue)
        config["pickupLabel"] = "Samples"
        path = next(root / item["path"] for item in config["levels"] if item["id"] == "sorting")
        sorting = json.loads(path.read_bytes())
        fixtures = [dict(id="maintenance-switch", kind="switch", x=145, y=150, width=16, height=14),
                    dict(id="maintenance-vent", kind="hazard", x=205, y=150, width=24, height=18)]
        existing = {item["id"] for item in sorting["objects"]}
        sorting["objects"].extend(o for o in fixtures if o["id"] not in existing)
        _write(path, sorting)
        timed = instantiate_template("timed-switch", dict(switch="sorting/maintenance-switch",
                    hazard="sorting/maintenance-vent", ticks=192), "maintenance")
        timed["rules"][0]["then"].append(dict(type="message.show", value="Vent offline for three seconds"))
        add(timed)
    config.update(rules="rules.json", rulesAdapter=1, saveId=f"{starter}-rules-walkthrough-1")
    _write(root / "game.json", config)
    _write(root / "rules.json", document)
    _write(root / ".studio" / "rule-tests.json", scenarios)
    manifest = root / "project.toml"
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    additions = [item for item in ("rules.json", cue) if item not in data.get("files", [])]
    if additions:
        # Insert in the existing root array, preserving other manifest fields and comments.
        import re
        source = manifest.read_text(encoding="utf-8")
        items = ", ".join(json.dumps(item) for item in additions)
        result, count = re.subn(r"(?m)^(files\s*=\s*\[)", lambda match: match[0] + items + ", ", source, count=1)
        manifest.write_text(result if count else source + f"\nfiles = [{items}]\n", encoding="utf-8")
