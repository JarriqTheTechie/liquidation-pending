"""Build a sample from a fresh wheel install and retain its export for Windows VM verification.

python -m tests.verify_project_export WHEEL NEW_WORK_FOLDER [--runtime-zip ARCHIVE]
On the target machine copy only the "Portable game" folder and run Launch.cmd --verify.
Launching without arguments runs the playable checkpoint workshop.
"""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv

from tests.verify_wheel import DEFAULT_WINDOW


def verify(wheel: Path, work: Path, runtime_zip: Path | None) -> None:
    work = work.resolve()
    work.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[1]
    project = work / "my game"
    python = work / "install/Scripts/python.exe"
    venv.EnvBuilder(with_pip=False).create(work / "install")
    subprocess.run([sys.executable, "-m", "pip", "--python", python, "install", "--no-deps", "--no-index",
                    wheel.resolve()], cwd=work, check=True)

    def cli(*args: str | Path, success: bool = True) -> str:
        proc = subprocess.run([python, "-I", "-m", "engine", *args], cwd=work, capture_output=True, text=True,
                              timeout=180)
        assert (proc.returncode == 0) == success, (proc.returncode, proc.stdout, proc.stderr)
        return proc.stdout + proc.stderr

    cli("new", project)
    main = project / "main.py"
    assert main.read_text() == "import engine\nengine.run()\n"
    subprocess.run([python, "-I", "-c", DEFAULT_WINDOW], cwd=project, check=True, timeout=45)

    examples = repo / "engine/example"
    levels = project / "levels"
    for name in ("arrival", "landing"):
        shutil.copytree(examples / "levels" / name, levels / name)
        shutil.copyfile(examples / "levels" / f"{name}.json", levels / f"{name}.json")
    arrival = levels / "arrival.json"
    scene = json.loads(arrival.read_text())
    right = next(row for row in scene["models"] if row.get("name") == "exit_gate")
    right["prefab"] = "second.prefab.json"
    prefab = levels / "arrival/gate.prefab.json"
    shutil.copyfile(prefab, prefab.with_name("second.prefab.json"))
    arrival.write_text(json.dumps(scene), encoding="utf-8")
    shutil.copyfile(examples / "level_workshop.py", project / "workshop.py")
    (project / "tests").mkdir()
    support = ["tests/__init__.py", "tests/gpu_readback.py", "tests/export_probe.py"]
    for name in support:
        shutil.copyfile(repo / name, project / name)
    script = ("import sys\nif '--verify' in sys.argv:\n    from tests.export_probe import verify\n    verify()\n"
              "else:\n    from workshop import main\n    main()\n")
    main.write_text(script, encoding="utf-8")
    config = project / "project.toml"
    config.write_text('scenes = ["levels/arrival.json", "levels/landing.json"]\nfiles = '
                      + json.dumps(["workshop.py", *support]) + "\n", encoding="utf-8")
    cli("new", project)
    assert main.read_text() == script and "workshop.py" in config.read_text()

    output = work / "Windows export"
    texture = prefab.with_name("paint.png")
    backup = texture.with_suffix(".bak")
    texture.rename(backup)
    for diagnostic in (cli("assets", arrival, success=False), cli("export", project, output, success=False)):
        missing = diagnostic.split("paint.png (missing)\n", 1)[1].splitlines()[:2]
        assert any("placement 'checkpoint' -> prefab 'gate.prefab.json'" in line for line in missing), missing
        assert any("placement 'exit_gate' -> prefab 'second.prefab.json'" in line for line in missing), missing
    assert not output.exists()
    backup.rename(texture)
    report = cli("assets", project)
    assert report.count("levels/arrival/paint.png (") == 1
    (project / "unreferenced.bin").write_bytes(b"exclude me")
    assert "checksum mismatch" in cli("export", project, output, "--runtime-zip", main, success=False)
    assert not output.exists()
    options = ["--runtime-zip", str(runtime_zip.resolve())] if runtime_zip else []
    cli("export", project, output, *options)
    assert "already exists" in cli("export", project, output, success=False)
    assert not (output / "game/unreferenced.bin").exists()
    for file in (output / "game").rglob("*"):
        if file.is_file():
            relative = file.relative_to(output / "game")
            assert file.read_bytes() == (project / relative).read_bytes()
    size = sum(p.stat().st_size for p in (output / "game").rglob("*") if p.is_file())
    assert report.rstrip().endswith(f"Total present: {size} bytes"), report
    assert (output / "runtime/LICENSE.txt").is_file()
    assert (output / "runtime/engine/.native/LICENSE.txt").is_file()

    # Move the artifact and the original project so source-relative fallbacks fail.
    portable = work / "Portable game"
    output.rename(portable)
    project.rename(work / "source after export")
    clean = work / "unrelated cwd"
    clean.mkdir()
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
    env.update(PATH="", PYTHONHOME=str(clean / "absent"), PYTHONPATH=str(clean / "absent"))
    cmd = Path(env["SystemRoot"]) / "System32/cmd.exe"
    for driver in ("direct3d12", "vulkan"):
        result = subprocess.run([cmd, "/d", "/c", str(portable / "Launch.cmd"), "--verify"], cwd=clean,
                                env={**env, "SDL_GPU_DRIVER": driver}, capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, (driver, result.stdout, result.stderr)
        assert "pixels matched" in result.stdout, result.stdout
        print(f"{driver}: {result.stdout.strip()}")
    print(f"Exported {size} project bytes. Copy to the target machine: {portable}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--runtime-zip", type=Path)
    args = parser.parse_args()
    verify(args.wheel, args.work, args.runtime_zip)
