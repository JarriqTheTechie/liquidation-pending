"""Author the native vector street plates and title illustration for After the Sirens.

All dimensions inside a facade are street-level units. Its local origin is the
left edge at the pavement. Each block has its own storefronts and alley views.
"""

from contextlib import contextmanager
from math import cos, pi, sin
from pathlib import Path
from random import Random
from xml.sax.saxutils import escape


ART = Path(__file__).resolve().parent / "demo_bronx" / "art"
INK = "#221d23"
IRON = "#293134"
GOLD = "#f0bd77"
PAPER = "#e7c893"


def n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if not float(v).is_integer() else str(int(v))


def point(x, y):
    return f"{n(x)} {n(y)}"


def tint(a, b, t):
    return "#" + "".join(f"{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (1,3,5))


class Drawing:
    def __init__(self, width, height, title, seed):
        self.lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                      f"<title>{escape(title)}</title>"]
        self.rng = Random(seed)

    @contextmanager
    def group(self, transform="", name=""):
        self.lines.append("<g" + (f' id="{name}"' if name else "") +
                          (f' transform="{transform}"' if transform else "") + ">")
        yield
        self.lines.append("</g>")

    def local(self, x, y, sx=1, sy=None):
        scale = "" if sx == 1 and sy is None else f" scale({n(sx)} {n(sx if sy is None else sy)})"
        return self.group(f"translate({point(x,y)})" + scale)

    @contextmanager
    def wash(self, opacity):
        self.lines.append(f'<g fill-opacity="{opacity}">')
        yield
        self.lines.append("</g>")

    def path(self, d, fill=INK, edge=None, weight=1):
        if d:
            stroke = "" if edge is None else f' stroke="{edge}" stroke-width="{n(weight)}" stroke-linejoin="bevel"'
            self.lines.append(f'<path d="{d}" fill="{fill}"{stroke}/>')

    def lineset(self, lines, color, weight=1):
        self.path("".join("M" + " ".join(point(*p) for p in line) for line in lines), "none", color, weight)

    def rect(self, x, y, w, h, color, edge=None, weight=1):
        self.path(f"M{point(x,y)}h{n(w)}v{n(h)}h{n(-w)}Z", color, edge, weight)

    def oval(self, x, y, rx, ry, fill, edge=None, weight=1):
        stroke = "" if edge is None else f' stroke="{edge}" stroke-width="{n(weight)}"'
        self.lines.append(f'<ellipse cx="{n(x)}" cy="{n(y)}" rx="{n(rx)}" ry="{n(ry)}" fill="{fill}"{stroke}/>')

    def poly(self, pts, color, edge=None, weight=1):
        self.path("M"+" ".join(point(*p) for p in pts)+"Z", color, edge, weight)

    def gradient(self, ident, colors, direction=("0%","0%","0%","100%")):
        a,b,c,d=direction
        self.lines.append(f'<defs><linearGradient id="{ident}" x1="{a}" y1="{b}" x2="{c}" y2="{d}">' +
                          "".join(f'<stop offset="{p}%" stop-color="{co}"/>' for p,co in colors) +
                          "</linearGradient></defs>")

    def save(self, filename):
        (ART / filename).write_text("\n".join(self.lines+["</svg>",""]), encoding="utf8")


# Condensed shop signs use an original single-line show-card alphabet. Outlining
# the letters keeps the exact brushwork in builds without shipping a font.
GLYPHS = {
    "A":"M0 10 3 0 6 10M1 6.5H5", "B":"M.5 10V0H3.3Q8 0 5 4L3.5 4.8H.8M3.3 4.8Q7 4.7 6 8Q5.8 10 3.3 10Z",
    "C":"M6 1.6Q4.9 -.6 2.2 .5Q-.3 1 .2 6Q.2 10 3.7 10Q5.3 10 6.2 8.3",
    "D":"M.5 10V0H2.8Q6.3 .1 6.3 5T2.8 10Z", "E":"M6.2 .2H.5V9.8H6.2M.6 4.8H5",
    "F":"M6 .2H.5V10M.6 4.8H5","G":"M6 1.8Q4.8 -.5 2 .5Q0 1 .2 6Q0 10 3.4 10Q5.2 10 6 8.7V5.7H3.5",
    "H":"M.5 0V10M6 0V10M.5 5H6","I":"M.5 .2H5.5M3 .2V9.8M.5 9.8H5.5",
    "J":"M6 0V7Q6 10 3.5 10Q.5 10 .5 7.4","K":"M.5 0V10M6 0 .6 5.8M2.7 3.7 6.4 10",
    "L":"M.5 0V9.8H6.1","M":"M.5 10V.3L3.3 6 6.2 .3V10","N":"M.5 10V0L6 9.9V0",
    "O":"M3.2 .2Q.2 .1 .2 5T3.2 9.8Q6.3 10 6.3 5T3.2 .2Z",
    "P":"M.5 10V.2H3.4Q6.5 .2 6.2 2.8Q6 5.4 3.2 5.4H.7",
    "Q":"M3.2 .2Q.2 .1 .2 5T3.2 9.8Q6.3 10 6.3 5T3.2 .2ZM3.6 7.1 6.7 10.6",
    "R":"M.5 10V.2H3.4Q6.5 .2 6.2 2.8Q6 5.4 3.2 5.4H.7M3.1 5.4 6.6 10",
    "S":"M6 1.7Q4.5 -.5 1.8 .6Q-.3 1.8 .7 3.4Q1.6 4.9 4.1 5.4Q7 6.3 5.8 8.7Q4 11.5 .2 8.8",
    "T":"M0 .2H6.4M3.2 .3V10","U":"M.5 0V7.4Q.5 10 3.3 10Q6 10 6 7.4V0",
    "V":"M0 0 3.2 10 6.5 0","W":"M0 0 1.1 10 3.4 4.5 5.5 10 6.7 0",
    "X":"M.1 0 6.2 10M6.2 0 .1 10","Y":"M0 0 3.1 5.3 6.4 0M3.1 5.3V10",
    "Z":"M0 .2H6L.1 9.8H6.2","1":"M1 2.7 3.3 .4V10M.5 10H6","2":"M0 2.3Q2.4 -2 5.4 1.3Q7.1 3.7 3.4 6.4L.4 9.8H6.2",
    "3":"M0 1.5Q2.8 -.4 5.4 .9Q7.2 3.7 3.1 5Q7.2 5.4 5.7 8.6Q3.5 11.2 0 8.9",
    "4":"M5 .1 .4 6.6H6.5M5 .1V10","5":"M6 .2H1L.5 4.8Q6.2 2.8 6 7.5Q5.5 11.4 .3 8.9",
    "6":"M5.6 .3Q0 1.8 .4 7Q1 11.5 5.2 9Q7.3 5.4 3.5 4.9L.5 6",
    "7":"M0 .2H6.4L2.4 10","8":"M3.2 .2Q-2 .2 1.6 4.4L4.6 5.8Q9 9.5 3.4 10Q-2 9.6 1.3 6.1L4.8 4.1Q8.2 .6 3.2 .2Z",
    "9":"M1 9.7Q6.4 8 6.1 3Q5.5 -1.4 1.1 1Q-.8 4.6 3 5.1L6.1 4",
    "0":"M3.2 .2Q.2 .1 .2 5T3.2 9.8Q6.3 10 6.3 5T3.2 .2Z",
    "'":"M2 .2 1.5 2.2","-":"M.2 5.5H4.8","&":"M6.5 6 3.9 9.2Q.5 11.6 .4 7.7Q.3 6.4 3.1 4.4Q6 2.6 4.3 .8Q1.4 -.6 1.4 2Q.8 4.1 6.5 10",
}


def lettering(a, words, cx, y, max_width, height, color, weight=1.35, italic=False):
    stride = 8.7
    units = len(words) * stride - 2.1
    sy = height / 10
    sx = min(sy, max_width / units)
    with a.group(f"translate({point(cx-units*sx/2,y)}) scale({n(sx*10)} {n(sy*10)}) scale(.1)"):
        for i,char in enumerate(words):
            if char in GLYPHS:
                with a.group(f"translate({n(i*stride)} 0)" + (" skewX(-9)" if italic else "")):
                    a.path(GLYPHS[char], "none", color, weight)


MATERIALS = [
    ("#be774c","#ab5c36","#77442e","#d99a62","#5e352b"),
    ("#a5563d","#914734","#673830","#c87953","#593531"),
    ("#cb9764","#b47c54","#705640","#e0af73","#74503c"),
    ("#a27454","#865c45","#5c4541","#c79768","#5e433a"),
    ("#b96e48","#9d513a","#754133","#d99261","#65382c"),
    ("#b39a76","#958269","#645d52","#d4b78d","#655849"),
    ("#b38464","#9b6450","#664448","#cd9470","#68453e"),
    ("#8f7063","#805f55","#524851","#b38e78","#574249"),
]


def hatch(a,x,y,w,h,color,step=3):
    """Diagonal burin strokes clipped geometrically to one rectangular face."""
    lines=[]
    for t in range(0, int(w+h)+1, step):
        left=max(0,t-h)
        right=min(w,t)
        if right>left+1:
            lines.append(((x+left,y+h-t+left),(x+right,y+h-t+right)))
    a.lineset(lines,color,.55)


def brush(a,x,y,count,spacing,stroke,color,width=.65,phase=0):
    """A small fan of tapered pen cuts, placed on a single physical surface."""
    sx,sy=spacing
    dx,dy=stroke
    size=(dx*dx+dy*dy)**.5
    nx,ny=-dy/size*width,dx/size*width
    marks=[]
    for i in range(count):
        v=.77+.24*sin(i*1.93+phase)
        xx=x+i*sx+.22*sin(phase+i*1.8); yy=y+i*sy+.21*cos(phase+i*2.7)
        marks.append(f"M{point(xx,yy)}l{point(dx*v*.40+nx,dy*v*.40+ny)} {point(dx*v*.60-nx,dy*v*.60-ny)}Z")
    a.path("".join(marks),color)


def masonry(a,w,top,material,limit,window_bays):
    bright,body,shade,light,mortar = material
    rng=a.rng
    # Broken bed joints with offset heads and a little exposed aggregate.
    # Long strokes sit in the bed of the brick, flecks follow individual faces.
    light_joints, dark_joints, chips, pocks = [], [], [], []
    for row,y in enumerate(range(int(top)+13,limit,4)):
        x = -8 if row%2 else -1
        while x<w:
            span=rng.randrange(12,21)
            l,r=max(0,x+1),min(w-1,x+span)
            covered=any(l>fx and r<fx+fw and yy<y<yy+hh for fx,yy,fw,hh in window_bays)
            if r>l+1 and not covered:
                v=rng.random()
                if v<.59:
                    d=rng.uniform(-.4,.4)
                    dark_joints.append(((l,y),(r,y+d),(r,y+3.9)))
                    if v<.19:
                        light_joints.append(((l+.5,y+.8),(r-1,y+.8)))
                if rng.random()<.13:
                    chips.append(f"M{point(l,y+1)}h{n((r-l)*.8)}l-1.9 2.2-4.1 .2Z")
                if rng.random()<.14:
                    pocks.append(((l+1,y+3.5),(min(r,l+4),y+3.2)))
            x+=span
    a.lineset(dark_joints,tint(body,mortar,.65),.55)
    a.lineset(light_joints,tint(bright,light,.55),.64)
    a.path("".join(chips),tint(body,light,.59))
    a.lineset(pocks,tint(shade,mortar,.6),.65)


