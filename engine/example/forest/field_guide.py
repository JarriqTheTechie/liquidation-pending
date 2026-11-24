"""Pixel-anchored field notes and survey prompts."""

from math import atan2, degrees

from engine import Anchor, Text
from engine.geometry import Color

from .forest_audio import STATION_SECONDS
from .layout import RECORDER_POSITIONS, SPAWN, STATIONS
from .survey import REACH, SAMPLES, Survey
from .terrain import height_at

_PAPER = Color(0.99, 0.96, 0.84)
_AMBER = Color(1.0, 0.78, 0.40)
_INK = Color(0.085, 0.102, 0.082)
_DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
_HABITATS = {
    "shore": "Riparian woodland",
    "old_growth": "Old-growth forest",
    "storm_gap": "Storm clearing",
    "upland": "Granite uplands",
}


def direction(angle: float) -> str:
    return _DIRECTIONS[int((angle + 22.5) % 360 // 45)]


def field_notes(
    survey: Survey,
    *,
    paused: bool,
    journal: bool,
    tutorial: bool,
    habitat: str = "",
    place_name: str = "",
) -> tuple[Text, ...]:
    labels: list[Text] = []

    def label(
        text: str, anchor: Anchor, x: int, y: int, size: int = 2, color: Color = _PAPER
    ) -> None:
        # A one-pixel outline under the paper-colored glyphs stays legible against birch and sky.
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            labels.append(Text(text, anchor, x + dx, y + dy, size, _INK))
        labels.append(Text(text, anchor, x, y, size, color))

    tl, bl = Anchor.TOP_LEFT, Anchor.BOTTOM_LEFT
    if paused:
        label("FIELD SURVEY PAUSED", Anchor.CENTER, 0, -24, 3)
        label("Click or press E to resume", Anchor.CENTER, 0, 24)
        label("Esc to quit", Anchor.CENTER, 0, 54, color=_AMBER)
        return tuple(labels)

    station = survey.target
    if habitat:
        label("ALDERWATCH  /  BACKCOUNTRY", tl, 32, 28, color=_AMBER)
        label(place_name or _HABITATS.get(habitat, "Woodland"), tl, 32, 58, 3)
        if place_name:
            label(_HABITATS.get(habitat, "Woodland"), tl, 32, 98)
    else:
        label("ALDERWATCH  /  ACOUSTIC SURVEY", tl, 32, 28, color=_AMBER)
    if not habitat and station:
        label(station.name, tl, 32, 58, 3)
        rx, rz = RECORDER_POSITIONS[survey.logged]
        bearing = degrees(atan2(rx - survey.x, rz - survey.z))
        label(
            f"{survey.logged + 1:02} / 03    {round(survey.target_distance):d} m {direction(bearing)}",
            tl,
            32,
            98,
        )
    elif not habitat:
        label("Survey complete", tl, 32, 58, 3)
        label("3 recordings archived", tl, 32, 98)

    label(f"Facing {direction(survey.yaw)}", Anchor.TOP_RIGHT, 32, 28)
    if journal:
        label("FIELD JOURNAL", bl, 32, 193, color=_AMBER)
        rise = round(survey.ground - height_at(*SPAWN))
        label(
            f"{round(survey.distance_walked)} m walked   {rise:+d} m relative to trailhead",
            bl,
            32,
            162,
        )
        for i, site in enumerate(STATIONS):
            sample = SAMPLES[i] if i < survey.logged else "Record pending"
            label(f"{i + 1}. {site.name}  /  {sample}", bl, 32, 131 - i * 29)
        label("Tab  Close journal", bl, 32, 30)
    elif survey.last_log_seconds > 0:
        label(f"Archived  /  {SAMPLES[survey.logged - 1]}", bl, 32, 64, color=_AMBER)
        label(
            "Tab  Field journal" if station else "Tab  Field journal     R  New survey",
            bl,
            32,
            32,
        )
    elif station and survey.target_distance <= REACH:
        if survey.recorded_seconds:
            bars = min(
                10, int(10 * survey.recorded_seconds / STATION_SECONDS[survey.logged])
            )
            label(
                "Recording  [" + "=" * bars + "." * (10 - bars) + "]",
                bl,
                32,
                32,
                color=_AMBER,
            )
        else:
            label("Hold E to record the birdsong", bl, 32, 32, color=_AMBER)
    elif habitat:
        label("Tab  Field map", bl, 32, 32)
    elif survey.at_boundary:
        label("Reserve boundary  /  Return to the trail", bl, 32, 32)
    elif not station:
        label("Tab  Field journal     R  New survey", bl, 32, 32)
    elif tutorial:
        label("Follow the trail to the amber recorder flags.", bl, 32, 64)
        label("WASD walk   Click to look   Space run   Tab journal", bl, 32, 32)
    return tuple(labels)
