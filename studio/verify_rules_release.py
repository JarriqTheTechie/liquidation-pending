"""Verify both editable rules examples, standalone Windows games, and their release archives."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

from engine.project import project_manifest
from engine.rules import run_scenario


ROOT = Path(__file__).resolve().parents[1]

# This script executes under each game's own isolated embedded Python. Only its
# installation and packaged game files participate in the gameplay check.
GATE = r"""
import engine, json, pathlib
from engine.input import Key
from main import ROOT
config = json.loads((ROOT / 'game.json').read_bytes())
assert pathlib.Path(engine.__file__).resolve().is_relative_to(ROOT.parent / 'runtime'), engine.__file__
depot = config['starter'] == 'depot'
if depot:
    from main import Depot
    app = Depot()
else:
    from main import Bellhop
    app = Bellhop()
def tick(*keys):
    engine.InputFrame(held=frozenset(keys)).apply(app.controls)
    app.update(1/64)
    app.controls._finish_frame()
def current():
    return app if depot else app.game
source = current()
room = app.room if depot else source.course
door = room.matching('door')[0]
entry = door.position + door.size * .5
source.controller.teleport(entry)
tick(Key.E)
assert current() is source and 'locked' in app.rules.notice.lower()
for p in source.pickup_objects[:3]:
    source.controller.teleport(p.position)
    tick()
assert app.rules.runtime.is_unlocked(room.id,door.id)
cue = 'sound/unlock.wav' if depot else 'sound/checkpoint.wav'
assert any(e['event']=='sound.started' and e['data']['cue']==cue for e in app.rules.runtime.trace)
source.controller.teleport(entry)
tick(Key.E)
assert app.rules.room == door.target_level
restored = type(app)()
assert restored.rules.room == door.target_level and restored.rules.runtime.is_unlocked(room.id,door.id)
assert not any(e['event']=='pickup.collected' for e in restored.rules.runtime.trace)
print(config['title'], 'locked entry, three pickups, unlock WAV, door travel, process-equivalent restore passed.')
"""


def archive_matches(folder: Path) -> None:
    files = {folder.name + "/" + p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()}
    with ZipFile(folder.with_suffix(".zip")) as archive:
        names = [m.filename for m in archive.infolist() if not m.is_dir()]
        assert len(names) == len(set(names)) and set(names) == files.keys(), folder
        for name in names:
            assert sha256(archive.read(name)).digest() == sha256(files[name].read_bytes()).digest(), name


def verify(stage: Path) -> None:
    for sample in ("Moonbase-Courier", "Bellhop"):
        project = stage / f"{sample}-Rules-Studio-Project"
        export = stage / f"{sample}-Rules-Windows-x64"
        assert project.is_dir() and export.is_dir(), f"Missing staged {sample} example in {stage}"
        manifest = project_manifest(project)
        assert manifest.complete, manifest.describe(project)
        packaged = export / "game"
        expected = {p.path.relative_to(project) for p in manifest.files}
        actual = {p.relative_to(packaged) for p in packaged.rglob("*") if p.is_file()}
        assert expected == actual and not any(".studio" in p.parts for p in actual), actual ^ expected
        for name in expected:
            assert (project / name).read_bytes() == (packaged / name).read_bytes(), name
        for source in (export / "runtime" / "engine").rglob("*.py"):
            relative = source.relative_to(export / "runtime")
            assert source.read_bytes() == (ROOT / relative).read_bytes(), f"Packaged engine differs: {source}"
        config = json.loads((project / "game.json").read_bytes())
        for script in (ROOT / "engine" / "example" / config["starter"]).glob("*.py"):
            if script.name != "__init__.py" and script.name in {p.name for p in expected}:
                assert (project / script.name).read_bytes() == script.read_bytes(), f"Stale starter: {project / script.name}"
        rooms = {item["id"]: json.loads((project / item["path"]).read_bytes()) for item in config["levels"]}
        rules = json.loads((project / config["rules"]).read_bytes())
        cases = json.loads((project / ".studio" / "rule-tests.json").read_bytes())
        assert cases, sample
        for case in cases:
            result = run_scenario(rules, case, rooms, config["starter"])
            assert result["passed"], result["steps"]
        archive_matches(project)
        archive_matches(export)
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ,"STUDIO_RULE_SAVE_DIR":tmp,"STUDIO_RULE_DEBUG":"0","PYTHONDONTWRITEBYTECODE":"1"}
            for room in rooms:
                run = subprocess.run([os.environ["COMSPEC"], "/d", "/c", str(export / "Launch.cmd"),
                                      "--level", room, "--smoke", "--mute"], cwd=tmp, env=env,
                                     timeout=30, capture_output=True, text=True)
                assert run.returncode == 0, (room,run.stdout,run.stderr)
            gate = subprocess.run([export / "runtime" / "python.exe","-B","-c",GATE],
                                  cwd=tmp, env=env, timeout=30, capture_output=True, text=True)
            assert gate.returncode == 0, (gate.stdout,gate.stderr)
            print(gate.stdout.strip())
        print(f"{sample}: {len(rooms)} Launch.cmd rooms, {len(cases)} editable scenarios, "
              f"{len(actual)} runtime game files, both single-root archives and engine source match.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, nargs="?", default=ROOT / "dist" / ".rules-stage")
    verify(parser.parse_args().stage.resolve())