def wear(a,w,top,limit,material,bays):
    """Weather fractures and color flecks follow mortar, sills and party walls."""
    rng=a.rng
    bright,body,shade,light,mortar=material
    for co,clusters in ((tint(body,light,.66),21),(tint(body,mortar,.54),18)):
        chips=[]
        for _ in range(clusters):
            cx=rng.uniform(5,w-5)
            cy=rng.uniform(top+17,limit-3)
            for _ in range(rng.randrange(4,12)):
                xx=max(.6,min(w-3,cx+rng.gauss(0,4)))
                yy=max(top+16,min(limit-1,cy+rng.gauss(0,3)))
                if any(fx<xx<fx+fw and fy<yy<fy+fh for fx,fy,fw,fh in bays):
                    continue
                le=rng.uniform(.6,3.8)
                chips.append(f"M{point(xx,yy)}l{point(le*.4,-.6)} {point(le*.6,.2)} -.7 .8Z")
        a.path("".join(chips),co)
    for fx,fy,fw,fh in bays:
        y=fy+fh+1.8
        a.poly([(fx-1,y),(fx+fw+2,y),(fx+fw+4,y+2.6),(fx+fw-1,y+4.9),(fx+3,y+3.1)],tint(body,shade,.61))
        a.lineset([[(fx+i,y+2),(fx+i+2.6,y+4.4)] for i in range(1,int(fw),3)],
                  tint(mortar,shade,.6),.48)
        # The lintel throws a ragged shadow off its right return.
        a.poly([(fx+fw+1,fy-1),(fx+fw+4.7,fy+1.4),(fx+fw+4,fy+16),
                (fx+fw+2.8,fy+23),(fx+fw+1,fy+21)],tint(body,shade,.75))
        brush(a,fx+fw+1.3,fy+2,6,(0,2.1),(3.5,3.1),tint(mortar,INK,.30),.56,fy)
        brush(a,fx+fw*.54,y+2.6,5,(1.7,.03),(3.8,3.1),mortar,.63,fx)


def cornice(a,w,y,material,pattern):
    bright,_,shade,light,mortar=material
    a.rect(-2,y+3,w+3,13,shade,INK,.9)
    a.rect(-2,y+1,w+3,2,light)
    a.rect(-3,y-1,w+6,2,INK)
    a.rect(-1,y+13,w+1,2.4,mortar)
    for x in range(3,int(w)-4,10 if pattern else 14):
        a.path(f"M{point(x,y+4)}h5l-1 5-2 2h-1Z",bright,INK,.6)
    a.lineset([[(-1,y+12),(w+1,y+12)],[(-1,y+16),(w+1,y+16)]],light,.7)


def window(a,x,y,w,h,mat,style=0):
    bright,_,shade,light,mortar=mat
    rng=a.rng
    with a.local(x,y):
        a.rect(-2,1,w+5,h+3,mortar)
        a.rect(0,0,w,h,INK)
        glass=rng.choice(("#49545b","#62564a","#83705c","#55585a","#655b59","#585c60"))
        a.rect(2.2,2.8,w-4,h-4,glass)
        brush(a,w*.53,h*.88,5,(1.1,-.1),(2.6,-4.3),tint(glass,INK,.60),.56,h)
        a.poly([(2,3),(w-2,3),(w-2,6),(4.2,4.8),(4.2,h-2),(2,h-2)],"#323038")
        shade_depth=rng.choice((.17,.32,.48,.64))
        a.rect(3.7,3.6,w-6.8,h*shade_depth,tint(light,"#75736b",rng.uniform(.3,.8)))
        a.lineset([((3.8,j),(w-3.4,j-.3)) for j in range(6,int(h*shade_depth)+3,2)],"#61544a",.53)
        a.lineset([((4.4,4.8),(w-3.6,4.8)),((4.4,5.7),(4.4,h*.47))],"#d0af86",.61)
        if rng.random()<.6:
            a.poly([(4,h*.52),(w*.48,h*.53),(w*.37,h*.72),(4.6,h-.9)],"#b79c7f")
            a.lineset([((5.4,h*.57),(5,h-.9)),((w*.34,h*.58),(w*.25,h*.74))],"#78675c",.8)
        a.lineset([((w*.56,h*.7),(w*.75,h*.57)),((w*.65,h*.74),(w*.85,h*.59))],"#98958a",.7)
        a.poly([(w-5,3),(w-2,3),(w-2,h-2),(w-3.4,h-2)],"#3d3736")
        a.rect(1,h*.48,w-1,2.4,INK)
        a.lineset([[ (1.5,h*.48+.1),(w-1,h*.48+.1)]],light,.6)
        if style==2:
            a.rect(w*.5,1,1.2,h-1,INK)
        if style==1:
            a.path(f"M-4 0 0 -3 {point(w*.48,-5)} {point(w+1,-3)} {point(w+4,0)}V2H-4Z",bright,INK,.8)
            a.path(f"M-1 -.8 {point(w*.49,-3.4)} {point(w+.7,-.8)}","none",light,.7)
            a.rect(-1,-2,w+2,1,light)
        else:
            a.poly([(-2.4,1),(-3.6,-2.2),(w+2,-2.7),(w+1.8,1)],bright,INK,.8)
            a.rect(0,-2.1,w-1,.8,light)
        a.poly([(-2,h),(w+2,h-.4),(w+1.5,h+2.5),(0,h+3.3)],bright,INK,.8)
        a.lineset([[(-1,h+.1),(w+.8,h-.3)]],light,.8)
        brush(a,w*.48,h+.45,5,(1.6,-.05),(1.4,1.8),mortar,.42,w)
        brush(a,.8,3.8,4,(0,2.5),(2.1,4.5),"#756150",.45,h)


def escape_stairs(a,x,w,top,bottom):
    levels=list(range(int(bottom),int(top)-1,-48))
    if not levels:
        return
    with a.local(x,0):
        for y in levels:
            a.poly([(0,y),(w,y),(w+4,y-2.2),(4,y-2.2)],"#5f5450",IRON,.9)
            a.path(f"M0 {n(y)}v2.2h{n(w)}v-2.2ZM2 {n(y+2)}l7 5 6-5m{n(w-29)} 0 6.8 5 5-5","none",INK,1.2)
            a.lineset([[(-.4,y-12),(w+.8,y-12)],[(0,y-10.5),(w,y-10.5)]],"#1e2529",1.1)
            a.lineset([((i,y-11),(i,y-.5)) for i in range(1,int(w)+1,3)],IRON,.9)
            a.lineset([((i,y-11),(i,y-1)) for i in range(1,int(w)+1,12)],"#a58266",.55)
        for i,(low,high) in enumerate(zip(levels,levels[1:])):
            left,right=(3,w-2) if i%2 else (w-2,3)
            a.lineset([[ (left,low-1),(right,high+1)],[(left+3,low-1),(right+3,high+1)]],INK,2.5)
            a.lineset([((left+(right-left)*j/12,low+(high-low)*j/12), (left+(right-left)*j/12+4.3,low+(high-low)*j/12)) for j in range(1,12)],"#a3896d",1)
            a.lineset([[(left,low-10),(right,high-10)]],IRON,1.2)
        last=levels[0]
        a.lineset([[(2,last+1),(2,last+23)],[(7,last+1),(7,last+23)]]+
                  [[(2,last+i),(7,last+i)] for i in range(3,23,4)],INK,1.1)


def tank(a,x,y,s):
    with a.local(x,y,s):
        a.lineset([[(4,0),(5,-19)],[(30,0),(29,-19)],[(6,-3),(27,-18)],[(29,-3),(7,-18)]],INK,2.1)
        a.path("M2 -21Q16 -16 32 -21V-43Q19 -48 2 -43Z","#85684d",INK,1.2)
        a.path("M2 -43 17 -54 32 -43Q17 -39 2 -43Z","#a98361",INK,1.1)
        a.path("M17 -53 9 -43M17 -53 25 -43M3 -21Q17 -17 31 -21M3 -27Q17 -23 31 -27M3 -38Q17 -34 31 -38","none",INK,.85)
        a.lineset([[(i,-41),(i,-21)] for i in (4,7,10,12,16,20,23,26,28,30)],"#493e36",.8)
        a.lineset([[(i,-39),(i,-23)] for i in (6,13,18)],"#c09a71",.65)


def aerial(a,x,y,s):
    with a.local(x,y,s):
        a.path("M0 0 -1 -22M-13 -18 13 -23M-9 -23 -6 -15M-5 -24 -1 -16M0 -25 4 -17M5 -26 9 -18M10 -26 14 -19M-5 0 0 -10 4 0","none",IRON,.85)

def door(a,x,y,w,h,wood="#624b40",house=False):
    with a.local(x,y):
        a.rect(-1,-1,w+2,h+1,"#665750",INK,1)
        a.rect(.8,.8,w-1.6,h-1.3,wood,INK,1)
        a.rect(2.6,2.6,w-5.2,h*.2,"#ad9576",INK,.7)
        a.lineset([((w*i/3,3),(w*i/3,h*.2+2)) for i in (1,2)],INK,.8)
        for i in range(2 if house else 1):
            span=(w-5)/(2 if house else 1)
            a.rect(2.5+span*i,h*.26,span-1,h*.40,"#443c3a" if house else "#494d4d",INK,.9)
            a.path(f"M{point(4+span*i,h*.61)}v{n(-h*.32)}h{n(span-4)}","none","#887563",.85)
            a.rect(2.5+span*i,h*.73,span-1,h*.20,wood,INK,.8)
            a.path(f"M{point(3.8+span*i,h*.9)}v{n(-h*.15)}h{n(span-3.8)}","none","#987256",.62)
            if house:
                a.path(f"M{point(4.6+span*i,h*.6)}v{n(-h*.22)}q0 -4 {n((span-5)/2)} -5q{n((span-5)/2)} 1 {n((span-5)/2)} 4.5v{n(h*.225)}Z",
                       "#42352f","#a17858",.65)
            else:
                a.lineset([[ (4+span*i,h*.49),(8+span*i,h*.38)],
                           [(5+span*i,h*.51),(11+span*i,h*.35)]],"#7d817a",.6)
        a.rect(w-5,h*.56,1.4,5.5,"#c6a76e",INK,.45)
        a.rect(0,h-2,w,2.3,"#ada08a")
        # Vertical grain on the stiles and oblique brushwork in the deep panels.
        brush(a,1.1,h*.30,6,(.02,2.7),(.8,6.4),"#332d2d",.52,w)
        brush(a,w-3.1,h*.74,3,(.65,.3),(-.2,7.6),"#af8660",.40,h)
        for i in range(2 if house else 1):
            span=(w-5)/(2 if house else 1)
            xx=3.4+i*span
            brush(a,xx+1.5,h*.80,4,(1.4,0),(2.2,4.4),"#48382e",.59,i)
            brush(a,xx+.6,h*.84,3,(1.55,0),(3.8,-2.1),"#4e3a30",.50,i)
            if house:
                brush(a,xx+1.6,h*.40,3,(1.25,-.15),(.8,6.5),"#685540",.42,i)


def flower_box(a,cx,y,w):
    with a.local(cx-w/2,y):
        rng=a.rng
        for co,count in (("#46543e",16),("#6d7749",15),("#9b9555",12),("#bb8346",6)):
            leaves=[]
            for k in range(count):
                xx=rng.uniform(.4,w-2); yy=rng.uniform(-5.2,.1)
                dx=rng.uniform(-1.6,1.9)
                leaves.append(f"M{point(xx,yy+2.2)}l{point(dx-1,-1.5)} {point(dx*.2,-1.4)} {point(1.5,.8)}Z")
            a.path("".join(leaves),co)
        a.path(f"M0 -.3h{n(w)}l-1.4 3.3H1.6Z","#735742",INK,.65)
        a.lineset([[ (.4,-.2),(w-.4,-.2)]],"#b49266",.68)


