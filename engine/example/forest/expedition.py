"""A local field journal and checkpoint for each reproducible wilderness seed."""

from __future__ import annotations

import os
import secrets
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from math import floor
from pathlib import Path

from .layout import SPAWN

GENERATOR_VERSION = 1
MAP_CELL = 16


@dataclass(frozen=True, slots=True)
class Place:
    key: str
    name: str
    x: float
    z: float
    kind: str


@dataclass(frozen=True, slots=True)
class Checkpoint:
    x: float
    z: float
    yaw: float
    pitch: float
    walked: float
    logged: int
    clock: float
    wetness: float
    bearing: str


TRAILHEAD = Place("home", "Trailhead", *SPAWN, "trailhead")


def default_save_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "Alderwatch"


class Expedition:
    def __init__(self, seed: int, db: sqlite3.Connection) -> None:
        self.seed = seed
        self.db = db
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS generation (version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS checkpoint (
                    id INTEGER PRIMARY KEY, x REAL, z REAL, yaw REAL, pitch REAL,
                    walked REAL, logged INTEGER, clock REAL, wetness REAL, bearing TEXT);
                CREATE TABLE IF NOT EXISTS explored (
                    cx INTEGER, cz INTEGER, PRIMARY KEY (cx,cz)) WITHOUT ROWID;
                CREATE TABLE IF NOT EXISTS places (
                    key TEXT PRIMARY KEY, name TEXT, x REAL, z REAL, kind TEXT);
            """)
            row = db.execute("SELECT version FROM generation LIMIT 1").fetchone()
            if row is None:
                db.execute("INSERT INTO generation VALUES (?)", (GENERATOR_VERSION,))
            elif row[0] != GENERATOR_VERSION:
                raise ValueError(f"World {seed} uses generator version {row[0]}")
            self.log(TRAILHEAD)
        self._last_cell: tuple[int, int] | None = None
        self._unwritten: set[tuple[int, int]] = set()

    @classmethod
    def open(cls, directory: Path | None = None, seed: int | None = None) -> Expedition:
        if directory is None:
            return cls(seed if seed is not None else 0, sqlite3.connect(":memory:"))
        directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(directory / "index.sqlite3")) as index, index:
            index.execute(
                "CREATE TABLE IF NOT EXISTS active (id INTEGER PRIMARY KEY, seed TEXT)"
            )
            index.execute("BEGIN IMMEDIATE")
            active = index.execute("SELECT seed FROM active WHERE id=1").fetchone()
            if seed is None:
                seed = int(active[0]) if active else secrets.randbits(63)
            if not -(1 << 63) <= seed < (1 << 63):
                raise ValueError("Choose a signed 64-bit integer for the world seed")
            db = sqlite3.connect(directory / f"world-{seed}.sqlite3")
            try:
                result = cls(seed, db)
                index.execute(
                    "INSERT OR REPLACE INTO active VALUES (1,?)", (str(seed),)
                )
            except Exception:
                db.close()
                raise
        return result

    def restore(self) -> Checkpoint | None:
        row = self.db.execute(
            "SELECT x,z,yaw,pitch,walked,logged,clock,wetness,bearing FROM checkpoint WHERE id=1"
        ).fetchone()
        return Checkpoint(*row) if row else None

    def save(self, state: Checkpoint) -> None:
        with self.db:
            self._write_exploration()
            self.db.execute(
                "INSERT OR REPLACE INTO checkpoint VALUES (1,?,?,?,?,?,?,?,?,?)",
                (
                    state.x,
                    state.z,
                    state.yaw,
                    state.pitch,
                    state.walked,
                    state.logged,
                    state.clock,
                    state.wetness,
                    state.bearing,
                ),
            )
        self._unwritten.clear()

    def _write_exploration(self) -> None:
        # Each prepared sqlite3 step releases the GIL. Insert a whole stretch
        # with one statement per batch so a streaming worker cannot interrupt
        # the walking frame nine times whenever a new 16 m cell is entered.
        cells = list(self._unwritten)
        for i in range(0, len(cells), 256):
            batch = cells[i : i + 256]
            values = ",".join("(?,?)" for _ in batch)
            self.db.execute(
                f"INSERT OR IGNORE INTO explored VALUES {values}",
                [coordinate for cell in batch for coordinate in cell],
            )

    def explore(self, x: float, z: float) -> None:
        cx, cz = floor(x / MAP_CELL), floor(z / MAP_CELL)
        if self._last_cell != (cx, cz):
            self._unwritten.update(
                (cx + i, cz + j) for i in (-1, 0, 1) for j in (-1, 0, 1)
            )
            self._last_cell = cx, cz

    def revealed(self, x: float, z: float, radius: float) -> set[tuple[int, int]]:
        bounds = (
            floor((x - radius) / MAP_CELL),
            floor((x + radius) / MAP_CELL),
            floor((z - radius) / MAP_CELL),
            floor((z + radius) / MAP_CELL),
        )
        return {
            (cx, cz)
            for cx, cz in self._unwritten
            if bounds[0] <= cx <= bounds[1] and bounds[2] <= cz <= bounds[3]
        } | set(
            self.db.execute(
                "SELECT cx,cz FROM explored WHERE cx BETWEEN ? AND ? AND cz BETWEEN ? AND ?",
                bounds,
            )
        )

    def log(self, p: Place) -> bool:
        return (
            self.db.execute(
                "INSERT OR IGNORE INTO places VALUES (?,?,?,?,?)",
                (p.key, p.name, p.x, p.z, p.kind),
            ).rowcount
            == 1
        )

    def destinations(self) -> list[Place]:
        return [
            Place(*row)
            for row in self.db.execute(
                "SELECT key,name,x,z,kind FROM places ORDER BY rowid"
            )
        ]

    def close(self) -> None:
        try:
            with self.db:
                self._write_exploration()
        finally:
            self.db.close()
