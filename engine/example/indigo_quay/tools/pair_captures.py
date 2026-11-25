"""Pair original and repainted native images and join the matched-time walks for review."""

import argparse
import json
import subprocess
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

VIEWS = {
    "spawn": "Opening camera",
    "landing": "Ferry Landing",
    "sunlit": "Open road",
    "tea": "Shaded tea counter",
    "gate": "Looking back through the gate",
    "peaches": "Mio's counter",
    "duel": "Indigo Lane",
    "crossing": "Canal Crossing",
    "captain": "Customs Square",
    "reopening": "The repaired fruit stall",
    "ending": "Return to the market",
}


def header(width: int, title: str) -> Image.Image:
    panel = width // 2
    height = round(panel * 0.046)
    strip = Image.new("RGB", (width, height), (30, 37, 46))
    ink = ImageDraw.Draw(strip)
    font = ImageFont.load_default(size=max(16, round(height * 0.47)))
    for side, name in enumerate(("Original", "Watercolor")):
        ink.text(
            (side * panel + height * 0.35, height * 0.22),
            name + "    /    " + title,
            font=font,
            fill=(249, 240, 219),
        )
    return strip


def pair(
    before: Path, after: Path, output: Path, only: list[str] | None = None
) -> None:
    a = json.loads((before / "walk.json").read_text())
    b = json.loads((after / "walk.json").read_text())
    for key in (
        "review_route",
        "size",
        "backend",
        "quality",
        "movie_frames",
        "movie_fps",
    ):
        if a[key] != b[key]:
            raise ValueError(f"Unmatched captures: {key}")
    output.mkdir(exist_ok=True, parents=True)
    views = {k: v for k, v in VIEWS.items() if not only or k in only}
    for name, title in views.items():
        with (
            Image.open(before / (name + ".jpg")) as left,
            Image.open(after / (name + ".jpg")) as right,
        ):
            if left.size != right.size or left.size != tuple(a["size"]):
                raise ValueError(f"Different native frame sizes at {name}.")
            strip = header(2 * left.width, title)
            plate = Image.new("RGB", (2 * left.width, left.height + strip.height))
            plate.paste(strip, (0, 0))
            plate.paste(left, (0, strip.height))
            plate.paste(right, (left.width, strip.height))
        plate.save(output / (name + ".jpg"), quality=92, subsampling=0, optimize=True)
    if a["movie_frames"] and only is None:
        from imageio_ffmpeg import get_ffmpeg_exe

        with TemporaryDirectory(prefix="quay-film-") as temp:
            label = Path(temp) / "title.png"
            header(1920, "Walk to the tea counter").save(label)
            subprocess.run(
                [
                    which("ffmpeg") or get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(before / "walk.mp4"),
                    "-i",
                    str(after / "walk.mp4"),
                    "-loop",
                    "1",
                    "-framerate",
                    "30",
                    "-i",
                    str(label),
                    "-filter_complex",
                    "[0:v]scale=960:540[a];[1:v]scale=960:540[b];[a][b]hstack=2[world];[2:v][world]vstack=inputs=2:shortest=1",
                    "-an",
                    "-frames:v",
                    str(a["movie_frames"]),
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-crf",
                    "19",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(output / "market-walk.mp4"),
                ],
                check=True,
            )
        print(f"Movie: {a['movie_frames']} frames at {a['movie_fps']}fps.")
    print(
        f"{len(views)} paired plates, {a['size'][0]}x{a['size'][1]} native pixels per view."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--only", choices=VIEWS, nargs="+")
    opts = cli.parse_args()
    pair(opts.before, opts.after, opts.output, opts.only)
