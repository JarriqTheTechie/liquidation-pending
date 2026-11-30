"""Build and locate the engine's own shared library."""

from pathlib import Path
import sys


_SUFFIX = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
COLLISION_LIBRARY = Path(__file__).resolve().parents[1] / ".native" / ("lp_collision_v3" + _SUFFIX)
VECTOR_LIBRARY = COLLISION_LIBRARY.with_name("lp_vector_v1" + _SUFFIX)
