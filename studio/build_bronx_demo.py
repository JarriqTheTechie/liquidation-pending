"""Compile the editable After the Sirens rooms from their campaign layout."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "demo_bronx"
FLOORS = {"near": 410, "far": 340}
LAYERS = {"near": 22, "far": 16}
WEAPONS = {
    "compact": {"name": "9mm compact", "damage": 34, "range": 408, "magazine": 9, "reserve": 20,
                "reloadSeconds": 1.1, "fireInterval": .24},
    "revolver": {"name": ".38 revolver", "damage": 55, "range": 430, "magazine": 6, "reserve": 18,
                 "reloadSeconds": 1.36, "fireInterval": .43},
    "tec": {"name": "TEC-9", "damage": 26, "range": 335, "magazine": 16, "reserve": 27,
            "reloadSeconds": 1.3, "fireInterval": .14},
    "uzi": {"name": "Uzi", "damage": 29, "range": 345, "magazine": 18, "reserve": 35,
            "reloadSeconds": 1.23, "fireInterval": .12},
}


def write(relative, value):
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def point(x, y):
    return {"x": x, "y": y}


def room_layout(stage):
    width, height = 1920, 480
    transforms, entities = [], []

    def entity(name, kind, x, y, layer, **properties):
        entities.append(dict(name=name, kind=kind, transform=len(transforms), layer=layer, **properties))
        transforms.append({"position": point(x, y)})

    def sprite(name, asset, x, y, w, h, layer, **properties):
        entity(name, "sprite", x, y, layer, texture=f"art/{asset}.svg", size=point(w, h), **properties)

    room_id = stage["id"]
    for path in FLOORS:
        sprite(f"{path}-streetscape", f"{room_id}-{path}", width / 2, height / 2, width, height, -24,
               visible=path == "near")
    spawn_y = FLOORS["near"] - 24
    entity("player", "rig", 96, spawn_y, LAYERS["near"], rig="art/isaiah-cole.rig.json", initial_clip="idle")
    objects = [{"id": "spawn", "kind": "spawn", **point(96, spawn_y)},
               {"id": "west-edge", "kind": "solid", **point(0, 0), "width": 12, "height": height},
               {"id": "east-edge", "kind": "solid", **point(width - 12, 0), "width": 12, "height": height}]
    scopes = {"spawn": "near"}
    for path, ground in FLOORS.items():
        name = f"{path}-pavement"
        objects.append({"id": name, "kind": "solid", **point(0, ground), "width": width, "height": 70})
        scopes[name] = path
    crossings = []
    for i, x in enumerate((380, 1040, 1540), 1):
        crossings.append({"id": f"crossing-{i}", "label": "Cross to the other side", "near": point(x, FLOORS["near"]),
                          "far": point(x + 65, FLOORS["far"]), "radius": 34, "seconds": .58})
        for path, endpoint in (("near", x), ("far", x + 65)):
            sprite(f"crossing-{i}-{path}", "crossing", endpoint, FLOORS[path] - 7, 26, 13, LAYERS[path] - 1)
    for i, (x, path, _) in enumerate(stage["objectives"], 1):
        sprite(f"objective-{i}", "objective", x, FLOORS[path] - 53, 15, 19, LAYERS[path] + 1)
    sprite("escape-marker", "exit", 1815, FLOORS["near"] - 53, 21, 22, 23)
    targets = []
    for i, (x, path) in enumerate(stage["hunters"], 1):
        y = FLOORS[path] - 24
        name = f"pursuer-{i}"
        rig = "art/pursuer.rig.json" if i % 2 else "art/pursuer-alt.rig.json"
        entity(name, "rig", x, y, LAYERS[path], rig=rig, initial_clip="idle")
        targets.append({"id": f"threat-{i}", "entity": name, "path": path, **point(x, y),
                        "width": 22, "height": 48, "health": 85 + i * 7})
    x, path = stage["supply"]
    sprite("supply-case", "supply", x, FLOORS[path] - 20, 26, 21, LAYERS[path])
    settings = {
        "jump": True,
        "camera": {"mode": "follow", "x": 0, "y": 0, "width": width, "height": height, "viewHeight": 220},
        "depth": {"nearLayer": 22, "farLayer": 16, "objects": scopes, "crossings": crossings},
        "shooting": {"targets": targets, "pickups": [{"id": "supply", "path": path, "entity": "supply-case",
                                                       **point(x, FLOORS[path] - 20), "radius": 35, "amount": 14}]},
    }
    return {"version": 14, "asset_root": "..", "id": room_id, "name": stage["name"], "width": width,
            "height": height, "objects": objects, "world2d": {"entities": entities, "transforms": transforms,
                                                                 "colliders": []}}, settings


def main():
    stages = json.loads((ROOT / "campaign.json").read_text(encoding="utf-8"))
    levels, rooms = [], {}
    for stage in stages:
        room_id = stage["id"]
        file = f"levels/{room_id}.json"
        levels.append({"id": room_id, "path": file})
        scene, rooms[room_id] = room_layout(stage)
        write(file, scene)
    write("game.json", {"starter": "sideview-action", "artProfile": "vector", "rulesAdapter": 1,
                        "rules": "rules.json", "title": "After the Sirens", "startLevel": "corner",
                        "levels": levels, "movementPreset": "Isaiah",
                        "movementPresets": {"Isaiah": {"speed": 192, "jump": 303, "gravity": 970,
                            "acceleration": 1580, "airAcceleration": 880, "braking": 1600, "releaseSpeed": 140,
                            "maxFallSpeed": 480, "jumpBuffer": .12, "coyoteTime": .085}},
                        "settings": {"cameraViewHeight": 220, "cameraFollow": 10}, "art": {}})
    write("story.json", {"version": 1, "rooms": rooms, "shooter": {"startingWeapon": "compact", "weapons": WEAPONS}})
    write("rules.json", {"version": 1, "rules": []})
    manifest = ROOT / "project.toml"
    files = ["campaign.json", "game.json", "rules.json", "story.json", "art/title.svg", "art/crossing-veil.svg",
             "art/hud-9mm.svg", "art/hud-tec9.svg", "art/hud-uzi.svg", "art/hud-38.svg"]
    manifest.write_text("scenes = " + json.dumps([level["path"] for level in levels]) +
                        "\nfiles = " + json.dumps(sorted(files)) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
