"""Drive a real 2 km cross-country run at 1080p using the player's ordinary controls."""

import argparse
import ctypes
import heapq
import sys
from functools import lru_cache
from math import atan2, degrees, floor, hypot
from statistics import median, quantiles
from time import perf_counter

import engine
from engine.example.forest.game import ForestGame
from engine.example.forest.survey import WADING_DEPTH
from engine.example.forest.wilderness import CHUNK
from engine.input import InputFrame, Key, Stick


def peak_mib() -> float:
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                *(
                    (k, ctypes.c_size_t)
                    for k in ("peak", "current", "qp", "q", "qnp", "qn", "pf", "ppf")
                ),
            ]

        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        current_process = ctypes.windll.kernel32.GetCurrentProcess
        current_process.restype = wintypes.HANDLE
        read_counters = ctypes.windll.psapi.GetProcessMemoryInfo
        read_counters.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(Counters),
            wintypes.DWORD,
        ]
        if not read_counters(current_process(), ctypes.byref(counters), counters.size):
            raise ctypes.WinError()
        return float(counters.peak) / 2**20
    import resource

    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / (2**20 if sys.platform == "darwin" else 1024)


def route(game: ForestGame, metres: float) -> list[tuple[int, int]]:
    """Find passable edges before timing. Each returned point is reached on foot."""
    world = game.world

    @lru_cache(maxsize=96)
    def blockers(cx: int, cz: int) -> tuple[tuple[float, float, float], ...]:
        return tuple(
            d
            for i in range(cx - 1, cx + 2)
            for j in range(cz - 1, cz + 2)
            for d in game.stream.chunk_obstacles(i, j)
        )

    @lru_cache(maxsize=18000)
    def segment(ax: int, az: int, bx: int, bz: int) -> bool:
        dx, dz = bx - ax, bz - az
        length = hypot(dx, dz)
        for x, z, r in blockers(floor(ax / CHUNK), floor(az / CHUNK)):
            if abs(x - ax) > 5 or abs(z - az) > 5:
                continue
            t = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / length**2))
            if hypot(ax + t * dx - x, az + t * dz - z) < r + 0.45:
                return False
        h = world.height_at(ax, az)
        for k in range(1, 7):
            x, z = ax + dx * k / 6, az + dz * k / 6
            nh = world.height_at(x, z)
            water = world.water_at(x, z)
            if abs(nh - h) > 0.81 * length / 6 or (
                water and water.depth > WADING_DEPTH - 0.04
            ):
                return False
            h = nh
        return True

    fx, fz = world.first_ford
    points = [(round(fx), round(fz))]
    accumulated = 0.0
    while accumulated < metres + 3:
        start = points[-1]
        directions = (
            (2, 0),
            (2, 2),
            (2, -2),
            (0, 2),
            (0, -2),
            (-2, 0),
            (-2, 2),
            (-2, -2),
        )
        prev: dict[tuple[int, int], tuple[int, int]] = {}
        dist = {start: 0.0}
        frontier = [(0.0, start)]
        while frontier:
            _, a = heapq.heappop(frontier)
            if a[0] >= start[0] + 62:
                break
            for dx, dz in directions:
                b = a[0] + dx, a[1] + dz
                if abs(b[1] - start[1]) > 100 or b[0] < start[0] - 55:
                    continue
                cost = dist[a] + hypot(dx, dz)
                if cost >= dist.get(b, float("inf")) or not segment(*a, *b):
                    continue
                dist[b] = cost
                prev[b] = a
                heapq.heappush(frontier, (cost + max(0, start[0] + 62 - b[0]), b))
        else:
            raise RuntimeError(f"No passable corridor around {start}")
        leg = []
        while a != start:
            leg.append(a)
            a = prev[a]
        for p in reversed(leg):
            accumulated += hypot(p[0] - points[-1][0], p[1] - points[-1][1])
            points.append(p)
    return points


class WildernessWalk(ForestGame):
    def __init__(self, seed: int, metres: float, condition: str) -> None:
        super().__init__(seed=seed, weather=condition, mute=True)
        self.path = route(self, metres)
        self.survey.x, self.survey.z = self.path[0]
        self.survey.ground = self.world.height_at(*self.path[0])
        self._sync_world()
        self.path_index = 1
        self.metres = metres
        self.warmup = 60
        self.stuck = 0
        self.frames_ms: list[float] = []
        self.crossings: list[float] = []
        self.chunk = floor(self.survey.x / CHUNK), floor(self.survey.z / CHUNK)
        self.crossed = False
        self.peak_tiles = 0
        self.next_log = 500

    def update(self, seconds: float) -> None:
        p = self.survey
        self.controls._focused = True
        if self.warmup:
            self.warmup -= 1
            super().update(1 / 30)
            return
        ms = seconds * 1000
        self.frames_ms.append(ms)
        if self.crossed:
            self.crossings.append(ms)
        if p.distance_walked >= self.metres:
            times = self.frames_ms
            print(
                f"{p.distance_walked:.1f} m, {len(times)} frames, median {median(times):.2f} ms, "
                f"p95 {quantiles(times, n=20, method='inclusive')[18]:.2f} ms, worst {max(times):.2f} ms, "
                f"{len(self.crossings)} crossings, slowest {max(self.crossings, default=0.0):.2f} ms, "
                f"peak process {peak_mib():.1f} MiB, peak resident tiles {self.peak_tiles}",
                flush=True,
            )
            engine.request_quit()
            return
        x, z = self.path[self.path_index]
        dx, dz = x - p.x, z - p.z
        if hypot(dx, dz) < 0.018:
            self.path_index += 1
            x, z = self.path[self.path_index]
            dx, dz = x - p.x, z - p.z
        heading = degrees(atan2(dx, dz))
        turn = (heading - p.yaw + 180) % 360 - 180
        dt = 0.12
        strength = min(1.0, hypot(dx, dz) * (1 + 1.65 * p.depth) / (5.4 * dt))
        InputFrame(
            held=frozenset({Key.SPACE}),
            left_stick=Stick(0, strength),
            mouse_delta_x=turn / 0.12,
        ).apply(self.controls)
        old = p.distance_walked
        super().update(dt)
        key = floor(p.x / CHUNK), floor(p.z / CHUNK)
        self.crossed = key != self.chunk
        self.chunk = key
        self.peak_tiles = max(self.peak_tiles, self.stream.resident_count)
        self.stuck = self.stuck + 1 if p.distance_walked - old < 0.0001 else 0
        if self.stuck > 12:
            raise RuntimeError(f"Blocked at {p.x, p.z} approaching {x, z}")
        if p.distance_walked >= self.next_log:
            print(f"Walked {self.next_log} m", flush=True)
            self.next_log += 500


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--metres", type=float, default=2000.0)
    parser.add_argument(
        "--weather", choices=("clear", "rain", "dynamic"), default="dynamic"
    )
    args = parser.parse_args()
    started = perf_counter()
    game = WildernessWalk(args.seed, args.metres, args.weather)
    print(f"Prepared world and walk in {perf_counter() - started:.1f} s", flush=True)
    game.run()
