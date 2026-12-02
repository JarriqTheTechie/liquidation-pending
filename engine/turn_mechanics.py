"""Local, pass-and-play tactics boards placed in exploration rooms."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from math import isfinite
from typing import Any

from .assets import TextureData
from .geometry import Color, WHITE
from .input import Controls
from .scene import Scene
from .ui import Anchor, Label, ScreenLayout
from .vector import VectorArtwork
from .world2d import Sprite, Transform2D, Vec2


def _integer(row: Mapping[str, Any], key: str, default: int, low: int, high: int = 1000) -> int:
    value = row.get(key, default)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} must be a whole number between {low} and {high}")
    return value


def _rect(row: Mapping[str, Any]) -> tuple[float, float, float, float]:
    values = tuple(row.get(key) for key in ("x", "y", "width", "height"))
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) for v in values):
        raise ValueError("Tactics placements need finite x, y, width and height")
    x, y, w, h = (float(row[key]) for key in ("x", "y", "width", "height"))
    if w <= 0 or h <= 0:
        raise ValueError("Tactics placements need positive width and height")
    return x, y, w, h


@dataclass(frozen=True, slots=True)
class Unit:
    id: str
    side: str
    initiative: int
    health: int
    ap: int
    cell: int
    authored: bool = True


@dataclass(frozen=True, slots=True)
class TurnSpec:
    id: str
    origin: Vec2
    size: Vec2
    columns: int
    rows: int
    costs: tuple[int, ...]
    move_cost: int
    attack_cost: int
    undo_limit: int
    units: tuple[Unit, ...]

    @classmethod
    def read(cls, stages: object) -> TurnSpec | None:
        if not isinstance(stages, (list, tuple)):
            raise ValueError("mechanics.stages must be an array")
        relevant = [s for s in stages if isinstance(s, dict) and s.get("kind") in ("tactics-board", "tactics-unit", "movement-cost")]
        if not relevant:
            return None
        boards = [s for s in relevant if s["kind"] == "tactics-board"]
        if len(boards) != 1:
            raise ValueError("Place one tactics board in the room before adding units or terrain")
        board = boards[0]
        x, y, w, h = _rect(board)
        ident = board.get("id")
        if not isinstance(ident, str) or not ident:
            raise ValueError("Give the tactics board a local ID")
        cols, rows = _integer(board, "columns", 6, 2, 16), _integer(board, "rows", 4, 2, 16)
        ap = _integer(board, "actionPoints", 3, 1, 100)
        cost = _integer(board, "moveCost", 1, 1, 100)
        costs = [cost] * (rows * cols)
        cw, ch = w / cols, h / rows
        units: list[Unit] = []
        for stage in relevant:
            if stage["kind"] == "movement-cost":
                sx, sy, sw, sh = _rect(stage)
                cells = [i for i in range(len(costs)) if sx <= x + (i % cols + .5) * cw < sx + sw
                         and sy <= y + (i // cols + .5) * ch < sy + sh]
                if not cells:
                    raise ValueError("Place the movement cost zone over at least one board cell center")
                terrain = _integer(stage, "cost", 2, 0, 100)
                for cell in cells:
                    costs[cell] = terrain
        for stage in relevant:
            if stage["kind"] != "tactics-unit":
                continue
            sx, sy, sw, sh = _rect(stage)
            col, r = int((sx + sw / 2 - x) // cw), int((sy + sh / 2 - y) // ch)
            cell = r * cols + col
            if not 0 <= col < cols or not 0 <= r < rows or costs[cell] == 0 or any(p.cell == cell for p in units):
                raise ValueError("Place each tactics unit on its own walkable board cell")
            side, name = stage.get("side", "blue"), stage.get("id")
            if not isinstance(name, str) or not name or any(p.id == name for p in units):
                raise ValueError("Give each tactics unit a unique ID")
            if not isinstance(side, str) or not side.strip():
                raise ValueError("Give the tactics unit a side")
            units.append(Unit(name, side.strip(), _integer(stage, "initiative", 10, -1000), _integer(stage, "health", 3, 1),
                              _integer(stage, "actionPoints", 0, 0, 100) or ap, cell))
        sides = {p.side for p in units}
        for side in ("blue", "red"):
            if len(sides) >= 2:
                break
            if side in sides:
                continue
            open_cells = [i for i, c in enumerate(costs) if c and all(p.cell != i for p in units)]
            if not open_cells:
                raise ValueError("The board needs at least two walkable starting cells for opposing units")
            side_id = f"{ident}-{side}"
            while any(u.id == side_id for u in units):
                side_id += "-unit"
            units.append(Unit(side_id, side, 10 if not units else 9, 3, ap, open_cells[0 if not units else -1],
                              authored=False))
            sides.add(side)
        units.sort(key=lambda u: -u.initiative)
        return cls(ident, Vec2(x, y), Vec2(w, h), cols, rows, tuple(costs), cost, _integer(board, "attackCost", 1, 1, 100),
                   _integer(board, "undoLimit", 8, 0, 100), tuple(units))

    def center(self, cell: int) -> Vec2:
        return self.origin + Vec2((cell % self.columns + .5) * self.size.x / self.columns,
                                  (cell // self.columns + .5) * self.size.y / self.rows)


@dataclass(frozen=True, slots=True)
class Piece:
    cell: int
    hp: int


@dataclass(frozen=True, slots=True)
class Action:
    kind: str
    who: str
    before: Piece
    after: Piece
    cost: int


_PAWN = TextureData(width=7, height=8, rgba=bytes(v for line in (
    "..###..", ".#####.", ".#####.", "..###..", "...#...", "..###..", ".#####.", "#######")
    for ch in line for v in ((255, 255, 255, 255) if ch == "#" else (0, 0, 0, 0))))
_SIDE_MARK = TextureData(width=1, height=1, rgba=b"\xff" * 4)
_SIDE_TONES = (Color(.45, .90, 1.), Color(1., .53, .38), Color(.69, .92, .38), Color(.83, .57, 1.))


def _board_art(spec: TurnSpec, *, overlay: bool = False) -> TextureData:
    edge_size = 12 if overlay else 6
    width, height = spec.columns * edge_size, spec.rows * edge_size
    pixels = bytearray()
    for row in range(height):
        for col in range(width):
            x, y = col // edge_size, row // edge_size
            cost = spec.costs[y * spec.columns + x]
            border = row % edge_size == 0 or col % edge_size == 0
            if overlay:
                inner_edge = row % edge_size == 1 or col % edge_size == 1
                color = ((21, 28, 36, 220) if border else (225, 238, 246, 150) if inner_edge
                         else (21, 28, 36, 180) if cost == 0 else (232, 150, 66, 110) if cost > spec.move_cost
                         else (0, 0, 0, 0))
            else:
                base = ((21, 28, 36) if border or cost == 0 else (137, 101, 49) if cost > spec.move_cost
                        else (74, 99, 111) if (x + y) % 2 else (61, 85, 99))
                color = (*base, 245)
            pixels.extend(color)
    return TextureData(width=width, height=height, rgba=bytes(pixels))


class RoomTurns:
    """A board commits turn effects to Rules only after the local player confirms the turn."""

    def __init__(self, spec: TurnSpec, scene: Scene, emit: Callable[..., None],
                 saved: Mapping[str, Any] | None = None, *,
                 graphics: Mapping[str, str | TextureData | VectorArtwork] | None = None) -> None:
        self.spec, self.emit, self.scene = spec, emit, scene
        self.units = {u.id: u for u in spec.units}
        self.pieces = {u.id: Piece(u.cell, u.health) for u in spec.units}
        self.index, self.round, self.points = 0, 1, spec.units[0].ap
        self.started = self.open = self.finished = False
        self.undo_floor = 0
        self.pending: list[Action] = []
        self.message = ""
        self.cell_size = Vec2(spec.size.x / spec.columns, spec.size.y / spec.rows)
        images = graphics or {}
        image = images.get(spec.id)
        mount = spec.origin + spec.size * .5
        self.board_art = Sprite(image or _board_art(spec), size=spec.size, layer=12,
                                transform=Transform2D(position=mount))
        scene.add(self.board_art)
        if image:
            scene.add(Sprite(_board_art(spec, overlay=True), size=spec.size, layer=13,
                             transform=Transform2D(position=mount), sampling="nearest"))
        unit_layer = 14 if image else 13
        self.art: dict[str, Sprite] = {}
        self.side_marks: dict[str, Sprite] = {}
        sides = list(dict.fromkeys(u.side for u in spec.units))
        for u in spec.units:
            tone = _SIDE_TONES[sides.index(u.side) % len(_SIDE_TONES)]
            texture = images.get(u.id) if u.authored else None
            sprite = Sprite(texture or _PAWN, layer=unit_layer, size=self.cell_size * .65,
                            tint=WHITE if texture else tone)
            self.art[u.id] = sprite
            scene.add(sprite)
            if texture:
                marker = Sprite(_SIDE_MARK, layer=unit_layer + 1, tint=tone,
                                size=Vec2(self.cell_size.x * .46, self.cell_size.y * .06),
                                transform=Transform2D(position=Vec2(0, self.cell_size.y * .43), parent=sprite.transform))
                self.side_marks[u.id] = marker
                scene.add(marker)
        self.hud = Label("", layout=ScreenLayout(anchor=Anchor.BOTTOM_LEFT, inset_x=12, inset_y=49, height=11,
                         reference_height=360, fit=(.95, .04), tint=Color(.91, .96, 1.)))
        scene.add(self.hud)
        if saved:
            self._restore(saved)
        self._draw(False)

    @property
    def active(self) -> Unit:
        return self.spec.units[self.index]

    def _publish(self, name: str, points: int) -> None:
        self.emit("tactics." + name, self.spec.id, unit=self.active.id, side=self.active.side,
                  round=self.round, points=points)

    def _act(self, kind: str, who: str, after: Piece, cost: int) -> bool:
        if cost > self.points:
            self.message = f"Need {cost} AP"
            return False
        self.pending.append(Action(kind, who, self.pieces[who], after, cost))
        self.pieces[who], self.points = after, self.points - cost
        self.undo_floor = max(self.undo_floor, len(self.pending) - self.spec.undo_limit)
        self.message = ""
        return True

    def _move(self, dx: int, dy: int) -> bool:
        piece = self.pieces[self.active.id]
        x, y = piece.cell % self.spec.columns + dx, piece.cell // self.spec.columns + dy
        cell = y * self.spec.columns + x
        if (not 0 <= x < self.spec.columns or not 0 <= y < self.spec.rows or not self.spec.costs[cell]
                or any(p.hp and p.cell == cell for p in self.pieces.values())):
            self.message = "Cell blocked"
            return False
        return self._act("move", self.active.id, replace(piece, cell=cell), self.spec.costs[cell])

    def _strike(self, target: str | None = None) -> bool:
        a = self.pieces[self.active.id].cell
        for u in self.spec.units:
            p = self.pieces[u.id]
            dist = abs(a % self.spec.columns - p.cell % self.spec.columns) + abs(a // self.spec.columns - p.cell // self.spec.columns)
            if p.hp and u.side != self.active.side and dist == 1 and (target is None or target == u.id):
                applied = self._act("attack", u.id, replace(p, hp=p.hp - 1), self.spec.attack_cost)
                if applied:
                    self.message = f"Hit {u.id}: {p.hp - 1} HP"
                return applied
        self.message = "No adjacent rival"
        return False

    def _click(self, point: Vec2) -> None:
        delta = point - self.spec.origin
        x, y = int(delta.x // self.cell_size.x), int(delta.y // self.cell_size.y)
        if not 0 <= x < self.spec.columns or not 0 <= y < self.spec.rows:
            return
        cell = y * self.spec.columns + x
        actor = self.pieces[self.active.id]
        dx, dy = x - actor.cell % self.spec.columns, y - actor.cell // self.spec.columns
        occupant = next((u for u in self.spec.units if self.pieces[u.id].hp and self.pieces[u.id].cell == cell), None)
        if occupant and occupant.side != self.active.side and abs(dx) + abs(dy) == 1:
            self._strike(occupant.id)
        elif occupant:
            self.message = f"{occupant.id}: {self.pieces[occupant.id].hp} HP, initiative {occupant.initiative}"
        elif abs(dx) + abs(dy) == 1:
            self._move(dx, dy)
        else:
            self.message = f"Entry cost {self.spec.costs[cell]} AP" if self.spec.costs[cell] else "Impassable cell"

    def _undo(self) -> None:
        if len(self.pending) <= self.undo_floor:
            self.message = "No action to undo"
            return
        action = self.pending.pop()
        self.points += action.cost
        self.pieces[action.who] = action.before
        self.message = "Undone"

    def _commit(self) -> None:
        ap = self.active.ap
        for action in self.pending:
            ap -= action.cost
            if action.kind == "move":
                self._publish("unit_moved", ap)
            self._publish("points_changed", ap)
            if ap == 0:
                self._publish("points_exhausted", ap)
        self._publish("unit_committed", self.points)
        self._publish("turn_ended", self.points)
        self.pending.clear()
        self.undo_floor = 0
        if len({u.side for u in self.spec.units if self.pieces[u.id].hp}) <= 1:
            self._publish("round_ended", self.points)
            self.finished = True
            return
        index = (self.index + 1) % len(self.spec.units)
        while not self.pieces[self.spec.units[index].id].hp:
            index = (index + 1) % len(self.spec.units)
        wrapped = index <= self.index
        if wrapped:
            self._publish("round_ended", self.points)
            self.round += 1
        self.index, self.points = index, self.spec.units[index].ap
        self.message = ""
        if wrapped:
            self._publish("round_started", self.points)
        self._publish("turn_started", self.points)

    def snapshot(self) -> dict[str, Any]:
        start = dict(self.pieces)
        for act in reversed(self.pending):
            start[act.who] = act.before
        return {"unit": self.active.id, "round": self.round, "started": self.started, "finished": self.finished,
                "pieces": {k: [p.cell, p.hp] for k, p in start.items()}, "undoFloor": self.undo_floor,
                "pending": [[a.kind, a.who, a.after.cell] for a in self.pending]}

    def _restore(self, snapshot: Mapping[str, Any]) -> None:
        data, active_id, round_no = snapshot.get("pieces"), snapshot.get("unit"), snapshot.get("round")
        if not isinstance(data, dict) or set(data) != set(self.units) or not isinstance(active_id, str) or active_id not in self.units:
            return
        if type(round_no) is not int or round_no < 1:
            return
        restored = {}
        occupied: set[int] = set()
        for name, state in data.items():
            if not isinstance(state, list) or len(state) != 2 or any(type(v) is not int for v in state):
                return
            cell, hp = state
            if (not 0 <= cell < len(self.spec.costs) or not self.spec.costs[cell] or not 0 <= hp <= self.units[name].health
                    or (hp and cell in occupied)):
                return
            if hp:
                occupied.add(cell)
            restored[name] = Piece(cell, hp)
        if not restored[active_id].hp:
            return
        self.pieces = restored
        self.index = next(i for i, u in enumerate(self.spec.units) if u.id == active_id)
        self.points, self.round = self.active.ap, round_no
        self.started = snapshot.get("started") is True
        self.finished = len({self.units[k].side for k,p in self.pieces.items() if p.hp}) == 1
        pending = snapshot.get("pending")
        if self.finished or not isinstance(pending, list):
            return
        for action in pending[:self.active.ap]:
            if not isinstance(action, list) or len(action) != 3:
                break
            kind, who, cell = action
            if kind == "move" and who == active_id and type(cell) is int and 0 <= cell < len(self.spec.costs):
                prev = self.pieces[active_id].cell
                dx, dy = cell % self.spec.columns - prev % self.spec.columns, cell // self.spec.columns - prev // self.spec.columns
                if abs(dx) + abs(dy) != 1 or not self._move(dx, dy):
                    break
            elif kind == "attack" and isinstance(who, str) and self._strike(who):
                continue
            else:
                break
        floor = snapshot.get("undoFloor")
        if type(floor) is int:
            self.undo_floor = max(self.undo_floor, min(len(self.pending), floor))
        self.message = ""

    def _draw(self, nearby: bool, controls: Controls | None = None) -> None:
        for u in self.spec.units:
            p, art = self.pieces[u.id], self.art[u.id]
            art.visible, art.transform.position = p.hp > 0, self.spec.center(p.cell)
            art.size = self.cell_size * (.85 if self.open and u == self.active else .65)
            if marker := self.side_marks.get(u.id):
                marker.visible = art.visible
        if not controls or not (nearby or self.open):
            self.hud.text = ""
            return
        label = controls.action_label
        toggle = label("tactics.toggle")
        if not self.open:
            self.hud.text = f"{toggle}  Play tactics board"
            return
        title = f"Round {self.round}   {self.active.side} / {self.active.id}   AP {self.points}/{self.active.ap}"
        help_text = f"{toggle} close"
        if self.finished:
            title = self.active.side + " wins"
        else:
            directions = "/".join(label("tactics." + key) for key in ("left", "right", "up", "down"))
            help_text = (f"{label('tactics.select')} or {directions} move   {label('tactics.strike')} strike   "
                         f"{label('tactics.undo')} undo   {label('tactics.commit')} commit   {help_text}")
        self.hud.text = f"{title}   {self.message or help_text}"

    def step(self, controls: Controls, player_position: Vec2) -> bool:
        x, y = player_position.x - self.spec.origin.x, player_position.y - self.spec.origin.y
        nearby = -32 <= x <= self.spec.size.x + 32 and -32 <= y <= self.spec.size.y + 32
        if controls.action_pressed("tactics.toggle") and (self.open or nearby):
            self.open = not self.open
            self.message = ""
            if self.open and not self.started:
                self.started = True
                self._publish("round_started", self.points)
                self._publish("turn_started", self.points)
            self._draw(nearby, controls)
            return True
        if self.open and not self.finished:
            for action, dx, dy in (("tactics.left", -1, 0), ("tactics.right", 1, 0),
                                   ("tactics.up", 0, -1), ("tactics.down", 0, 1)):
                if controls.action_pressed(action):
                    self._move(dx, dy)
                    break
            else:
                if controls.action_pressed("tactics.undo"):
                    self._undo()
                elif controls.action_pressed("tactics.strike"):
                    self._strike()
                elif controls.action_pressed("tactics.commit"):
                    self._commit()
                elif controls.action_pressed("tactics.select") and (point := controls.pointer_press or controls.pointer):
                    self._click(self.scene.camera2d.screen_to_world(point, self.scene.viewport))
        self._draw(nearby, controls)
        return self.open
