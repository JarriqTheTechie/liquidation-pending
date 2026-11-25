"""Launch Stormbell at 1080p from the engine checkout."""

import argparse
import os

from .game import Stormbell


def main() -> None:
    parser = argparse.ArgumentParser(description="Stormbell | The Silent Summit")
    parser.add_argument(
        "--quality", choices=("performance", "cinematic"), default="performance"
    )
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--mute", action="store_true")
    parser.add_argument(
        "--backend",
        choices=("direct3d12", "vulkan", "metal"),
        help="Select an SDL GPU driver available on this machine",
    )
    opts = parser.parse_args()
    if opts.backend:
        os.environ["SDL_GPU_DRIVER"] = opts.backend
    Stormbell(cinematic=opts.quality == "cinematic", mute=opts.mute).run(
        fullscreen=opts.fullscreen
    )


if __name__ == "__main__":
    main()
