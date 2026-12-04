"""Textured 2D triangles. Positions and UVs use the sprite's normalized image coordinates."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class ArtVertex:
    x: float
    y: float
    u: float
    v: float
    weights: tuple[tuple[str,float], ...] = ()


@dataclass(frozen=True, slots=True)
class PolygonArt:
    vertices: tuple[ArtVertex, ...]
    triangles: tuple[tuple[int,int,int], ...]

    @classmethod
    def read(cls, data: object) -> "PolygonArt":
        if not isinstance(data,dict) or not isinstance(data.get("vertices"),list) or not isinstance(data.get("triangles"),list):
            raise ValueError("Expected textured mesh vertices and triangle indices")
        vertices=[]
        for row in data["vertices"]:
            if not isinstance(row,dict) or any(type(row.get(k)) not in (int,float) or not isfinite(row[k]) for k in ("x","y","u","v")):
                raise ValueError("Mesh vertices need finite positions and UV coordinates")
            if not (0<=row["u"]<=1 and 0<=row["v"]<=1):
                raise ValueError("Mesh UV coordinates must be within the image")
            weights=row.get("weights",{})
            if (not isinstance(weights,dict) or any(not isinstance(b,str) or not b or type(w) not in (int,float) or
                    not isfinite(w) or w<=0 for b,w in weights.items()) or weights and abs(sum(weights.values())-1)>1e-5):
                raise ValueError("Bone weights must be positive and add to one")
            vertices.append(ArtVertex(row["x"],row["y"],row["u"],row["v"],tuple(weights.items())))
        triangles=data["triangles"]
        if not triangles or any(not isinstance(t,list) or len(t)!=3 or
                any(type(i) is not int or not 0<=i<len(vertices) for i in t) or len(set(t))!=3 for t in triangles):
            raise ValueError("Mesh triangles need three distinct vertex indices")
        return cls(tuple(vertices),tuple(tuple(t) for t in triangles))

    def record(self) -> dict:
        return {"vertices":[{"x":p.x,"y":p.y,"u":p.u,"v":p.v,**({"weights":dict(p.weights)} if p.weights else {})}
                            for p in self.vertices],"triangles":self.triangles}

    def vertex_data(self, positions: tuple[tuple[float,float], ...] | None = None):
        for triangle in self.triangles:
            for i in triangle:
                p=self.vertices[i]
                x,y=positions[i] if positions is not None else (p.x,p.y)
                yield (x,y,0, 0,0,0, p.u,p.v, 1,1,1)
