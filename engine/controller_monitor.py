"""Stream SDL controller status to the Studio controller settings dialog."""

from collections import Counter
import ctypes as c
from dataclasses import dataclass, field
import json
from time import monotonic, sleep
from typing import Any

from . import _handles as h, sdl
from .control_prompts import _uses_xbox_style, gamepad_button_label
from .controller_settings import ControllerSettings
from .input import GamepadButton, GamepadState, _TRIGGER_BUTTONS, _describe_gamepad, _stick, trigger_pressed


@dataclass(slots=True)
class _Device:
    handle: h.Gamepad
    state: GamepadState = field(default_factory=GamepadState)
    lit_until: dict[GamepadButton, float] = field(default_factory=dict)
    held_triggers: set[GamepadButton] = field(default_factory=set)

    def sample(self, api: sdl.SDL, instance: int, now: float) -> dict[str, Any]:
        axis = api.SDL_GetGamepadAxis
        left = _stick(axis(self.handle, 0), axis(self.handle, 1))
        right = _stick(axis(self.handle, 2), axis(self.handle, 3))
        buttons = [button for button in GamepadButton
                   if button not in _TRIGGER_BUTTONS.values() and api.SDL_GetGamepadButton(self.handle, button.value)]
        self.held_triggers = {button for index, button in _TRIGGER_BUTTONS.items()
                              if trigger_pressed(axis(self.handle, index), button in self.held_triggers)}
        buttons.extend(self.held_triggers)
        # Keep a quick tap visible long enough for the renderer's next update.
        self.lit_until = {button: expiry for button, expiry in self.lit_until.items() if expiry > now}
        self.lit_until.update((button, now + .22) for button in buttons)
        family = "xbox" if _uses_xbox_style(self.state) else self.state.family.value
        return dict(id=self.state.identity, instanceId=instance, name=self.state.name, family=family,
                    buttonIds=sorted(b.name for b in self.lit_until),
                    buttons=sorted({gamepad_button_label(b, self.state) for b in self.lit_until}),
                    left=dict(x=round(left.x, 2), y=round(left.y, 2)),
                    right=dict(x=round(right.x, 2), y=round(right.y, 2)))


def _present(api: sdl.SDL) -> set[int]:
    count = c.c_int()
    ids = api.SDL_GetGamepads(count)
    if not ids:
        return set()
    try:
        return {ids[index] for index in range(count.value)}
    finally:
        api.SDL_free(c.cast(ids, c.c_void_p))


def monitor() -> None:
    api = sdl.load()
    api.SDL_SetMainReady()
    api.SDL_SetHint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", b"1")
    api.SDL_Init(sdl.INIT_GAMEPAD)
    devices: dict[int, _Device] = {}
    baseline = ControllerSettings()
    previous = None
    try:
        while True:
            api.SDL_PumpEvents()
            event = sdl.Event()
            while api.SDL_PollEvent(event):
                if event.type == sdl.EVENT_GAMEPAD_REMAPPED and event.gamepad.which in devices:
                    device = devices[event.gamepad.which]
                    _describe_gamepad(api, device.handle, device.state, baseline)
            present = _present(api)
            for instance in devices.keys() - present:
                api.SDL_CloseGamepad(devices.pop(instance).handle)
            for instance in sorted(present - devices.keys()):
                if handle := api.SDL_OpenGamepad(instance):
                    device = devices[instance] = _Device(handle)
                    _describe_gamepad(api, handle, device.state, baseline)
            now = monotonic()
            current = [device.sample(api, instance, now) for instance, device in devices.items()]
            counts = Counter(device["id"] for device in current)
            for row in current:
                if counts[row["id"]] > 1:
                    row["id"] = None
            if current != previous:
                print(json.dumps(dict(devices=current)), flush=True)
                previous = current
            sleep(.02)
    except BrokenPipeError:
        pass
    finally:
        for device in devices.values():
            api.SDL_CloseGamepad(device.handle)
        api.SDL_Quit()


if __name__ == "__main__":
    monitor()