def stoops(a,w,mat,seed):
    bright,body,shade,light,mortar=mat
    bays=2 if w>149 else 1
    span=w/bays
    for j in range(bays):
        with a.local(j*span,0):
            dw=min(28,span*.35)
            cx=span*.38
            # Rusticated garden level and ironwork enclosing the cellar windows.
            a.rect(0,-26,span,25,shade)
            a.lineset([[ (0,k),(span,k-.5)] for k in (-25,-18,-11,-4)],mortar,.85)
            fw=span*.3
            fx=span*.72-fw*.15
            a.rect(fx,-18,fw,12,INK)
            a.lineset([((fx+i,-18),(fx+i,-6)) for i in range(2,int(fw),3)],"#8c806b",.85)
            a.rect(cx-dw/2-4,-82,dw+8,58,mortar,INK,1)
            door(a,cx-dw/2,-79,dw,52,"#664438",True)
            a.path(f"M{point(cx-dw/2-8,-80)}l3 -5 {n(dw/2+5)} -5 {n(dw/2+6)} 5 3 4Z",bright,INK,1)
            a.lineset([[ (cx-dw/2-4,-81),(cx,-86.8),(cx+dw/2+4,-81)]],light,.9)
            brush(a,cx+1.5,-85.6,6,(2,.56),(1.8,3.1),mortar,.60,cx)
            brush(a,cx-dw/2+1,-81.3,5,(1.6,-.45),(3,.15),light,.42,span)
            for side in (-1,1):
                sx=cx+side*(dw/2+2.7)
                a.rect(sx-1.7,-79,3.4,52,bright,INK,.6)
                a.lineset([((sx-.6,-77),(sx-.6,-29))],light,.9)
            a.poly([(cx-dw/2-2,-28),(cx+dw/2+2,-28),(cx+dw/2+12,0),(cx-dw/2-9,0)],shade,INK,1)
            for k in range(7):
                left=cx-dw/2-2-k
                yy=-27+k*4
                a.rect(left,yy,dw+4+k*2,2.2,bright,INK,.45)
                a.lineset([((left,yy),(left+dw+3+k*2,yy))],light,.8)
                # Worn tread and water-darkened riser, deepest at the iron newel.
                right=left+dw+4+2*k
                a.path(f"M{point(right-11,yy+.4)}l3.7 .2 2.1 -.4 1.6 .4 2.6 -.3 .1 1.4 -4.9 .1Z",shade)
                brush(a,left+1,yy+.5,4,(1.35,.04),(2,1.6),mortar,.46,k)
                if k%2==0:
                    brush(a,right-10,yy+.8,3,(1.9,-.1),(2.4,.7),light,.53,k)
            for side in (-1,1):
                xt=cx+side*(dw/2+3); xb=cx+side*(dw/2+10)
                a.lineset([[(xt,-37),(xb,-11)],[(xt,-36),(xt,-26)],[(xb,-12),(xb,-1)]],IRON,1.5)
                for i in range(1,5):
                    t=i/5; xx=xt+(xb-xt)*t; yy=-37+26*t
                    a.lineset([[(xx,yy),(xx,yy+9)]],INK,.85)
                a.oval(xb,-12,1.3,1.5,"#746b57",INK,.6)
            if span>78:
                window(a,span*.73-3,-74,min(19,span*.22),37,mat,1)
                if (seed+j)%3!=1:
                    flower_box(a,span*.73+5,-37,18)
                for i in range(int(fx),int(span)-1,4):
                    a.path(f"M{point(i,-1)}v-19l-.9 2.2m.9-2.2.9 2.2","none",INK,.9)
                a.lineset([[(fx,-15),(span-1,-15)],[(fx,-5),(span-1,-5)]],IRON,1.15)


def poster(a,x,y,w,h,color,motif=0):
    with a.local(x,y):
        a.poly([(0,0),(w,-.2),(w-.3,h),(w*.8,h-.5),(0,h+.2)],color,INK,.4)
        if motif%2:
            a.path(f"M{point(w*.18,h*.65)}l{point(w*.05,-h*.24)} {point(w*.20,-h*.23)} {point(w*.26,h*.08)} {point(w*.05,h*.24)} {point(w*.12,h*.2)}Z","#4d4a49")
        else:
            a.oval(w*.5,h*.37,w*.24,h*.21,"#555253")
            a.poly([(w*.16,h*.70),(w*.34,h*.48),(w*.58,h*.53),(w*.85,h*.7)],"#555253")
        a.lineset([[(w*.14,h*.8),(w*.85,h*.8)],[(w*.2,h*.87),(w*.67,h*.87)]],INK,.6)


def record(a,x,y,s,face):
    with a.local(x,y,s):
        a.rect(0,0,10,11,face,"#302c2e",.6)
        motif=a.rng.randrange(5)
        if motif==0:
            a.oval(5.1,4.7,3.0,3.0,"#39313a")
            a.oval(5.1,4.7,.9,.9,"#d6b180")
        elif motif in (1,2):
            a.path("M2 8.5 2.6 6.3 4.5 5.2 4.1 4.1 3.9 2.7 4.5 1.8 6.2 1.5 7 2.3 7 3.4 7.7 4.1 6.7 4.5 6.2 5.6 8.8 7.9 9.2 8.6Z","#484044")
            a.path("M4.7 2.5 6.2 2.1 6.7 3.7 6.1 4.5 5.5 4.3Z","#bc9d7f")
        elif motif==3:
            a.path("M1 8.3 3.5 3.2 5.1 5.9 6.9 1.4 8.9 7.7Z","#5a6b65")
            a.oval(2.3,2.3,.9,.9,"#e7c78f")
        else:
            a.path("M2 8 6 3.8 6.4 2 8 1.5 8.4 2.2 7.7 3.6 7.2 4 5.2 7.5 4.4 8.5Z","#5b4842")
        a.lineset([[(1.3,9),(7.6,9)],[(1.3,9.9),(5,9.9)]],"#443a33",.5)


def chair(a,x,y):
    with a.local(x,y):
        a.oval(0,-.8,8,1.4,"#313435")
        a.rect(-1.6,-9.3,3.2,8,"#a29c85",INK,.65)
        a.path("M-5 -25Q-6 -27 -8 -25L-8 -18 -6 -11Q3 -7 8 -11L9 -14Q6 -15 0 -14L-2 -23Z","#99524a",INK,.9)
        a.path("M-7 -22 -3.7 -21 -1 -16M-4 -11 6 -10M-6 -16 5 -17 6 -15M4 -9 8 -5 12 -5","none","#d8b790",.9)


def press(a,x,y,s=1):
    with a.local(x,y,s):
        a.path("M-15 0H15L13 -5H8L8 -15 12 -22 8 -25H-2L-6 -18 -12 -17 -13 -4Z","#495256",INK,1.15)
        a.path("M-10 -6 -8 -14 1 -17M-5 -20 7 -21M-13 -2 11 -2","none","#a99d81",1.1)
        a.oval(7,-13,6.4,6.4,"#4b4a47",INK,1)
        for t in range(5):
            ang=t*2*pi/5
            a.lineset([[(7,-13),(7+cos(ang)*5.5,-13+sin(ang)*5.5)]],"#a89d83",1)
        a.oval(7,-13,1.4,1.4,"#c0ad8b",INK,.65)
        a.poly([(-15,-17),(-5,-17),(-1,-19),(-11,-19)],PAPER,INK,.55)


def print_window(a,x,y,w):
    with a.local(x,y):
        # A letter case, composing table and long proof press face the glass.
        case=min(32,w*.26)
        a.rect(1,-32,case,21,"#725b46",INK,.85)
        a.lineset([[(2,-30+i*4),(case,-30+i*4)] for i in range(5)] +
                  [[(4+i*4,-30),(4+i*4,-12)] for i in range(int(case/4)-1)],"#b39a70",.75)
        a.rect(2,-6,case+6,2.6,"#b28f61",INK,.8)
        a.lineset([[(4,-4),(3,.4)],[(case+5,-4),(case+5,.4)]],INK,1.6)
        a.poly([(5,-7),(11,-9),(24,-9),(22,-7)],PAPER,INK,.5)
        a.path(f"M{point(case-5,-7)}l3 -9 -5 -6m-2 1 1 -2 4 1 1 2Z","none",GOLD,.85)
        xx=w*.47
        press(a,xx,0,1.18)
        length=w-xx-17
        a.rect(xx+11,-15,length,4.3,"#8c8572",INK,1)
        a.poly([(xx+10,-15),(xx+16,-19),(w-5,-19),(w-3,-15)],"#b8ae95",INK,.75)
        for i in range(0,int(length)-8,4):
            a.lineset([[ (xx+16+i,-18.3),(xx+12+i,-15.5)]],"#716d60",.6)
        a.path(f"M{point(xx+13,-10)}l-2 9h5l2 -9m{n(length-17)} 0v9h4v-9","none",INK,1.6)
        for i in range(3):
            a.rect(w-21-i*.5,-20-1.9*i,14+i*.8,1.7,"#d5c3a0",INK,.48)


def record_window(a,x,y,w):
    with a.local(x,y):
        for i in range(3):
            xx=2+i*.31*w
            a.rect(xx,-33,w*.28,12,"#504334",INK,.6)
            for j in range(max(2,int(w*.28/2.6))):
                co=a.rng.choice(("#ba9a73","#925e47","#676e66","#5c5550","#c7b38c"))
                a.lineset([[(xx+1+j*2.5,-32),(xx+2+j*2.5,-22)]],co,1.35)
        # A featured LP in its listening station, with a long-playing record
        # on the deck and a listening headset hanging below the shelf.
        large=min(w*.23,22)
        with a.local(2,-22,large/22):
            a.rect(0,0,22,22,"#d8b98a",INK,.8)
            a.path("M1 20 2 16 5 13 8 12 8 10 6 9 5.5 6.5 6.4 4.5 9 3 12 3.2 13.7 4.8 13.4 6.4 15 8 13.5 8.3 13 10.1 11.3 10.8 12.4 12.2 15.3 13.8 16.8 17.5 18.1 19.4 20.5 20.6Z","#443c39")
            a.path("M7 5 9 3.8 11.8 4.1 12.4 5.6 10.5 5.5 10 6.4 11.7 6.2 12.7 7.9 12.2 9.1 10.7 9.5 8.5 8.3Z","#b17c54")
            a.path("M8 11.6 10.4 13.3 11.3 15.5 13 16 11.1 12.6M2 18.9 6.7 13.5 5 18.4","none","#897c68",.74)
            a.path("M13.2 9 15 9.2 15.8 11.4 18.8 14.7 19.3 17.4Q19 21 15.8 20.4Q13.7 20 14.6 16.8L16 15.1 17.6 16.1 16.8 17.8","none","#a6753f",1.2)
            a.lineset([[ (1,1.4),(9,1.4)],[(1,2.2),(6.5,2.2)],[(16.6,2),(20.7,2)]],INK,.6)
        for i in range(max(1,int((w-large-31)/12))):
            xx=large+4+i*12
            with a.group(f"rotate({a.rng.choice((-4,0,3))} {n(xx+5)} -4)"):
                record(a,xx,-12,1,a.rng.choice(("#ae7256","#879481","#d8bd8c","#8999a0")))
        with a.local(w-26,-3):
            a.path("M0 0 2 -6 23 -6 25 -.5 24 2H1Z","#928675",INK,.85)
            a.oval(10.5,-3,7.7,2.1,"#302f34",INK,.55)
            a.oval(10.5,-3,2.4,.75,"#bd8b59")
            a.path("M20 -5 21 -4.4 18 -2.7 15 -2.8","none",PAPER,.7)
        a.rect(0,.5,w,1.4,"#a88b63",INK,.55)


def meeting_window(a,x,y,w):
    with a.local(x,y):
        a.rect(3,-34,w*.47,21,"#856b54",INK,1.15)
        a.rect(4,-33,w*.47-2,19,"#a48e6b")
        for j in range(max(3,int(w*.47/10))):
            yy=-31+a.rng.uniform(-.8,3.6)
            poster(a,6+j*9,yy,7.5,10.5,a.rng.choice(("#c9bea1","#c79371","#adc0b3")),j)
        lettering(a,"MEET AT SIX",w*.72,-32,w*.36,5.2,PAPER)
        span=w*.52
        a.rect(w*.4,-11,span,2.4,"#937a5d",INK,.85)
        for xx in (w*.4+4,w*.4+span-4):
            a.lineset([[ (xx,-8),(xx,-.4)]],IRON,1.5)
        for j in range(3):
            xx=w*.36*j+5
            a.path(f"M{point(xx,-.1)}l1 -8 -.8 -7h6.7l-.6 7 2.3 7.8m-7.6 -7.3h7.4","none",INK,1)
        a.rect(w*.77,-15,8,3.5,"#b6a181",INK,.65)
        a.rect(w*.77+1,-16,6,1,"#deccab")


