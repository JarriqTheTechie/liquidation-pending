"""Engine defaults for controller prompts and local player assignments."""

from dataclasses import dataclass
import json
from os import environ
import re
from typing import Literal, cast


type PromptLayout = Literal["auto", "xbox", "playstation", "nintendo", "generic"]
type XboxStyle = Literal["colored", "monochrome"]
_LAYOUTS = ("auto", "xbox", "playstation", "nintendo", "generic")
_STYLES = ("colored", "monochrome")


@dataclass(frozen=True, slots=True)
class ControllerSettings:
    layout: PromptLayout = "auto"
    xbox_style: XboxStyle = "colored"
    player1: str = "auto"
    player2: str = "auto"

    def __post_init__(self) -> None:
        if self.layout not in _LAYOUTS or self.xbox_style not in _STYLES:
            raise ValueError("Choose a supported controller prompt layout and Xbox icon style")
        for selection in (self.player1, self.player2):
            if not isinstance(selection, str) or (selection not in ("auto", "keyboard") and
                                                  not re.fullmatch(r"[0-9a-f]{32}", selection)):
                raise ValueError("Choose Auto, Keyboard or a detected controller")
        if self.player1 == self.player2 != "auto":
            raise ValueError("Assign each device to one player")

    @classmethod
    def from_studio(cls) -> "ControllerSettings":
        source = environ.get("STUDIO_CONTROLLER_SETTINGS")
        if not source:
            return cls()
        try:
            settings = json.loads(source)
            if isinstance(settings, dict):
                return cls(cast(PromptLayout, settings.get("layout", "auto")),
                           cast(XboxStyle, settings.get("xboxStyle", "colored")),
                           settings.get("player1", "auto"), settings.get("player2", "auto"))
        except (ValueError, TypeError):
            pass
        return cls()
