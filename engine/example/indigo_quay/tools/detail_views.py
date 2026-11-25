"""Matched inspection angles of the actual playable cast and foreground street hardware."""

from math import cos, radians, sin
from unittest.mock import patch

from engine.example.indigo_quay.game import IndigoQuay
from engine.example.stormbell.game import look_at
from engine.geometry import Position
from profiling import indigo_quay as profile

DETAILS = {
    58: "hair-cuffs",
    94: "hand",
    153: "counter",
    196: "coping",
    218: "frontage",
    242: "canvas",
    307: "branches",
}


def capture_details(args):
    advance = IndigoQuay.advance

    def frame(g, cmd):
        advance(g, cmd)
        name = DETAILS.get(g.mission.ticks)
        if not name:
            return
        p = g.mission.player.position
        yaw = radians(g.mission.player.yaw)

        def relative(x, y, z):
            return p + Position(
                x=x * cos(yaw) + z * sin(yaw), y=y, z=z * cos(yaw) - x * sin(yaw)
            )

        if name == "hair-cuffs":
            eye, focus = relative(0.74, 1.56, 1.56), relative(0, 1.23, 0)
        elif name == "hand":
            # Aim at the live right-hand socket, respecting the arm's current stride.
            hand = g.cast["ren"].model.part("Hand.R").to_world(Position())
            eye = hand + Position(x=0.53, y=0.17, z=0.68)
            focus = hand + Position(y=-0.02)
        elif name == "counter":
            eye, focus = (
                Position(x=-2.7, y=1.66, z=30.3),
                Position(x=-6.5, y=0.97, z=31.1),
            )
        elif name == "coping":
            eye, focus = (
                Position(x=-5.8, y=0.88, z=5.1),
                Position(x=-8.15, y=0.07, z=6.4),
            )
        elif name == "frontage":
            eye, focus = (
                Position(x=-7.2, y=0.58, z=34.7),
                Position(x=-7.9, y=0.11, z=32.8),
            )
        elif name == "canvas":
            eye, focus = Position(x=2.4, y=1.8, z=4.9), Position(x=8.5, y=2.65, z=8.4)
        else:
            eye, focus = (
                Position(x=-3.7, y=1.9, z=-0.7),
                Position(x=-7.9, y=3.3, z=-1.6),
            )
        look_at(g.camera, eye, focus)
        g.camera.teleport(g.camera.position)
        g.hud.update(g.mission, g.controls, g.camera, hidden=True)

    with (
        patch.object(IndigoQuay, "advance", frame),
        patch.dict(profile.MARKS, DETAILS, clear=True),
    ):
        profile.verify(args)