def crate(a,x,y,w,fruit=True):
    with a.local(x,y):
        if fruit:
            for i in range(int(w/3.6)):
                a.oval(2.6+i*3.5,-5.5-a.rng.uniform(0,2),2.25,2.5,a.rng.choice(("#dd943c","#aa552e","#d6a14b","#99864c")),INK,.5)
        a.rect(0,-5,w,5.6,"#9d734c",INK,.7)
        a.path(f"M1 -4h{n(w-2)}M1 -1h{n(w-2)}M2 0v-5m{n(w-4)} 5v-5","none","#493e34",.65)


def striped_awning(a,w,color):
    top=-62
    a.poly([(4,top),(w-5,top),(w-1,top+13),(.5,top+13)],"#dcc396",INK,1)
    count=max(6,round(w/11))
    for i in range(0,count,2):
        q=i/count; r=min(1,(i+1)/count)
        a.poly([(4+q*(w-9),top),(4+r*(w-9),top),(1+r*(w-2),top+13),(1+q*(w-2),top+13)],color)
    a.rect(1,top+13,w-2,3.4,"#bda582",INK,.75)
    for i in range(0,count,2):
        a.rect(1+i*(w-2)/count,top+13.5,(w-2)/count,2.4,color)
    a.lineset([[ (4,top+.6),(w-5,top+.6)]],PAPER,.8)


def barber_pole(a,x):
    with a.local(x,-20):
        a.rect(-1,-25,4.5,21.5,"#ebd1a3",INK,.75)
        for k in range(3):
            yy=-21+k*6.4
            a.poly([(-.6,yy),(3.1,yy-3),(3.1,yy-.6),(-.6,yy+2.3)],"#a45442")
            a.poly([(-.6,yy+2.7),(3.1,yy-.1),(3.1,yy+1.4),(-.6,yy+4.2)],"#52717b")
        a.oval(1.1,-26.5,3.4,3.4,"#ddc9a0",INK,.8)
        a.rect(-1.8,-4.2,5.8,2,IRON)


SHOP_COLORS = {"records":("#2f444a","#e8bd77"), "barber":("#6d483a","#f2d794"),
 "market":("#d1ae7d","#743c32"), "wash":("#396268","#e3cd98"),
 "cafe":("#884a36","#e8c993"),"print":("#c2aa7d","#3f4745"),
 "books":("#695046","#e8ce9a"),"garage":("#566368","#dac8a2"),
 "hall":("#48605a","#e2c28a"),"radio":("#414e60","#e0b578"),
 "freight":("#776344","#e5c899"),"clinic":("#b7b3a0","#495c59")}


