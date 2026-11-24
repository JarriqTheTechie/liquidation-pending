"""Replay the first Alderwatch recording in a native 1080p window and report wall frame times."""

from math import atan2, degrees, hypot
from statistics import median, quantiles

import engine
from engine.example.forest.game import ForestGame
from engine.example.forest.layout import RECORDER_POSITIONS, STATIONS, TRAIL
from engine.input import InputFrame, Key

_STEP = 1 / 30
_WARMUP = 60


class FernHollowWalk(ForestGame):
    def __init__(self) -> None:
        super().__init__(mute=True)
        self.route = TRAIL[1 : TRAIL.index((STATIONS[0].x, STATIONS[0].z)) + 1]
        self.waypoint = 0
        self.frames = 0
        self.frame_times: list[float] = []

    def update(self, seconds: float) -> None:
        player = self.survey
        keys: frozenset[Key] = frozenset()
        heading, pitch = player.yaw, player.pitch
        self.controls._focused = True
        if self.frames >= _WARMUP:
            if self.frames > 700:
                raise RuntimeError("Replay could not reach the first recording")
            self.frame_times.append(seconds * 1000)
            if player.logged:
                times = self.frame_times
                percentiles = quantiles(times, n=100, method="inclusive")
                print(
                    f"Fern Hollow logged after {player.distance_walked:.1f} m. "
                    f"{len(times)} frames, median {median(times):.2f} ms, "
                    f"p95 {percentiles[94]:.2f} ms, p99 {percentiles[98]:.2f} ms, "
                    f"max {max(times):.2f} ms.",
                    flush=True,
                )
                engine.request_quit()
                return
            if self.waypoint < len(self.route):
                x, z = self.route[self.waypoint]
                dx, dz = x - player.x, z - player.z
                if hypot(dx, dz) <= 0.16:
                    self.waypoint += 1
                else:
                    heading, pitch = degrees(atan2(dx, dz)), 2.0
                    keys = frozenset({Key.W})
            else:
                x, z = RECORDER_POSITIONS[0]
                heading = degrees(atan2(x - player.x, z - player.z))
                # As the recorder runs, lower the camera from the trunk to the ground.
                pitch = 9.0 - 17.0 * player.recorded_seconds
                keys = frozenset({Key.E})
        turn = (heading - player.yaw + 180.0) % 360.0 - 180.0
        InputFrame(held=keys, mouse_delta_x=turn / 0.12).apply(self.controls)
        self.controls.mouse_delta_y = (player.pitch - pitch) / 0.12
        super().update(_STEP)
        self.frames += 1


if __name__ == "__main__":
    FernHollowWalk().run()
