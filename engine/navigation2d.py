"""Walkable world-space polygons and directed traversal links for 2D agents."""
from collections import deque
from dataclasses import dataclass
from .world2d import Vec2


def point(row):
    return Vec2(row["x"],row["y"])


def contains(vertices, position):
    inside=False
    for a,b in zip(vertices,(*vertices[1:],vertices[0])):
        if (a.y>position.y)!=(b.y>position.y) and position.x<(b.x-a.x)*(position.y-a.y)/(b.y-a.y)+a.x:
            inside=not inside
    return inside


@dataclass(frozen=True,slots=True)
class Link2D:
    start: Vec2
    end: Vec2
    kind: str


class Navigation2D:
    def __init__(self, document):
        self.document=document
        self.regions={}
        self.connections={}
        for row in document.get("regions",[]):
            name=row["id"]
            vertices=tuple(point(v) for v in row["points"])
            if not isinstance(name,str) or not name or name in self.regions or len(vertices)<3:
                raise ValueError("Use a unique walkable region name and at least three vertices")
            self.regions[name]=vertices
            self.connections[name]=[]
        for row in document.get("links",[]):
            start,end,kind=point(row["start"]),point(row["end"]),row["kind"]
            source,destination=self.region(start),self.region(end)
            if source is None or destination is None or kind not in ("walk","jump","drop","ladder"):
                raise ValueError("Place both navigation link ends inside walkable regions")
            self.connections[source].append((destination,Link2D(start,end,kind)))
            if row.get("bidirectional",False):
                reverse={"jump":"drop","drop":"jump"}.get(kind,kind)
                self.connections[destination].append((source,Link2D(end,start,reverse)))

    def region(self,position):
        return next((key for key,polygon in self.regions.items() if contains(polygon,position)),None)

    def passage(self,current,goal):
        start,end=self.region(current),self.region(goal)
        if start is None or end is None or start==end:return None
        visited={start}
        queue=deque([(start,None)])
        while queue:
            here,first=queue.popleft()
            for there,link in self.connections[here]:
                if there in visited:continue
                step=first or link
                if there==end:return step
                visited.add(there)
                queue.append((there,step))
        return None
