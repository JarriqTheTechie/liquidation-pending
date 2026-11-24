"""Hand the GIL back to the render thread during CPU-heavy terrain preparation."""

from threading import local
from time import perf_counter, sleep

_clock = local()
_WORK_SECONDS = 0.0011
_REST_SECONDS = 0.0006


def start_stream_worker() -> None:
    """Enable pacing for this executor thread; synchronous loads stay unpaced."""
    _clock.deadline = perf_counter() + _WORK_SECONDS


def yield_stream() -> None:
    deadline = getattr(_clock, "deadline", None)
    if deadline is not None and perf_counter() >= deadline:
        # A nonzero sleep also makes a worker ineligible for immediate
        # rescheduling on Windows while SDL returns to the main Python thread.
        sleep(_REST_SECONDS)
        _clock.deadline = perf_counter() + _WORK_SECONDS
