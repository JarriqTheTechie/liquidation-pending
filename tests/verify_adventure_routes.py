"""Replay the complete campaign from a new game, optionally paced against a wall clock."""

import argparse
import json
import time
from pathlib import Path

from engine.adventure import AdventureCampaign, AdventureGame
from engine.adventure_playtest import CampaignPilot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--early", action="store_true")
    parser.add_argument("--errands", action="store_true", help="Include optional jobs and dialogue decisions")
    parser.add_argument(
        "--realtime", action="store_true", help="Pace the native inputs against a monotonic wall clock"
    )
    args = parser.parse_args()
    campaign = AdventureCampaign.load(args.project)
    game = AdventureGame(campaign)
    start = time.monotonic()
    result = CampaignPilot(game, realtime=args.realtime).campaign_route(
        early=args.early, include_errands=args.errands
    )
    result["wallSeconds"] = round(time.monotonic() - start, 2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
