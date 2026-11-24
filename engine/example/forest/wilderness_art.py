"""Shared meshes and materials for the reserve, in metres with their base at local Y=0."""

from dataclasses import replace
from functools import cache
from pathlib import Path

from engine.assets import TextureData, load_png
from engine.geometry import MeshData, Position, Scale
from engine.scene import SceneObject

from .source_assets.wilderness_crowns import crown_mesh
from .source_assets.wilderness_floor import (
    DEADWOOD,
    ROCKS,
    UNDERSTORY,
    floor_asset,
)
from .source_assets.wilderness_species import TALL, canopy
from .stream_mesh import PreparedMesh
from .weather import ForestMaterial

NAMES = TALL + DEADWOOD + ROCKS + UNDERSTORY
__all__ = [
    "DEADWOOD",
    "NAMES",
    "ROCKS",
    "TALL",
    "UNDERSTORY",
    "asset_meshes",
    "asset_parts",
    "habitat_assets",
    "place_asset",
]
_ASSETS = Path(__file__).with_name("assets")
_HABITATS = {
    "old_growth": (
        ("douglas_fir", "western_hemlock", "young_hemlock", "young_fir", "snag"),
        (
            "sword_fern",
            "sword_fern",
            "deer_fern",
            "salal",
            "nurse_log",
            "moss_boulder",
            "splintered_stump",
        ),
    ),
    "upland": (
        ("douglas_fir", "young_fir", "broken_fir", "western_hemlock"),
        ("granite_slab", "huckleberry", "fir_seedling", "salal", "windfall", "cobbles"),
    ),
    "shore": (
        ("red_alder", "coppice_alder", "young_hemlock"),
        (
            "sedge",
            "rush",
            "reed_clump",
            "gravel_bar",
            "cobbles",
            "deer_fern",
            "windfall",
        ),
    ),
    "storm_gap": (
        ("snag", "broken_fir", "young_fir", "red_alder"),
        (
            "root_plate",
            "windfall",
            "splintered_stump",
            "huckleberry",
            "fir_seedling",
            "sedge",
            "nurse_log",
        ),
    ),
}


def habitat_assets(habitat: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Canopy and floor choices; repeated entries weight the woodland mixture."""
    return _HABITATS[habitat]


@cache
def asset_meshes(name: str, lod: int) -> tuple[MeshData, MeshData]:
    if name not in NAMES or lod not in (0, 1, 2):
        raise ValueError(f"Unknown reserve asset or detail tier: {name!r}, {lod}")
    if name in TALL and lod == 2:
        return MeshData([], []), crown_mesh(name)
    return canopy(name, lod) if name in TALL else floor_asset(name, lod)


@cache
def _materials() -> tuple[tuple[TextureData, ForestMaterial], ...]:
    solid = ForestMaterial(
        kind="solid",
        casts=True,
        detail=load_png(_ASSETS / "wilderness_surface_detail.png"),
    )
    foliage = ForestMaterial(
        kind="leaf", casts=True, mip_sheet="wilderness_leaves_mips.png"
    )
    return (
        (load_png(_ASSETS / "wilderness_surfaces.png"), solid),
        (load_png(_ASSETS / "wilderness_leaves.png"), foliage),
    )


@cache
def _distant_material() -> tuple[TextureData, ForestMaterial]:
    return load_png(_ASSETS / "wilderness_crowns.png"), ForestMaterial(
        kind="leaf", casts=True, mip_sheet="wilderness_crowns_mips.png"
    )


@cache
def asset_parts(name: str, lod: int = 1) -> tuple[SceneObject, ...]:
    """A shared template per nonempty material. Tier 0 is near, 1 stand, 2 distant."""
    if lod == 2 and name in TALL:
        tex, material = _distant_material()
        return (
            SceneObject(
                mesh=PreparedMesh.from_mesh(asset_meshes(name, lod)[1]),
                position=Position(),
                texture=tex,
                material=material,
            ),
        )
    return tuple(
        SceneObject(
            mesh=PreparedMesh.from_mesh(mesh),
            position=Position(),
            texture=texture,
            material=material,
        )
        for mesh, (texture, material) in zip(
            asset_meshes(name, lod), _materials(), strict=True
        )
        if mesh.indices
    )


def place_asset(
    name: str, lod: int, x: float, y: float, z: float, yaw: float = 0, scale: float = 1
) -> list[SceneObject]:
    return [
        replace(
            part,
            position=Position(x=x, y=y, z=z),
            rotation_y_degrees=yaw,
            scale=Scale(x=scale, y=scale, z=scale),
        )
        for part in asset_parts(name, lod)
    ]
