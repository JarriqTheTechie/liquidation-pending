"""Conservative mesh bounds in the engine's left-handed clip space."""

from .geometry import Matrix, MeshData


type Bounds = tuple[float, float, float, float, float, float]
type Plane = tuple[float, float, float, float, int, int, int]


def mesh_bounds(geometry: MeshData) -> Bounds:
    vertices = geometry.vertices
    return (min(v.x for v in vertices), min(v.y for v in vertices), min(v.z for v in vertices),
            max(v.x for v in vertices), max(v.y for v in vertices), max(v.z for v in vertices))


def world_bounds(m: Matrix, bounds: Bounds) -> Bounds:
    """Enclose an affine-transformed box, including shear and negative scale."""
    x, y, z, xmax, ymax, zmax = bounds
    rx, ry, rz = (xmax-x)*.5, (ymax-y)*.5, (zmax-z)*.5
    x, y, z = x+rx, y+ry, z+rz
    cx = x*m[0] + y*m[4] + z*m[8] + m[12]
    cy = x*m[1] + y*m[5] + z*m[9] + m[13]
    cz = x*m[2] + y*m[6] + z*m[10] + m[14]
    dx = rx*abs(m[0]) + ry*abs(m[4]) + rz*abs(m[8])
    dy = rx*abs(m[1]) + ry*abs(m[5]) + rz*abs(m[9])
    dz = rx*abs(m[2]) + ry*abs(m[6]) + rz*abs(m[10])
    return cx-dx, cy-dy, cz-dz, cx+dx, cy+dy, cz+dz


def frustum(m: Matrix) -> list[Plane]:
    """Extract -w <= x,y <= w and 0 <= z <= w planes from a column-major matrix."""
    planes: list[Plane] = []
    for axis, sign, w in ((0,1,1), (0,-1,1), (1,1,1), (1,-1,1), (2,1,0), (2,-1,1)):
        a, b, c, d = (w*m[i+3] + sign*m[i+axis] for i in (0, 4, 8, 12))
        # A small outward offset keeps objects touching a plane through GPU float rounding.
        planes.append((a, b, c, d + 0.001, 3 if a >= 0 else 0, 4 if b >= 0 else 1, 5 if c >= 0 else 2))
    return planes


def visible(bounds: Bounds, planes: list[Plane]) -> bool:
    for a, b, c, d, ix, iy, iz in planes:
        if a*bounds[ix] + b*bounds[iy] + c*bounds[iz] + d < 0:
            return False
    return True
