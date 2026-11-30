"""Studio's opt-in line protocol for inspecting a running native rule session."""

from __future__ import annotations

import json
import os
from queue import Empty, Full, Queue
import sys
from threading import Thread
from typing import Any, Callable, TextIO

from ._runtime import Simulation, request_quit


class RuleDebugger:
    """The game thread owns state. Pipe workers only receive commands and publish immutable JSON."""

    def __init__(self, simulation: Simulation, snapshot: Callable[[], dict[str, Any]], *,
                 reader: TextIO, writer: TextIO, breakpoints: set[str] | None = None) -> None:
        self.simulation = simulation
        self.snapshot = snapshot
        self.breakpoints = set(breakpoints or ())
        self.commands: Queue[dict[str, Any]] = Queue(128)
        self.output: Queue[str] = Queue(512)
        self._step_rule = False
        self._stop_next_tick = False
        self._closed = False
        self._dropped = 0
        self._announced = False
        self._ticks_since_snapshot = 0
        self.pump: Callable[[], bool] | None = None

        def receive() -> None:
            try:
                for line in reader:
                    try:
                        command = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(command, dict):
                        self.commands.put(command)
            except (OSError, ValueError):
                pass
            finally:
                self.commands.put({"command": "detach"})

        def publish() -> None:
            try:
                while True:
                    line = self.output.get()
                    writer.write("STUDIO_RULE " + line + "\n")
                    writer.flush()
            except (BrokenPipeError, OSError, ValueError):
                self._closed = True

        Thread(target=receive, name="Studio rule controls", daemon=True).start()
        Thread(target=publish, name="Studio rule trace", daemon=True).start()

    @classmethod
    def from_environment(cls, simulation: Simulation, snapshot: Callable[[], dict[str, Any]]) -> RuleDebugger | None:
        if os.environ.get("STUDIO_RULE_DEBUG") != "1":
            return None
        ids = json.loads(os.environ.get("STUDIO_RULE_BREAKPOINTS", "[]"))
        return cls(simulation, snapshot, reader=sys.stdin, writer=sys.stdout,
                   breakpoints={i for i in ids if isinstance(i, str)})

    def send(self, packet: dict[str, Any], *, important: bool = False) -> None:
        if self._closed:
            return
        if self._dropped:
            packet = {**packet, "dropped": self._dropped}
        line = json.dumps(packet, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        try:
            self.output.put_nowait(line)
        except Full:
            self._dropped += 1
            if important:
                try:
                    self.output.get_nowait()
                except Empty:
                    pass
                self.output.put_nowait(line)
        else:
            self._dropped = 0

    def trace(self, record: dict[str, Any]) -> None:
        self.send({"type": "trace", "record": record})
        if self._step_rule and record.get("ruleId") and record.get("status") in ("matched", "condition false"):
            self._step_rule = False
            self.simulation.pause()
            self.status("rule", rule=record["ruleId"], event=record)
            self._wait_for_command()

    def status(self, reason: str, *, rule: str | None = None, event: dict[str, Any] | None = None) -> None:
        state = self.snapshot()
        self.send({"type": "debug", "reason": reason, "paused": self.simulation.paused, "state": state,
                   "tick": state.get("tick", 0), "room": state.get("room", ""), "rule": rule,
                   "event": event}, important=True)

    def _command(self, message: dict[str, Any], *, inside: bool) -> bool:
        name = message.get("command")
        if name == "breakpoints":
            self.breakpoints = {i for i in message.get("ids", ()) if isinstance(i, str)}
        elif name in ("resume", "detach"):
            self._step_rule = self._stop_next_tick = False
            self.simulation.resume()
            self.status(str(name))
            self._closed = name == "detach"
            return True
        elif name == "pause":
            self.simulation.pause()
            self.status("paused")
        elif name in ("stepRule", "stepTick"):
            self._step_rule = name == "stepRule"
            self._stop_next_tick = name == "stepTick"
            self.simulation.resume()
            # At a sheet breakpoint the current rule is already on the stack.
            # An ordinary tick pause needs one whole tick before the next stop.
            if self._stop_next_tick and not inside:
                self.simulation.pause()
                self.simulation.step()
            self.status(str(name))
            return True
        elif name == "state":
            self.status("state")
        return False

    def frame(self, _seconds: float = 0.) -> None:
        if not self._announced:
            self._announced = True
            self.status("connected")
        while not self._closed:
            try:
                command = self.commands.get_nowait()
            except Empty:
                break
            self._command(command, inside=False)

    def tick_finished(self) -> None:
        self._ticks_since_snapshot += 1
        if self._stop_next_tick:
            self._stop_next_tick = False
            self.simulation.pause()
            self.status("tick")
        elif self.simulation.paused:
            self.status("tick")
        elif self._ticks_since_snapshot >= 120:
            self._ticks_since_snapshot = 0
            self.status("snapshot")

    def before_rule(self, rule: dict[str, Any], event: dict[str, Any]) -> None:
        if self._closed or self._step_rule or self._stop_next_tick or rule["id"] not in self.breakpoints:
            return
        self._step_rule = False
        self.simulation.pause()
        self.status("breakpoint", rule=rule["id"], event=event)
        self._wait_for_command()

    def _wait_for_command(self) -> None:
        while not self._closed:
            try:
                command = self.commands.get(timeout=.04)
            except Empty:
                if self.pump is not None and self.pump():
                    self.simulation.resume()
                    self._closed = True
                    request_quit()
                continue
            if self._command(command, inside=True):
                return