def showroom(a,w,kind,words,mat):
    sign,letter=SHOP_COLORS[kind]
    x0=7; panel=w-14; body="#46443f"
    a.rect(2,-82,w-4,81,mat[2],INK,1.1)
    a.rect(4,-59,w-8,57,body,INK,1)
    dw=min(25,w*.19)
    dx = 7 if kind in ("wash","hall","radio","garage") else w-7-dw
    x0 = dx+dw+3 if dx==7 else 7
    span=w-14-dw-3
    if kind in ("freight","garage"):
        a.rect(x0,-57,span,54,"#666c66",INK,1)
        a.lineset([[ (x0+1,k),(x0+span-1,k-.4)] for k in range(-55,-4,3)],"#373e40",.85)
        a.lineset([[ (x0+1,k),(x0+span-1,k-.3)] for k in range(-54,-4,6)],"#95917e",.65)
        a.rect(x0+span*.25,-39,span*.49,10,mat[3],INK,.55)
        lettering(a,"RECEIVING" if kind=="freight" else "SERVICE",x0+span*.5,-36.5,span*.45,4.8,INK,1.35)
    else:
        a.rect(x0,-57,span,42,"url(#interior)",INK,1.1)
        a.rect(x0+1,-56,span-2,1.4,"#d4ac75")
        a.poly([(x0+1,-52),(x0+span-1,-54),(x0+span-1,-51),(x0+10,-49)],"#8b7456")
        a.lineset([[(x0+1,-47.3),(x0+span-2,-49)],[(x0+1,-44),(x0+span-2,-46.3)]],"#493c35",1)
        for j in range(max(1,int(span//31))):
            sx=x0+8+j*31
            a.path(f"M{point(sx,-56)}v3.1l-1.7 1.6h5l-1.7-1.6v-3.1Z","#574d40",INK,.5)
            a.oval(sx+.8,-51,1.4,.6,"#efca87")
        if kind=="hall":
            meeting_window(a,x0,-16,span)
        elif kind=="records":
            record_window(a,x0,-16,span)
        elif kind in ("barber","cafe","clinic"):
            for i in range(max(1,int(span/32))):
                cx=x0+12+i*31
                if kind=="barber":
                    a.path(f"M{point(cx-6,-30)}v-13q7 -7 14 0v13Z","#a49e85",INK,.9)
                    a.lineset([[(cx-3,-34),(cx+3,-43)],[(cx,-33),(cx+3,-38)]],"#d2bf9d",1)
                    chair(a,cx,-16)
                else:
                    a.rect(cx-6,-41,14,11,mat[2],INK,.9)
                    poster(a,cx-4,-39,9,7,mat[3],i)
                    a.rect(cx-8,-23,20,2.6,"#b39b77",INK,.6)
                    a.rect(cx-.7,-21,1.6,6,INK)
                a.path(f"M{point(cx,-55)}v5l-4 3h8l-4-3Z","#d2aa70",INK,.8)
        elif kind in ("books","radio"):
            for row in range(2):
                y=-28-row*15
                for j in range(max(1,int(span//12))):
                    xx=x0+2+j*12
                    co=a.rng.choice(("#c8a17b","#aa6d57","#858967","#b29c76","#b6ab8d","#8c8b86"))
                    if kind=="books":
                        a.rect(xx,y+1,8.6,10,co,INK,.8)
                        a.lineset([[(xx+1,y+3),(xx+7,y+3)],[(xx+2,y+6),(xx+5,y+6)]],body,.8)
                    else:
                        a.rect(xx,y+4,10,6.5,"#746e5e",INK,.8)
                        a.oval(xx+2.5,y+7,1.3,1.3,INK)
                        a.rect(xx+5,y+5.5,4,1.1,PAPER)
                a.rect(x0,y+11,span,1.4,"#b79a70")
        elif kind=="wash":
            for j in range(max(1,int(span//18))):
                xx=x0+1+j*18
                a.rect(xx,-37,17,20,"#b3ad91",INK,.9)
                a.oval(xx+8.5,-27,6.1,6.4,"#8c9488",INK,.95)
                a.oval(xx+8.5,-27,4.3,4.5,"#4e605e",INK,.8)
                a.path(f"M{point(xx+5.6,-26)}q1.1 4.6 5.6 .2","none","#adbfab",.9)
                a.rect(xx+2,-35,9,.9,INK)
        elif kind=="print":
            print_window(a,x0,-16,span)
        else:
            for row in range(2):
                yy=-19-row*13
                for j in range(max(1,int(span//5))):
                    xx=x0+2+j*5
                    h=a.rng.randrange(4,10)
                    a.path(f"M{point(xx,yy)}v{n(-h+2)}l1 -1v-2h1.6v2l1 1v{n(h-2)}Z",
                           a.rng.choice(("#b38353","#a36549","#8c947b","#cfb88a")),INK,.45)
                a.rect(x0,yy+1,span,1.5,"#b59c78")
        divisions=2 if span<115 else 3
        for j in range(1,divisions):
            a.rect(x0+span*j/divisions-1.2,-57,2.4,43,body,INK,.55)
        for j in range(divisions):
            xx=x0+span*j/divisions+2
            a.lineset([[(xx,-46),(xx+8,-54)],[(xx+1,-43),(xx+12,-54)]],"#a99e86",.65)
            a.rect(xx,-12,span/divisions-4,7,sign,INK,.75)
            a.lineset([[(xx+.8,-5.9),(xx+.8,-11),(xx+span/divisions-6,-11)]],
                      tint(sign,letter,.46),.58)
    door(a,dx,-56,dw,54,"#5b5247")
    # Framed painted timber fascia, cast shadows, molding and end rosettes.
    a.rect(1,-81,w-2,21,INK)
    a.rect(2,-80,w-4,17.5,sign,INK,.85)
    a.lineset([[(3,-79),(w-3,-79)],[(3,-63.5),(w-3,-63.5)]],tint(sign,letter,.65),.85)
    # The raised sign frame casts a thin lower return and holds water in its corners.
    brush(a,3.8,-77.9,6,(1.4,0),(2.5,2.6),tint(sign,INK,.59),.64,w)
    brush(a,w-18,-66.2,6,(1.8,-.07),(2.8,1.6),tint(sign,INK,.65),.54,w)
    for edge_x in (6,w-6):
        a.poly([(edge_x,-75),(edge_x+1.6,-71.5),(edge_x,-68),(edge_x-1.6,-71.5)],letter)
    lettering(a,words,w/2,-76.5,w-22,9.5,letter,1.5,kind in ("records","cafe"))
    chips=[]
    for _ in range(int(w*.32)):
        xx=a.rng.uniform(3,w-4)
        yy=a.rng.choice((a.rng.uniform(-78.7,-77.1),a.rng.uniform(-65.4,-64.3)))
        chips.append(f"M{point(xx,yy)}l{point(a.rng.uniform(.5,2.2),-.3)} -.5 .7Z")
    a.path("".join(chips),tint(sign,letter,.52))
    if kind in ("market","cafe"):
        striped_awning(a,w,"#a4543a" if kind=="market" else "#526660")
    if kind=="barber":
        barber_pole(a,w-3)
    if kind=="market":
        for j in range(min(3,int(span//23))):
            crate(a,x0+3+j*23,-1.3,21)

def skyline(a,x,y,w,h,seed):
    rng=Random(seed)
    with a.local(x,y):
        for depth,(base,lit,edge,step) in enumerate((
            ("#94a2a8","#bec0ac","#849299",20),
            ("#788a97","#a4aba5","#697b8a",33),
            ("#637584","#a39d8d","#596b7a",45))):
            xx=-4
            while xx<w:
                bw=rng.uniform(.53,1.1)*step; bh=rng.uniform(.27,.88)*h*(1-depth*.17)
                yy=h-bh
                a.rect(xx,yy,bw,bh,base)
                a.poly([(xx,yy),(xx+bw*.25,yy-2),(xx+bw,yy-2),(xx+bw,yy)],lit)
                a.rect(xx+bw*.78,yy,bw*.23,bh,edge)
                if rng.random()<.3:
                    a.rect(xx+bw*.21,yy-6,bw*.43,6,base)
                    a.lineset([[(xx+bw*.51,yy-6),(xx+bw*.51,yy-12)]],edge,.7)
                lines=[((xx+j,yy+i),(xx+j,yy+i+2.2)) for i in range(4,int(bh)-1,7) for j in range(2,int(bw*.73),5) if rng.random()<.59]
                a.lineset(lines,lit if depth==0 else edge,1)
                xx+=bw+.7


def service_tunnel(a,c,ground,half):
    with a.local(c,ground):
        # A ca. 1900 carriage entrance under the wholesale cold-store annex.
        # The offset opening, overhead pipes and light describe the turn to the avenue.
        a.rect(-half,-119,half*2,119,"#755748",INK,1)
        with a.local(-half,0):
            masonry(a,half*2,-120,("#987253","#775748","#51463f","#b08b63","#5c473e"),-88,[])
        a.path("M-34 0V-69Q-34 -97 -10 -104Q13 -112 32 -89L35 -76V0Z","#37393b",INK,1.4)
        a.path("M-31 -68Q-30 -96 -8 -101Q14 -105 29 -85L29 -10 10 -29 9 -61 -14 -66 -17 -11 -31 -1Z","#494d4c")
        a.path("M-15 -60Q-13 -72 -3 -73Q7 -74 12 -65V-26H-15Z","#a2aaaa",INK,.7)
        a.path("M-15 -57 -8 -61 -8 -33 -15 -26ZM2 -58 8 -61 12 -57V-27H1Z","#717e7f")
        a.path("M-14 -50 -10 -52 -10 -45 -14 -43ZM2 -54h4v5H2ZM6 -42h5v4H6Z","#4d5b60")
        a.path("M-16 -26 -8 -34 5 -37 12 -33 14 -26 33 -2 -32 -2Z","#777c77")
        a.path("M-16 -26 -6 -35 -2 -35 -10 -26 -22 -9 -30 -4Z","#aa9e83")
        a.path("M-31 0 -13 -21 -6 -24 12 -29 30 -5 34 0Z","#74746a")
        a.lineset([[(-30,-1),(-14,-20),(-2,-29)],[(31,-2),(14,-20),(10,-26)]],"#aaa389",.9)
        # Brick voussoirs widen around the springing of the arch.
        cx,cy=-.3,-67
        stones=[]
        for i in range(14):
            t0=pi+i*pi/14; t1=t0+pi/14-.023
            stones.append([(cx+cos(t0)*34,cy+sin(t0)*34),(cx+cos(t0)*37.5,cy+sin(t0)*40),
                           (cx+cos(t1)*37.5,cy+sin(t1)*40),(cx+cos(t1)*34,cy+sin(t1)*34)])
        for i,pts in enumerate(stones):
            a.poly(pts,("#ae8962","#957052","#bf9568","#8e6951")[i%4],"#493d38",.55)
        a.path("M-4 -108 -3 -97 3 -97 4 -108Z","#cba374",INK,.6)
        a.rect(-half,-118,half*2,2.8,"#b38c63",INK,.65)
        for x in (-27,-22):
            a.path(f"M{x} -5v-69q0 -16 15 -20l16 -4","none","#262c30",2.2)
            a.path(f"M{x-.4} -49v-24q0 -11 7 -16","none","#8c826e",.67)
        for y in (-55,-37,-18):
            a.rect(-28.5,y,8,1.5,"#897c66",INK,.5)
        brush(a,-18,-88,9,(2.1,-.65),(7.4,3.9),"#292f31",.9)
        brush(a,18,-68,10,(.3,3.1),(6.5,5.6),"#31383a",.8)
        brush(a,17,-48,5,(.2,3.3),(7.4,-3),"#353b3b",.69)
        a.path("M10 -87V-80L6 -77V-76H15V-77L11 -80V-87Z","#3a3c39",INK,.75)
        a.oval(10.5,-75.6,3.9,1.15,"#f4cb7e")
        with a.wash(.16):
            a.path("M7 -74 14 -74 22 -51 -3 -51Z","#d4b781")
        a.poly([(-half,-1),(-27,-4),(-15,-10),(13,-9),(half,-1),(half,.4),(-half,.3)],"#8a8475")
        brush(a,-26,-2.3,6,(2.8,-.4),(4,-1.2),"#69685e",.6)


def produce_dock(a,x,base,w):
    """A service elevation with a cold-store shutter, scales and picking crates."""
    mat=("#a07a5c","#84654f","#564d43","#c3a379","#645145")
    with a.local(x,base):
        a.rect(0,-138,w,138,"#95785c",INK,1.2)
        masonry(a,w,-141,mat,-1,[])
        a.path(f"M0 -138 {point(w*.34,-138)} {point(w*.42,-121)} {point(w*.75,-122)} {point(w*.9,-85)} {point(w,-87)}V-138Z","#7c7260")
        a.rect(-1,-140,w+2,4.2,"#4c5552",INK,.85)
        a.rect(-2,-141,w+3,1.6,"#b0a58a")
        # Sawtooth roof monitors have blue north glass above the low warehouse.
        for k in range(3):
            sx=7+k*w*.29
            a.path(f"M{point(sx,-141)}l{point(w*.21,-18)} 2.5 .4 3.5 17.6Z","#697b7d",INK,1)
            a.path(f"M{point(sx+2,-141.5)}l{point(w*.20,-17.2)} 1.2 2 -1.5 14.6Z","#82979a",INK,.6)
            for j in range(1,5):
                xx=sx+2+w*.20*j/5
                a.lineset([[(xx,-141.5),(xx+1,-141.5-17*j/5)]],"#414f53",.9)
        # One long black-steel industrial sash is inset in a soot-stained belt course.
        a.rect(4,-133,w-8,23,"#58584c",INK,.85)
        a.rect(7,-130.7,w-14,17.8,"#556461",INK,1)
        panes=int((w-14)/12)
        for k in range(panes):
            xx=7+k*(w-14)/panes
            if k%4 in (0,3):
                a.poly([(xx+1,-130),(xx+8,-130),(xx+3,-123),(xx+1,-123)],"#89938a")
            a.lineset([[(xx,-130),(xx,-113)]],"#2b3636",1.1)
        a.rect(7,-123,w-14,1.3,"#323d3b")
        a.rect(3,-111,w-6,2.3,"#c0ab86",INK,.55)
        bx=w*.20; bw=w*.57
        a.poly([(bx-2,-83),(bx+bw+2,-83),(bx+bw+4,-3),(bx,-3)],"#3c403a",INK,1)
        a.rect(bx+1,-81,bw-1,77,"#303d3d")
        a.rect(bx+5,-77,bw-12,58,"#526c69",INK,1)
        # Slats receive grazing light on one lip and fine water marks on another.
        for k in range(13):
            yy=-75+4.3*k
            a.lineset([[(bx+5.5,yy),(bx+bw-8,yy+.15)]],"#283c3e",.85)
            a.lineset([[(bx+6,yy+.85),(bx+bw*.62,yy+1)]],"#84948a",.65)
            if k%3!=1:
                brush(a,bx+bw*.66,yy+.9,6,(1.55,.05),(-2,1.8),"#394e4d",.58,k)
        a.rect(bx+6,-22,bw-13,2.6,"#78847a",INK,.8)
        a.path(f"M{point(bx+2,-81)}l6 5v58l-6 6Z","#343d38")
        brush(a,bx+3,-68,8,(0,4.3),(6.5,5.2),"#232e2d",.8)
        a.path(f"M{point(bx-3,-88)}h{n(bw+7)}v5.2l-2.6 1h{n(-bw-3)}Z","#4b514a",INK,.9)
        a.rect(bx-3,-89,bw+7,1.8,"#a28e6e",INK,.5)
        for k in range(7):
            a.oval(bx+3+k*bw/7,-85.9,.7,.7,"#b6a27e")
        # Faded wall paint above the receiving bay.
        lettering(a,"VEGA COLD STORAGE",bx+bw*.5,-104,bw+6,8.9,"#d0b58a",1.55)
        for k in range(4):
            brush(a,bx+6+k*bw*.21,-98.8+k%2,4,(2.6,.2),(3,-.5),"#8a7159",.64,k)
        a.rect(bx-2,-4,bw+4,4.8,"#797365",INK,.7)
        a.lineset([[(bx-2,-4.1),(bx+bw+2,-4.1)]],"#c2ac87",1)
        for j in range(6):
            cx=bx+2+(j%3)*13.6+(2 if j>2 else 0); yy=-4-(9 if j>2 else 0)
            crate(a,cx,yy,13.6,j in (3,4))
            a.path(f"M{point(cx+.6,yy-5)}l11.8 4.3m-11.8 0 11.8 -4.3","none","#594638",.59)
        # Dark enamel hand truck leans at the jamb on worn rubber wheels.
        with a.local(bx+bw-13,-3):
            a.path("M-3 -2 5 -25Q6 -28 9 -27L10 -26M1 -2 8 -24.5M.1 -11 5.2 -11M-1.5 -7 3.8 -7M-5 -2H2","none","#232e2e",1.5)
            a.oval(-1.1,-1.8,2.5,2.5,"#353c3a",INK,.7)
            a.oval(-1.1,-1.8,1,1,"#9f9a83")
        # Conduit and meter are set into the service pier closest to the passage.
        px=w*.90
        a.path(f"M{point(px,-131)}v33l-5 5v23m2.1-1v-20l5.1-5v-33","none","#46514b",1.25)
        a.rect(px-9,-70,12,15,"#7b8375",INK,.85)
        a.oval(px-3,-66,3.6,3.6,"#a4ad94",INK,.7)
        a.path(f"M{point(px-4.8,-64.5)}l3 -2.7","none",INK,.7)
        a.rect(px-7,-59,8,1.6,"#4a554c")
        a.rect(px-13,-41,22,12,"#c1a579",INK,.7)
        lettering(a,"LOADING",px-2,-38.9,18.5,3.5,"#493e32",1.45)
        a.path(f"M{point(px-7,-33.7)}h9l-1.8-1m1.8 1 -1.8 1","none","#574736",.85)
        for j in range(3):
            brush(a,px+5,-25+j*6,5,(1.1,.14),(2.5,2.2),"#655140",.62,j)


def distant_street(a,c,ground,half,far,seed):
    """An alley narrows into the skyline at the cross-street portal."""
    rng=Random(seed)
    with a.local(c,ground):
        horizon=-56
        a.poly([(-half,-180),(half,-180),(half,-15),(-half,-15)],"#91a1ad")
        skyline(a,-half,-179,half*2,116,seed)
        a.poly([(-half,-19),(-6,horizon),(6,horizon),(half,-19),(half,0),(-half,0)],"#6d7379")
        for side in (-1,1):
            for j in range(4):
                u=(j+1)/4
                inner=3+(half-3)*(u-.25)**1.45
                end=3+(half-3)*u**1.45
                y1=horizon+(u-.25)**1.4*49
                y2=horizon+u**1.4*49
                r1=horizon-(u-.25)**.8*(83+seed%21)
                r2=horizon-u**.8*(83+seed%21)
                a.poly([(side*inner,r1),(side*end,r2),(side*end,y2),(side*inner,y1)],tint("#687982","#635250",u),INK,.45)
                a.lineset([[(side*inner,r1),(side*end,r2)],[(side*inner,y1-11*u),(side*end,y2-15*u)]],"#ac977b",.95)
                for k in range(3):
                    f=(k+.3)/3
                    dx=inner+(end-inner)*f; roof=r1+(r2-r1)*f; base=y1+(y2-y1)*f
                    for m in range(4):
                        wy=roof+(base-roof)*(.16+m*.19)
                        a.poly([(side*dx,wy),(side*(dx+.8+1.9*u),wy-1.6*u),(side*(dx+.8+1.9*u),wy+5*u),(side*dx,wy+7*u)],"#c0ac8b" if rng.random()<.3 else "#3d4950")
            a.lineset([[(side*4,horizon+1),(side*(half*.78),-9),(side*half,-2)]],"#b3a28b",1)
        for q in (.1,.29,.58):
            x=half*q
            a.lineset([[(x,-52+q*37),(x+q*2,-55+q*5),(x+4*q,-55-q*1.5)]],"#45535a",.8)
        for v in (1,-1):
            for j in range(4):
                s0=.13+j*.052
                with a.local(v*(3+j*3.7),horizon+2+j*1.2,s0):
                    car(a,0,0,.36,"#7b7665" if j%2 else "#5b6d73")
        for k in range(12):
            xx=rng.uniform(-half*.57,half*.57); yy=rng.uniform(-24,-4)
            a.lineset([[(xx,yy),(xx+rng.uniform(1,4),yy+.2)]],"#a69c8c",.65)


def tree(a,x,y,s,autumn=True):
    with a.local(x,y,s):
        rng=a.rng
        outline="#39342f"
        with a.wash(.27):
            a.path("M7 -8Q26 -27 35 -67Q36 -75 31 -88L16 -103 3 -112 21 -105 34 -93 39 -90 42 -101 44 -119 48 -135 48 -116 45 -94 56 -100 69 -116 77 -122 69 -111 61 -98 47 -85 42 -72 34 -48 24 -28 13 -11Z","#3b3440")
            if autumn:
                for cx,cy,rx,ry in ((23,-111,27,13),(44,-130,28,16),(75,-125,26,15),(73,-107,18,12)):
                    fragments=[]
                    for _ in range(50):
                        xx=cx+rng.uniform(-rx,rx); yy=cy+rng.uniform(-ry,ry)
                        if ((xx-cx)/rx)**2+((yy-cy)/ry)**2>1:
                            continue
                        z=rng.uniform(1.1,2.8)
                        fragments.append(f"M{point(xx,yy)}l{point(z*1.6,-.8)} {point(z*.7,z*.5)} {point(-z*.9,z*.55)} {point(-z*1.3,-.2)}Z")
                    a.path("".join(fragments),"#403742")
        a.path("M-6 -.6 5 -1 17 1 26 -.3 33 -1 24 1.8 41 2.5 44 3.4 30 3.1 24 3.5 16 2.4 8 2.5 1 1.7Z","#857968")
        a.path("M-6 .2Q-5 -6 -6 -10L-1 -11 2 -9 3 -3 7 0Z","#473e33")
        a.path("M-7 0Q-4 -9 -6 -23Q-8 -51 -3 -66Q-12 -81 -29 -89L-43 -91 -51 -97 -39 -94 -30 -95 -45 -108 -49 -118 -42 -111 -32 -103 -19 -98 -11 -87 -8 -84Q-16 -101 -13 -112L-19 -126 -13 -122 -8 -113 -7 -104Q-4 -91 0 -85L7 -103 11 -111 11 -125 16 -139 15 -124 15 -115 27 -129 42 -137 32 -128 22 -117 14 -106 10 -93 7 -78Q15 -82 25 -96L35 -102 42 -113 41 -103 34 -97 49 -98 61 -104 54 -98 44 -94 30 -92 18 -78 7 -70Q2 -57 1 -43Q0 -26 3 -10L7 -2 11 0Z","#59483b",outline,1.25)
        a.path("M-5 -4Q-4 -15 -5 -27Q-7 -50 -2 -64M-1 -1Q-3 -18 -2 -36L0 -50M-4 -67 -13 -82 -25 -90M4 -83 10 -102 18 -116M7 -74 18 -82 28 -94","none","#ad8b5c",1.25)
        a.path("M0 -1Q-1 -20 0 -29L2 -48M-4 -77 -12 -90 -15 -98M7 -78 15 -85","none",outline,1.35)
        a.path("M-4 -8 -3 -17 -4 -25M-4 -34 -4.5 -45 -3 -54M-1 -53 0 -62 -1.5 -70M-5 -69 -10 -77 -12 -81M6 -84 9 -96 13 -102","none","#8a6f4d",.74)
        if autumn:
            colors=("#55563a","#77743e","#a28b3c","#b19b47","#d7ac45","#e8b954")
            # Each canopy pad follows a branch with a ragged outside silhouette
            # and torn clusters of leaf-shaped light inside the same form.
            pads=[(-39,-111,22,14),(-47,-98,19,12),(-20,-119,23,17),(-4,-132,24,14),(16,-140,17,12),
                  (32,-132,21,14),(47,-120,17,13),(45,-107,20,12),(26,-113,17,15),(-24,-96,17,11),(4,-116,20,13)]
            for cx,cy,rx,ry in pads:
                pts=[]
                for k in range(40):
                    ang=2*pi*k/40
                    f=rng.uniform(.66,1.07)
                    pts.append((cx+rx*f*cos(ang),cy+ry*f*sin(ang)))
                a.poly(pts,rng.choice(colors[:3]))
                for col in colors[2:]:
                    leaves=[]
                    for k in range(8):
                        angle=rng.uniform(0,2*pi); r=rng.uniform(.20,1)
                        xx=cx+cos(angle)*rx*r; yy=cy+sin(angle)*ry*r
                        ll=rng.uniform(1.2,3.5)
                        dy=rng.uniform(-2,1.6)
                        leaves.append(f"M{point(xx,yy)}l{point(ll*.49,dy-1.1)} {point(ll*.54,dy*.4+.3)} {point(-ll*.36,1.1-dy)}Z")
                    a.path("".join(leaves),col)
            a.path("M-42 -102 -34 -101 -29 -97 -20 -95M-33 -108 -26 -103 -21 -103 -18 -99M2 -104 5 -111 9 -114 12 -123M23 -117 30 -123 31 -128M34 -99 37 -106 43 -110M-12 -111 -14 -118 -20 -122","none","#5e583e",.85)


def lamp(a,x,y,s=1,sign=False):
    with a.local(x,y,s):
        a.path("M-3 0 -2 -3 -1.6 -7 -.8 -87Q-.6 -98 10 -100L22 -101 23 -99 11 -98Q1 -97 1 -86L1.7 -7 2.3 -3 3 0Z","#505657",INK,1)
        a.path("M20 -101Q24 -104 31 -102L31 -100 27 -98 21 -98Z","#58636a",INK,.8)
        a.path("M22 -99.5 30 -100 27 -98.7 23 -98.6Z","#e0c590")
        a.path("M-1 -3 0 -79M1 -90Q2 -98 11 -99","none","#b8a688",.75)
        if sign:
            a.poly([(-9,-74),(12,-75),(12,-70),(-9,-69)],"#4d6259",INK,.65)
            lettering(a,"BELL AV",-0.2,-73.2,17,2.4,"#e3dac1",1.5)


def hydrant(a,x,y):
    with a.local(x,y):
        a.oval(1,0,6,1.0,"#776a60")
        a.path("M-3.7 0 -3.7 -1.7 -2.7 -3.4 -2.7 -10 -4 -10.4 -4 -12 -3.2 -13Q-3.6 -16 0 -17.3Q3.8 -16 3.5 -13L4.2 -12 4.1 -10 3 -9.9 3 -3 4 -1.5 4 0Z","#954c38",INK,.85)
        a.path("M-.8 -18h1.4v1.5H-.8ZM-5 -9.2h2.5v3.3H-5ZM3 -9.7h2v3H3Z","#b6764a",INK,.6)
        a.oval(.2,-8.4,1.9,1.9,"#b6744d",INK,.7)
        a.path("M-2.4 -13q2.6 -1.8 5 .1M-1.6 -4.8v2.4M-3 -.7h6","none","#d89d63",.9)


def bin_can(a,x,y):
    with a.local(x,y):
        a.path("M-5 -14Q0 -16.5 5 -14L4 0Q-.1 1 -4 0Z","#60625c",INK,.8)
        a.lineset([[(i,-14),(i*.75,-.7)] for i in (-3,-1,1,3)]+[[(-4,-8),(4,-8)],[(-3.7,-4),(3.8,-4)]],IRON,.7)
        a.oval(0,-14,5.1,1.5,"#444743",INK,.65)


def pavement(a,ground,cool,seed):
    rng=Random(seed)
    a.rect(0,ground-15,1920,80,"url(#concrete)")
    a.rect(0,ground+11,1920,480-ground-11,"url(#road)")
    a.rect(0,ground+9,1920,4.2,"#71675b",INK,.85)
    a.lineset([[(0,ground+8.9),(1920,ground+8.9)]],"#ddbf91",1.3)
    diag=[]; light=[]; broken=[]
    x=-9
    while x<1930:
        x+=rng.randint(26,46)
        dx=(x%160-80)*.055
        diag.append([(x,ground-15),(x+dx,ground-5),(x+dx+1.5,ground+2),(x+dx+2.2,ground+8.8)])
        light.append([(x+dx+2.9,ground+1),(x+dx+3.8,ground+8)])
        if rng.random()<.47:
            broken.append([(x+dx,ground-1),(x+dx+3,ground-2.4),(x+dx+5.4,ground-1.5),(x+dx+7,ground-2)])
        if rng.random()<.62:
            xx=x+rng.uniform(5,16); yy=ground+rng.uniform(-6.2,4.5)
            broken.append([(xx,yy),(xx+2.4,yy-1),(xx+3.3,yy-.3),(xx+7,yy-1.3)])
    a.lineset(diag,"#827567",.85)
    a.lineset(light,"#c9b494",.75)
    a.lineset(broken,"#736a60",.75)
    a.lineset([[(0,ground-2.7),(1920,ground-2.7)]],"#a79279",.7)
    for color in ("#ac9a80","#968b79","#d2bd98"):
        fragments=[]
        for k in range(450):
            xx=rng.uniform(0,1920); yy=rng.uniform(ground-13.5,ground+8.4)
            fragments.append(f"M{point(xx,yy)}l{point(rng.uniform(.7,5),rng.uniform(-.5,.35))} -.6 .7Z")
        a.path("".join(fragments),color)
    for x in range(12,1920,61):
        length=rng.uniform(4,16)
        a.path(f"M{point(x,ground+9.1)}l3 .7 {point(length,-.3)} -2.2 1.5 -4 -.3Z","#8a7966")
    for col,count in (("#726c67",260),("#a29886",170),("#4e5054",200)):
        marks=[]
        for _ in range(count):
            xx=rng.uniform(0,1920); yy=rng.uniform(ground+14,480); le=rng.uniform(1.7,11)
            marks.append([(xx,yy),(xx+le*.47,yy+rng.uniform(-.55,.55)),(xx+le,yy)])
        a.lineset(marks,col,.67)
    for cx in (245,675,1370,1755):
        a.poly([(cx,ground+15),(cx+18,ground+15),(cx+21,ground+18),(cx+1,ground+18)],"#434849",INK,.7)
        a.lineset([[(cx+j,ground+15.4),(cx+j+1.2,ground+17.6)] for j in range(2,18,3)],"#938c78",.75)
    for x in (540,1212):
        a.oval(x,ground+38,16,3.2,"#535759",INK,.85)
        a.oval(x,ground+37.9,12.8,2.0,"none","#96917d",.65)
    for x in range(25,1920,143):
        yy=ground+52+rng.randrange(-8,12)
        a.path(f"M{point(x,yy)}l13 -2 7 1 10 -3 5 .5m-15 1.5 3 2.3 7 .3","none","#484b50",.7)


# Each slash-separated run is one uninterrupted block between alley mouths.
# Width weights vary the rhythm even where a neighborhood has similar housing.
STREETS = {
 ("corner","near"): [
  [("stoop","",.81,0),("records","SUGAR LANE RECORDS",1.06,1),("stoop","",1.42,2)],
  [("barber","LEON'S BARBER",.95,5),("stoop","",1.2,2),("market","BELL GROCERY",1.15,1)],
  [("stoop","",1,4),("cafe","SUGAR HILL CAFE",1.1,3)],
  [("books","GOOD COMPANY BOOKS",1,1),("stoop","",1.1,2)]],
 ("corner","far"): [
  [("market","VEGA PRODUCE",.85,5),("dock","VEGA COLD STORAGE",1.15,1)],
  [("books","SECOND HAND BOOKS",1,6),("wash","LORRAINE'S WASH",1.35,2),("stoop","",1.1,7)],
  [("stoop","",1.1,0),("barber","CROWN BARBER",.9,5)],
  [("cafe","SWEET PEA",1.2,3),("stoop","",1,1)]],
 ("march","near"): [
  [("books","PEOPLE'S BOOKS",1,0),("stoop","",1.12,3)],
  [("hall","MASON HALL",1.15,5),("stoop","",1.05,1),("cafe","ALMA'S KITCHEN",1,6)],
  [("stoop","",1.1,0),("print","JOB PRINTING",1,4)],
  [("market","EL SOL MARKET",1.15,3),("stoop","",1,1)]],
 ("march","far"): [
  [("stoop","",1.12,3),("clinic","UPTOWN CLINIC",1.2,5)],
  [("hall","COMMUNITY HALL",1.4,2),("stoop","",1.25,1),("records","SOUL CITY",.8,6)],
  [("market","FAMILY FOODS",1,0),("books","LIBERATION BOOKS",1.13,7)],
  [("stoop","",1.1,6),("cafe","ELLIS LUNCH",.88,3)]],
 ("printshop","near"): [
  [("books","PAPER HOUSE",.75,5),("print","RUTH'S PRINT WORKS",1.5,1)],
  [("stoop","",1,4),("print","TYPE & LETTERPRESS",1.5,3),("garage","PAPER LOADING",1,7)],
  [("print","BELL OFFSET",1.35,0),("books","THE READING ROOM",1,2)],
  [("stoop","",1,5),("radio","RELAY AUDIO",1,4)]],
 ("printshop","far"): [
  [("garage","PLATE DEPT",1.1,7),("stoop","",.85,1)],
  [("print","BINDERY 3",1.15,6),("freight","POWER HOUSE",1.15,3),("radio","WIRE & VALVE",.9,5)],
  [("garage","PAPER STORES",1.35,4),("stoop","",1,7)],
  [("print","UNION PRESS",1.3,1),("books","FINE PAPERS",1,5)]],
 ("rail","near"): [
  [("garage","RAY'S AUTO",1.3,4),("cafe","VIADUCT DINER",1,5)],
  [("freight","NORTH FREIGHT",1.35,1),("market","WHOLESALE",1,3),("stoop","",1,7)],
  [("cafe","NIGHT OWL",.8,5),("garage","MOTOR REPAIR",1.25,0)],
  [("radio","JUNCTION RADIO",1.1,6),("freight","RECEIVING",1.1,1)]],
 ("rail","far"): [
  [("freight","TRANSIT STORE",1.5,7),("radio","BELL ELECTRIC",.82,3)],
  [("garage","CAR SERVICE",1.1,4),("freight","COLD STORAGE",1.4,6),("cafe","NORA'S GRILL",.8,5)],
  [("garage","SIGNAL WORKS",1.3,1),("freight","ARCH 12",1.3,7)],
  [("freight","FREIGHT GATE",1.35,3),("stoop","",.9,4)]],
 ("shelter","near"): [
  [("stoop","",.8,0),("hall","BELL HOUSE",1.4,1)],
  [("clinic","DROP IN CENTRE",1.25,5),("cafe","COMMUNITY KITCHEN",1.15,6),("stoop","",1.3,2)],
  [("stoop","",1,0),("hall","MUTUAL AID",1.12,1)],
  [("garage","VAN SERVICE",1.2,3),("radio","FREE RADIO",1,5)]],
 ("shelter","far"): [
  [("cafe","EAST SIDE CAFE",1,2),("stoop","",1.25,6)],
  [("hall","PARISH OFFICE",.9,1),("garage","SERVICE ALLEY",1.35,7),("clinic","FAMILY CLINIC",1,5)],
  [("stoop","",1,0),("market","GARDEN SUPPLY",1.1,3)],
  [("radio","STATION HOUSE",1.12,1),("hall","WELCOME HALL",1,2)]],
}

def civic_banner(a,x,y,w,words,cloth):
    with a.local(x,y):
        a.path(f"M-6 -3 0 1Q{point(w/2,3.8)} {point(w,0)}l6 -3M0 0v13M{n(w)} 0v13","none",IRON,1)
        a.path(f"M0 0Q{point(w/2,3.2)} {point(w,0)}v14q{point(-w*.47,3.2)} {point(-w,0)}Z",cloth,INK,.8)
        lettering(a,words,w*.5,4.6,w-6,6.5,"#5c4940",1.4)
        a.lineset([[(2,1.1),(5,4),(4.5,9)],[(w-2,1.2),(w-5,4)]],"#b59e78",.7)


def facade(a,x,base,w,kind,words,mi,scene,ordinal,far):
    mat=MATERIALS[mi]
    if far:
        mat=[tint(co,"#697781",.13) for co in mat]
    if scene=="rail":
        mat=[tint(co,"#57636a",.14) for co in mat]
    bright,body,shade,light,mortar=mat
    rng=a.rng
    with a.local(x,base):
        industrial=kind in ("garage","freight","print")
        rows=rng.choice((1,2,2,3)) if industrial else rng.choice((2,3,3,4))
        if kind=="stoop":
            rows=rng.choice((2,3,3))
        h=96+rows*48
        top=-h
        a.rect(0,top,w,h,body,INK,1.1)
        a.poly([(0,top),(w*.64,top),(w*.54,-106),(w*.30,-26),(0,-12)],bright)
        cols=max(2,round(w/40)) if industrial else max(3,round(w/37))
        ww=min(34 if industrial else 23,w/cols-(10 if industrial else 11))
        step=w/cols
        bays=[(step*(i+.5)-ww/2,-124-row*48,ww,32) for row in range(rows) for i in range(cols)]
        masonry(a,w,top,mat,-25 if kind=="stoop" else -81,bays)
        wear(a,w,top,-82 if kind!="stoop" else -24,mat,bays)
        # Deep relief at party walls, ornamental cornices and basement courses.
        a.rect(w-4,top+3,4,h-3,shade)
        hatch(a,w-4,top+4,4,h-4,mortar,5)
        for yy in range(int(top)+17,-80,11):
            if mi in (0,2,5):
                a.rect(.4,yy,5 if yy%2 else 6.5,8,tint(bright,light,.3),mortar,.45)
        cornice(a,w,top,mat,ordinal%2)
        if ordinal%3!=1:
            a.rect(w*.75,top-12,6,11,body,INK,.8)
            a.rect(w*.75-1,top-13,8,2,light,INK,.65)
        if ordinal%3==0:
            tank(a,w*.65,top-1,.8 if far else 1)
        if ordinal%2==0:
            aerial(a,w*.23,top-1,.78 if industrial else 1)
        for row in range(rows):
            yy=-124-row*48
            for i in range(cols):
                fx=step*(i+.5)-ww/2
                window(a,fx,yy,ww,32 if industrial else 34,mat,2 if industrial else (mi+row)%2)
                if industrial:
                    a.lineset([((fx+ww/3,yy+3),(fx+ww/3,yy+30)),((fx+ww*.68,yy+3),(fx+ww*.68,yy+31))],INK,.95)
                elif (ordinal+i*3+row*7)%16==1:
                    a.rect(fx+ww*.32,yy+26,ww*.64,8,"#8c8e7e",INK,.8)
                    a.lineset([[(fx+ww*.46,yy+k),(fx+ww*.87,yy+k)] for k in (28,30,32)],"#444b49",.7)
            if mi in (2,3,5):
                a.lineset([[(1,yy+37.8),(w-1,yy+37.8)]],mortar,1)
                a.lineset([[(1,yy+38.8),(w-1,yy+38.8)]],light,.7)
        if (ordinal%3!=1 or scene=="rail") and rows>=2:
            escape_stairs(a,step*.5-ww*.48,min(w*.53,step+ww*.96),-90-(rows-1)*48,-89)
        if kind=="stoop":
            stoops(a,w,mat,ordinal)
        else:
            showroom(a,w,kind,words,mat)
        if kind=="stoop":
            a.rect(3,-47,7.3,4.4,"#614a39",INK,.55)
            lettering(a,str(178+ordinal*13),6.7,-46.2,5.9,2.5,"#e1c597",1.4)
        if ordinal%3==0 and kind not in ("garage","freight"):
            xx=w-4.2
            a.path(f"M{point(xx,top+17)}v{n(h*.26)}l-1.5 2v{n(h*.25)}l1.1 2v{n(h*.32)}",
                   "none",tint(mortar,INK,.5),1.85)
            a.lineset([[(xx-1.1,top+18),(xx-1.1,top+h*.24)],[(xx-2.2,top+h*.4),(xx-2.2,top+h*.51)]],
                      tint(bright,light,.35),.58)
        if scene=="march" and ordinal in (1,2,4,6,8):
            if kind=="stoop":
                for j in range(3):
                    poster(a,2+j*7.5,-56,6.7,10.8,rng.choice(("#d6bc8f","#bd8c71","#b5b09a")),j)
            else:
                civic_banner(a,w*.45,-102,w*.49,("MARCH FOR MARCUS","WITNESSES","WE REMEMBER")[ordinal%3],"#d8bd94")
        if scene=="shelter" and kind=="hall":
            with a.local(w*.68,-112):
                a.path("M-14 11V-1Q-14 -9 0 -17Q14 -9 14 -1V11Z","#52686b",INK,1.3)
                a.path("M-12 9V-1Q-12 -8 0 -14Q12 -8 12 -1V9Z","none","#c6ac7b",1.2)
                a.oval(0,1,3.5,3.5,"#cf9f62")
                a.path("M-10 8 -7 3 -3 5 0 8 3 4 6 3 10 8M-8 -6 -4 -2M0 -10V-5M8 -6 4 -2","none","#debd87",1.3)
        if scene=="printshop" and kind in ("print","freight","garage"):
            for j in range(3):
                crate(a,3+j*6,-1-4*(j%2),12,False)
            for j in range(2):
                poster(a,w-9-j*8,-35-j,6.4,10.2,"#cfb994",j)


def car(a,x,y,s,color,van=False):
    with a.local(x,y,s):
        a.oval(0,-.2,46,2,"#47484a")
        if van:
            a.path("M-48 -6 -47 -26Q-47 -31 -43 -31H17Q21 -30 24 -24L33 -14 43 -12 46 -9 46 -3H-47Z",color,INK,1.2)
            a.poly([(6,-28),(17,-28),(22,-23),(28,-15),(6,-15)],"#708185",INK,1)
            a.path("M-43 -27H1V-6M-40 -23h32M3 -28v22M6 -12h6","none",tint(color,INK,.6),1)
            a.lineset([[(11,-27),(8,-23)],[(18,-24),(13,-18)]],"#b2ada0",.9)
        else:
            a.path("M-45 -6 -44 -13 -41 -15 -23 -17 -12 -26Q-10 -27 6 -27L22 -25 32 -17 44 -14 47 -10 46 -4 -44 -3Z",color,INK,1.2)
            a.poly([(-21,-17),(-11,-25),(-3,-25),(-3,-17)],"#859198",INK,.7)
            a.poly([(-1,-25),(7,-25),(18,-23),(26,-17),(-1,-17)],"#68757c",INK,.85)
            a.lineset([[(-15,-18),(-8,-24)],[(12,-24),(6,-18)]],"#bcb8a3",1)
            a.path("M-44 -13 -23 -15 30 -15 43 -13M-18 -14 -16 -6H2V-15M4 -15v9h20l4 -8M-14 -12h4m15 0h4","none",tint(color,INK,.65),.85)
        for k in (-28,29):
            a.oval(k,-4.1,6.5,6.5,"#302d31",INK,1.15)
            a.oval(k,-4.1,3.6,3.6,"#b4afa0","#4a4848",.85)
            a.oval(k,-4.1,1.2,1.3,"#6c6d69")
        a.path("M-46 -4h9m15 0h44m15 -.5h9","none","#c2b8a1",1.5)
        a.path("M37 -12h7l1 2h-8Z","#e3c994",INK,.65)
        a.rect(-44,-12,3.4,3.1,"#ac5948",INK,.45)


def railway(a,ground,far):
    beam=ground-(118 if far else 143)
    with a.local(0,beam):
        a.rect(0,-16,1920,20,"#3c4b50",INK,1.8)
        a.rect(0,-18,1920,3,"#736d59",INK,1)
        a.rect(0,2,1920,3,"#565952",INK,1)
        for x in range(-22,1920,52):
            a.path(f"M{point(x,-13)}l22 13 22 -13m-44 0h44m-44 13h44","none","#252e34",2.4)
            a.path(f"M{point(x,-12)}l22 12 22 -12","none","#878574",.7)
            a.rect(x-2,-14,4,16,"#5b6562",INK,.7)
            a.oval(x,-11,.7,.7,"#a2987d")
            a.oval(x,-1,.8,.8,"#a2987d")
        for x in ([164,634,1247,1740] if far else [43,574,1190,1800]):
            h=ground-13-beam
            with a.local(x,4):
                a.path(f"M-25 0H24L8 14 5 23 4 {n(h)}H-5L-6 22 -9 14Z","#414c4c",INK,1.3)
                a.poly([(-23,1),(-9,4),(-5,15),(-4,6),(4,5),(5,21),(7,12),(20,1)],"#71776a")
                a.rect(-2.8,8,2.3,h-8,"#7b7d6e")
                a.rect(-6,h-4,12,4,IRON,INK,.8)
                for j in range(12,int(h)-2,13):
                    a.oval(2,j,.85,.85,"#a2987d")


def shelter_stop(a,x,y):
    with a.local(x,y):
        a.poly([(-4,-53),(59,-53),(64,-49),(-6,-49)],"#62716b",INK,1)
        for k in (0,28,58):
            a.rect(k,-48,2.4,47,"#687771",INK,.8)
        a.rect(3,-47,22,39,"#838982",INK,.7)
        poster(a,5,-45,18,26,"#d3b587",1)
        a.rect(28,-15,29,3.3,"#a2876c",INK,.8)
        a.lineset([[(33,-12),(33,-1)],[(52,-12),(52,-1)]],IRON,1.4)
        a.path("M33 -28 44 -42M35 -25 49 -43","none","#babc9f",.9)


def candles(a,x,y):
    with a.local(x,y):
        a.path("M-17 0 -12 -3 -5 -4 8 -3 16 -1 11 0Z","#736b5b")
        for j in range(8):
            xx=-12+j*3.2; yy=-.5-a.rng.uniform(0,2)
            a.rect(xx,yy-3.5,1.9,3.5,a.rng.choice(("#b67552","#ddd0a8","#a8a39a")),INK,.45)
            a.path(f"M{point(xx+.4,yy-3.8)}q-.6 -1 .7 -2.7q1.3 2 -.7 2.7Z","#f4c571")
        for j in range(6):
            xx=a.rng.uniform(6,16); yy=a.rng.uniform(-10,-4)
            a.lineset([[ (xx-6,-.7),(xx,yy)]],"#5e6d49",.65)
            a.oval(xx,yy,1.7,1.4,"#bd765a")


def cloud_bank(a,w,seed,back=True):
    rng=Random(seed)
    if back:
        a.rect(0,0,w,480,"url(#sky)")
    for _ in range(26):
        x=rng.uniform(-60,w-10); y=rng.uniform(10,132); width=rng.uniform(25,90)
        pts=[(x,y)]
        for k in range(1,11):
            pts.append((x+width*k/11,y-rng.uniform(1,5)-sin(k*pi/12)*5))
        pts.append((x+width,y-2))
        pts.extend([(x+width*.67,y-1.5),(x+width*.57,y+.5),(x+width*.42,y-.6),(x+width*.17,y+1.6)])
        a.poly(pts,rng.choice(("#a5a6a5","#b3ac9d","#c2b49f","#969fa4")))
        a.lineset([[(x+width*.15,y+3.5),(x+width*.39,y+2.4),(x+width*.48,y+2.3)]],"#d1bd9f",.65)


def gradients(a,far=False,scene="corner"):
    a.gradient("sky",[(0,"#657c92"),(52,"#9aa6ab"),(100,"#e3c8a3")])
    a.gradient("concrete",[(0,"#a69482" if far else "#a9967f"),(62,"#c2b294" if far else "#cbb597"),(100,"#aa9c89")])
    a.gradient("road",[(0,"#656464"),(36,"#75716c"),(100,"#4b5058")])
    a.gradient("interior",[(0,"#342f30"),(45,"#655445"),(100,"#88715a")])


def plate(scene,street,seed):
    far=street=="far"; ground=340 if far else 410
    a=Drawing(1920,480,f"{scene.title()} · {street} sidewalk · Harlem, 1994",seed)
    gradients(a,far,scene)
    with a.group(name="sky-and-distant-roofs"):
        cloud_bank(a,1920,seed)
        for i,c in enumerate(([445,1105,1605] if far else [380,1040,1540])):
            skyline(a,c-77,ground-256-i*13,148,149,seed+i)
    crossings=[445,1105,1605] if far else [380,1040,1540]
    radii=([35,40,33] if far else [33,37,36])
    with a.group(name="sidewalk-and-curb"):
        pavement(a,ground,far,seed)
    spans=[]; previous=-3
    for c,half in zip(crossings,radii):
        with a.group(name=f"passage-{c}"):
            if scene=="corner" and far and c==crossings[0]:
                service_tunnel(a,c,ground-13,half+1)
            else:
                distant_street(a,c,ground-13,half+1,far,c+seed)
        spans.append((previous,c-half))
        previous=c+half
    spans.append((previous,1923))
    index=0
    for block,((left,right),facades) in enumerate(zip(spans,STREETS[(scene,street)])):
        with a.group(name=f"block-{block+1}"):
            xx=left
            total=sum(v[2] for v in facades)
            for kind,words,size,mi in facades:
                ww=(right-left)*size/total
                if kind=="dock":
                    produce_dock(a,xx,ground-14,ww)
                else:
                    facade(a,xx,ground-14,ww,kind,words,mi,scene,index,far)
                xx+=ww
                index+=1
    with a.group(name="street-furniture"):
        if scene=="rail":
            railway(a,ground,far)
        else:
            locations={
                "corner":([19,647,1414,1864],[209,853,1482]),
                "march":([96,779,1312,1862],[53,642,1229,1842]),
                "printshop":([51,657,1467],[236,919,1761]),
                "shelter":([37,659,1173,1741],[163,775,1427,1883])}[scene][far]
            for j,x in enumerate(locations):
                tree(a,x,ground-5,.76 if (j+int(far))%3==1 else 1.02,scene!="printshop" or j%2==0)
        for j,c in enumerate(crossings):
            lamp(a,c+(-1 if j%2 else 1)*(radii[j]+9),ground-3,.91 if far else 1,j==0)
            if j%2==0:
                bin_can(a,c-radii[j]-8,ground-5)
            else:
                hydrant(a,c+radii[j]+11,ground+1)
        if scene in ("corner","march"):
            candles(a,263 if not far else 554,ground-7)
        if scene=="shelter":
            shelter_stop(a,354 if far else 805,ground-10)
        cars={
            "corner":(((-12,"#663e3a"),(1122,"#5b6b6a")),((328,"#914d41"),(1768,"#626b72"))),
            "march":(((1201,"#596b70"),),((775,"#7f6048"),)),
            "printshop":(((833,"#6d7771"),(1739,"#846657")),((253,"#696f71"),(1512,"#795345"))),
            "rail":(((295,"#8e6046"),(1674,"#526572")),((839,"#616f6b"),(1900,"#884b43"))),
            "shelter":(((1396,"#9b9c85"),),((393,"#735752"),(1779,"#6e7d80"))),
        }[scene][far]
        for j,(x,col) in enumerate(cars):
            car(a,x,ground+42,1.12 if not far else 1.03,col,scene=="shelter" and not far or scene=="printshop" and not j)
    a.save(f"{scene}-{street}.svg")


def title_plate():
    a=Drawing(1280,720,"Bell Avenue, Harlem · October 1994",1994)
    gradients(a)
    a.gradient("evening",[(0,"#526783"),(49,"#8d9aab"),(83,"#dfb890"),(100,"#e3b481")])
    a.rect(0,0,1280,720,"url(#evening)")
    with a.group("translate(0 95) scale(1.25 1.2)"):
        cloud_bank(a,1024,882,False)
    skyline(a,350,129,590,343,166)
    # A slender stepped tower anchors the distant avenue.
    with a.local(693,457,1.5):
        a.path("M-20 0V-67H-15V-83H-10V-95H-6V-102L-3 -112 -1 -132 1 -112 4 -104 7 -102V-95H11V-83H15V-67H19V0Z","#829198")
        a.lineset([[(j,-90+abs(j)*1.8),(j,-11)] for j in range(-11,14,3)],"#b5b3a1",.95)
        a.lineset([[(1,-119),(2,-27)],[(5,-93),(5,-36)]],"#bcb5a0",1.3)
    # Buildings step into the distance on both sides of the cross-street.
    for k,(x,y,s,w,kind,name,mi) in enumerate([
        (472,529,.72,151,"stoop","",6),(559,509,.60,125,"cafe","CAFE",3),
        (786,526,.76,159,"stoop","",3),(737,506,.60,126,"books","BOOKS",5)]):
        with a.local(x,y,s):
            facade(a,0,0,w,kind,name,mi,"title",k,False)
    a.poly([(0,545),(563,525),(647,480),(711,480),(788,523),(1280,550),(1280,720),(0,720)],"#666668")
    a.poly([(0,570),(541,552),(660,484),(669,484),(559,562),(0,601)],"#bdad93")
    a.poly([(700,484),(794,536),(1280,551),(1280,576),(789,544),(696,484)],"#baa58a")
    for x,y,s,w,kind,name,mi,idx in [
        (-148,567,2.00,199,"stoop","",3,0),(248,558,1.48,167,"records","SUGAR LANE RECORDS",1,2),
        (768,559,1.51,170,"market","BELL GROCERY",2,1),(1024,570,1.9,178,"stoop","",1,0)]:
        with a.local(x,y,s):
            facade(a,0,0,w,kind,name,mi,"title",idx,False)
    for j in range(4):
        s0=(.16,.22,.30,.44)[j]
        for v in (-1,1):
            with a.local(677+v*(27+26*j),488+8*j,s0):
                tree(a,0,0,.58)
                lamp(a,v*23,-1,.85)
    for side in (-1,1):
        a.lineset([[(674+side*13,492),(674+side*62,555),(674+side*161,702)]],"#b2a28e",1.7)
    for j in range(9):
        x=553+j*29
        a.poly([(x,564),(x+12,564),(x+10+(x-665)*.05,571),(x-4+(x-665)*.05,571)],"#c3b699")
    for col in ("#51565a","#9b9080","#756f68"):
        marks=[]
        for j in range(165):
            xx=a.rng.uniform(0,1280); yy=a.rng.uniform(574,720)
            marks.append([(xx,yy),(xx+4,yy-.6),(xx+a.rng.uniform(5,28),yy-1)])
        a.lineset(marks,col,.85)
    lamp(a,516,558,1.53,True)
    lamp(a,792,551,1.2)
    tree(a,65,566,2.9)
    tree(a,1207,570,2.65)
    hydrant(a,761,564)
    car(a,988,590,2.25,"#784741")
    car(a,585,520,.39,"#53616a")
    car(a,720,507,.28,"#7a675b")
    a.save("title.svg")


def crossing_veil():
    a=Drawing(1920,1080,"Crossing shadow",311)
    a.rect(0,0,1920,1080,"#101418")
    for left in (True,False):
        with a.group("" if left else "translate(1920 0) scale(-1 1)"):
            for k,col in enumerate(("#13181b","#181d20","#1d2325")):
                edge=95-k*27
                pts=[(0,0),(edge+9,0)]+[(edge+a.rng.uniform(-16,15),y) for y in range(16,1080,17)]+[(edge,1080),(0,1080)]
                a.poly(pts,col)
            marks=[]
            for _ in range(145):
                xx=a.rng.uniform(0,56); yy=a.rng.uniform(0,1080)
                marks.append([(xx,yy),(xx+a.rng.uniform(3,11),yy-a.rng.uniform(1,6))])
            a.lineset(marks,"#23292a",1)
    a.save("crossing-veil.svg")


if __name__=="__main__":
    for seed,(scene,street) in enumerate(STREETS,117):
        plate(scene,street,seed)
    title_plate()
    crossing_veil()
