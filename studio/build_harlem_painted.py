"""Size the editable Harlem pilot from native PNG art and measured pose anchors."""

from argparse import ArgumentParser
import json
from pathlib import Path
from struct import unpack


ROOT = Path(__file__).resolve().parent / "demo_harlem_painted"
POSES = {
    "idle": ((0, 2),),
    "walk": ((0, 0), (1, 0), (2, 0), (3, 0)),
    "run": ((0, 1), (1, 1), (2, 1), (3, 1)),
    "aim": ((1, 2), (2, 2)),
}
HOLD = {"idle": .3, "walk": .13, "run": .09, "aim": .18}


def dimensions(path):
    with path.open("rb") as file:
        header = file.read(24)
    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR":
        raise ValueError(f"Expected a PNG source at {path}")
    return unpack(">II", header[16:24])


def region(x, y, width, height):
    return {"x": x, "y": y, "width": width, "height": height}


def write(relative, doc):
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def build(foot, body, ground_at, atlas=None):
    art = ROOT / "art"
    background_w, background_h = dimensions(art / "avenue.png")
    atlas_w, atlas_h = dimensions(art / "isaiah-poses.png")
    if not all(0 < value <= 1 for value in (foot, body, ground_at)) or body > foot:
        raise ValueError("Ground, foot and body measurements are fractions of their image heights")

    width = 450
    height = round(width * background_h / background_w)
    ground = round(height * ground_at)
    if not 48 < ground < height:
        raise ValueError("The painted sidewalk must leave space for Isaiah and a floor collider")
    spawn_x = 128
    spawn_y = ground - 24
    if atlas is None:
        cell_w, cell_h = atlas_w // 4, atlas_h // 3
        layout = {name: [region(x * cell_w, y * cell_h, cell_w, cell_h) for x, y in cells]
                  for name, cells in POSES.items()}
        body_height = body * cell_h
    else:
        definition = json.loads(atlas.read_text(encoding="utf-8"))
        layout = definition.get("clips", definition)
        cell_w, cell_h = layout["idle"][0]["width"], layout["idle"][0]["height"]
        body_height = definition.get("bodyHeight", body * cell_h)
    scale = 48 / body_height
    geometry = {}
    clips = {}
    for name in POSES:
        if not layout[name]:
            raise ValueError(f"Clip {name} needs at least one pose")
        frames = []
        for frame in layout[name]:
            x, y, w, h = (frame[field] for field in ("x", "y", "width", "height"))
            if not (x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= atlas_w and y + h <= atlas_h):
                raise ValueError(f"Clip {name} has a pose outside the atlas")
            local_ground = frame.get("groundY", y + h * foot) - y
            pivot_y = (local_ground - body_height / 2) / h
            if not 0 <= pivot_y <= 1:
                raise ValueError(f"Clip {name} has a ground anchor outside the visible pose")
            geometry[f"{x},{y},{w},{h}"] = {"height": scale * h, "width": scale * w, "pivotY": pivot_y}
            frames.append({"region": region(x, y, w, h), "seconds": HOLD[name]})
        clips[name] = {"loop": True, "frames": frames}
    clips["jump"] = clips["idle"]
    idle = clips["idle"]["frames"][0]["region"]
    resting = geometry[",".join(str(n) for n in idle.values())]

    config = json.loads((ROOT / "game.json").read_text(encoding="utf-8"))
    config["poseRegistration"] = geometry
    config["settings"]["cameraViewHeight"] = min(220, height)
    write("game.json", config)

    write("levels/avenue.json", {
        "version": 14, "asset_root": "..",
        "id": "avenue", "name": "Harlem Avenue", "width": width, "height": height,
        "objects": [
            {"id": "spawn", "kind": "spawn", "x": spawn_x, "y": spawn_y},
            {"id": "walkway", "kind": "solid", "x": 0, "y": ground, "width": width, "height": height - ground},
            {"id": "west-edge", "kind": "solid", "x": 0, "y": 0, "width": 8, "height": ground},
            {"id": "east-edge", "kind": "solid", "x": width - 8, "y": 0, "width": 8, "height": ground},
        ],
        "world2d": {
            "transforms": [{"position": {"x": width / 2, "y": height / 2}},
                           {"position": {"x": spawn_x, "y": spawn_y}}],
            "entities": [
                {"name": "illustrated-avenue", "kind": "sprite", "transform": 0, "texture": "art/avenue.png",
                 "size": {"x": width, "y": height}, "layer": -20, "sampling": "linear"},
                {"name": "player", "kind": "sprite", "transform": 1, "texture": "art/isaiah-poses.png",
                 "size": {"x": resting["width"], "y": resting["height"]}, "layer": 4, "sampling": "linear",
                 "pivot": {"x": .5, "y": resting["pivotY"]}, "region": idle,
                 "clips": clips, "initial_clip": "idle"},
            ],
            "colliders": [],
        },
    })
    write("story.json", {"version": 1, "rooms": {"avenue": {
        "jump": False, "camera": {"mode": "follow", "width": width, "height": height, "viewHeight": min(220, height)},
    }}})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--ground", type=float, default=.79, help="sidewalk contact y as a fraction of the street source")
    parser.add_argument("--foot", type=float, default=.88, help="boot contact y as a fraction of an atlas region")
    parser.add_argument("--body", type=float, default=.78, help="standing height as a fraction of an atlas region")
    parser.add_argument("--atlas", type=Path, help="measured frame rectangles and ground anchors by clip")
    options = parser.parse_args()
    build(options.foot, options.body, options.ground, options.atlas)
