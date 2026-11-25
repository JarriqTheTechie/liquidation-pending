"""An ordinary input recording of the ferry approach, the shaded tea counter and the gate."""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, radians, sin

from engine.input import InputDevice, InputFrame, Key, Stick


@dataclass(frozen=True)
class Beat:
    name: str
    x: float
    z: float
    aim: tuple[float, float] | None = None
    speaker: str = ""
    hold: int = 32


# The landing opens to the west. Tea casts its measured afternoon shade on the
# street at (-6.45, 17.7). Mio's counter across the road receives open sky.
ROUTE = (
    Beat("landing", 0, 0, (0, 17.9), hold=248),
    Beat("basket", -3.28, 3.04, (-4.5, 4), "Sota", 45),
    Beat("sunlit", -3.7, 12.4, (-2.1, 26), hold=18),
    Beat("tea", -6.45, 17.75, (-4.2, 18), "Ume", 96),
    Beat("above_gate", -1.2, 21.5, (0, 30), hold=15),
    Beat("gate", -1.2, 21.5, (0, 14.0), hold=80),
    Beat("peaches", 3.45, 10.8, (4.5, 10), "Mio", 60),
)


class FerryWalk:
    def __init__(self) -> None:
        self.index = 0
        self.dwell = 0
        self.line_time = 0
        self.arrived = False
        self.spoke = False
        self.read_line = ""
        self.last_mark = ""

    @property
    def done(self) -> bool:
        return self.index >= len(ROUTE)

    def step(self, game) -> tuple[InputFrame, str | None]:
        if self.done:
            return InputFrame(), None
        beat = ROUTE[self.index]
        m = game.mission
        at = m.player.position
        dx, dz = beat.x - at.x, beat.z - at.z
        distance = hypot(dx, dz)
        self.arrived |= distance < 0.045
        if self.arrived:
            self.dwell += 1
        # Move with the same camera-relative analog input a player uses. Hold
        # keyboard Enter for one tick per line, so text and prompts remain live.
        az = radians(game.yaw)
        strength = min(0.90, distance * 5) if not self.arrived else 0.0
        left = Stick(
            (dx * cos(az) - dz * sin(az)) * strength / max(distance, 0.001),
            (dx * sin(az) + dz * cos(az)) * strength / max(distance, 0.001),
        )
        look_x, look_z = (
            beat.aim
            if beat.aim and (self.arrived or distance < 1.7)
            else (beat.x, beat.z)
        )
        angle = degrees(atan2(look_x - at.x, look_z - at.z))
        delta = (angle - game.yaw + 180) % 360 - 180
        turn = max(-1.5, min(1.5, delta))
        talk = False
        mark = None
        if (
            self.arrived
            and (not beat.speaker or self.spoke)
            and self.dwell >= beat.hold
            and not m.dialogue
            and abs(delta) < 2
        ):
            if not beat.speaker:
                mark = beat.name
            self.index += 1
            self.arrived = self.spoke = False
            self.dwell = self.line_time = 0
            self.read_line = ""
        elif self.arrived and beat.speaker and self.dwell > 36 and abs(delta) < 4:
            if m.dialogue:
                if m.speaker != beat.speaker:
                    raise RuntimeError(
                        f"Reached {m.speaker} instead of {beat.speaker} at {at}"
                    )
                self.spoke = True
                if m.dialogue != self.read_line:
                    self.line_time = 0
                    self.read_line = m.dialogue
                self.line_time += 1
                if self.line_time == 20 and self.last_mark != beat.name:
                    mark = beat.name
                    self.last_mark = mark
                talk = self.line_time == beat.hold
            elif not self.spoke:
                talk = self.dwell % 8 == 0
        frame = InputFrame(
            held=frozenset({Key.ENTER}) if talk else frozenset(),
            left_stick=left,
            mouse_delta_x=turn / 0.13,
            active_device=InputDevice.KEYBOARD,
            focused=True,
        )
        return frame, mark
