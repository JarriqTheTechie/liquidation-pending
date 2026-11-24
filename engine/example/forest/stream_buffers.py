"""Stream trees and terrain into shared vertex/index allocations on the native device."""

from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass

from engine import _gpu_types as t
from engine import _handles as h
from engine import _mesh as mesh
from engine import sdl
from engine.scene import _Resident, _UploadedMesh

from .stream_mesh import PreparedMesh


@dataclass(slots=True)
class _Allocation:
    users: int
    owner: ExitStack

    def release(self) -> None:
        self.users -= 1
        if self.users == 0:
            self.owner.close()


class StreamBuffers:
    """Recycle idle allocations and give each mesh its own binding offsets."""

    def __init__(self, api: sdl.SDL, device: h.Device) -> None:
        self.api, self.device = api, device
        self._idle: dict[tuple[int, int], list[h.Buffer]] = {}
        self._available_bytes = 0
        self._closed = False

    def _take(self, usage: int, size: int, owner: ExitStack) -> h.Buffer:
        capacity = max(4096, 1 << (size - 1).bit_length())
        key = (usage, capacity)
        idle = self._idle.get(key)
        if idle:
            handle = idle.pop()
            self._available_bytes -= capacity
        else:
            handle = self.api.SDL_CreateGPUBuffer(
                self.device, t.BufferCreateInfo(usage=usage, size=capacity)
            )
        owner.callback(self._return, key, handle)
        return handle

    def _return(self, key: tuple[int, int], handle: h.Buffer) -> None:
        idle = self._idle.setdefault(key, [])
        if (
            not self._closed
            and len(idle) < 6
            and self._available_bytes + key[1] <= 32 * 1024**2
        ):
            idle.append(handle)
            self._available_bytes += key[1]
        else:
            self.api.SDL_ReleaseGPUBuffer(self.device, handle)

    def close(self) -> None:
        self._closed = True
        for idle in self._idle.values():
            for handle in idle:
                self.api.SDL_ReleaseGPUBuffer(self.device, handle)
        self._idle.clear()
        self._available_bytes = 0

    def stage(
        self, geometries: Sequence[PreparedMesh], pending: ExitStack
    ) -> dict[int, _Resident[_UploadedMesh]]:
        # An individual material needs its own draw, not its own GPU allocation.
        # Bound each block so a long-lived shared tree cannot pin an entire region.
        groups: list[list[PreparedMesh]] = []
        used = 0
        for geometry in geometries:
            size = len(geometry.vertex_bytes()) + len(geometry.packed_indices)
            if not groups or used + size > 2 * 1024**2:
                groups.append([])
                used = 0
            groups[-1].append(geometry)
            used += size
        blocks: list[bytes] = []
        copies: list[tuple[int, t.BufferRegion]] = []
        uploaded: dict[int, _Resident[_UploadedMesh]] = {}
        offset = 0
        for group in groups:
            vs = sum(len(g.vertex_bytes()) for g in group)
            ix = sum((len(g.packed_indices) + 3) & ~3 for g in group)
            with ExitStack() as handles:
                vb = self._take(mesh.BUFFER_VERTEX, vs, handles)
                ib = self._take(mesh.BUFFER_INDEX, ix, handles)
                allocation = _Allocation(1, handles.pop_all())
                pending.callback(allocation.release)
            copies.append((offset, t.BufferRegion(buffer=vb, size=vs)))
            copies.append((offset + vs, t.BufferRegion(buffer=ib, size=ix)))
            blocks.extend(g.vertex_bytes() for g in group)
            vo = io = 0
            for g in group:
                owner = pending.enter_context(ExitStack())
                allocation.users += 1
                owner.callback(allocation.release)
                draw = _UploadedMesh(
                    t.BufferBinding(buffer=vb, offset=vo),
                    t.BufferBinding(buffer=ib, offset=io),
                    len(g.indices),
                    g.bounds,
                )
                uploaded[id(g)] = _Resident(draw, owner)
                indices = g.packed_indices
                pad = -len(indices) % 4
                blocks.extend((indices, bytes(pad)))
                vo += len(g.vertex_bytes())
                io += len(indices) + pad
            offset += vs + ix
        if copies:
            with mesh._staged_copy(self.api, self.device, b"".join(blocks)) as (
                copy,
                staging,
            ):
                for start, destination in copies:
                    src = t.TransferBufferLocation(
                        transfer_buffer=staging, offset=start
                    )
                    # This buffer may still be sampled by the previous frame.
                    # SDL cycles to another backing store only when it is in use.
                    self.api.SDL_UploadToGPUBuffer(copy, src, destination, True)
        return uploaded
