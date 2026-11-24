"""Compare warm process pools on independent Forest terrain tiles, without rendering."""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from statistics import median
from time import perf_counter

from engine.example.forest.stream_mesh import PreparedMesh
from engine.example.forest.wilderness import World
from engine.example.forest.wilderness_stream import _terrain


TILES = tuple((x, z) for z in range(-1, 3) for x in range(2, 8))
WORKERS = (1, 2, 4, 6, 8, 10, 12)


def terrain_bytes(tile: tuple[int, int]) -> tuple[bytes, ...]:
    ground, water = _terrain(World(0), *tile, 1)
    buffers: list[bytes] = []
    for mesh in (ground, water):
        packed = PreparedMesh.from_mesh(mesh)
        buffers.extend((packed.vertex_bytes(), packed.packed_indices))
    return tuple(buffers)


def warm_worker() -> None:
    terrain_bytes((0, 0))


def main() -> None:
    reference = tuple(map(terrain_bytes, TILES))
    print(f"{len(TILES)} tiles, {sum(len(b) for tile in reference for b in tile)} bytes", flush=True)
    timings: dict[int, list[float]] = {workers: [] for workers in WORKERS}
    # Reverse the second sweep so each pool size runs both earlier and later.
    for sweep in (WORKERS, WORKERS[::-1]):
        for workers in sweep:
            with ProcessPoolExecutor(workers, mp_context=get_context("spawn"),
                                     initializer=warm_worker) as pool:
                if tuple(pool.map(terrain_bytes, TILES)) != reference:
                    raise RuntimeError("Warmup produced different terrain")
                for _ in range(3):
                    start = perf_counter()
                    result = tuple(pool.map(terrain_bytes, TILES))
                    elapsed = (perf_counter() - start) * 1000
                    if result != reference:
                        raise RuntimeError("Measured batch produced different terrain")
                    timings[workers].append(elapsed)
            recent = " / ".join(f"{ms:.1f}" for ms in timings[workers][-3:])
            print(f"{workers:2} workers | {recent} ms", flush=True)
    print("Median milliseconds per 24-tile batch")
    for workers, values in timings.items():
        print(f"{workers:2} workers | {median(values):.1f} ms")


if __name__ == "__main__":
    main()
