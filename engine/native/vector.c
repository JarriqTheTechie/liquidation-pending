/* SVG path conversion and triangle generation. Coordinates remain in artwork units.
 * libtess2 removes interior edges across holes and overlapping stroke components;
 * only exposed edges receive an antialias fringe. The GPU applies camera and rig motion. */
#define NANOSVG_IMPLEMENTATION
#define NANOSVG_ALL_COLOR_KEYWORDS
#include "vector_vendor/nanosvg/nanosvg.h"
#include "vector_vendor/libtess2/Include/tesselator.h"
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

typedef struct {float x, y;} Point;
typedef struct {Point *p; int len, cap;} Points;
typedef struct {float x, y, r, g, b, a;} Vertex;
typedef struct {Vertex *v; int len, cap;} Mesh;
typedef struct {float x, y, coverage, t;} Sample;
typedef struct {float r,g,b,a;} Color;
static const float pi = 3.14159265359f;

static int reserve(void **buffer, int *capacity, int count, size_t stride) {
    if (count <= *capacity) return 1;
    if (count > 6000000) return 0;
    int cap = *capacity ? *capacity * 2 : 128;
    if (cap < count) cap = count;
    void *ptr = realloc(*buffer, (size_t)cap * stride);
    if (!ptr) return 0;
    *buffer = ptr;
    *capacity = cap;
    return 1;
}
static Point point(float x,float y) {Point p={x,y}; return p;}
static Point sub(Point a,Point b) {return point(a.x-b.x,a.y-b.y);}
static Point add(Point a,Point b) {return point(a.x+b.x,a.y+b.y);}
static Point mul(Point a,float s) {return point(a.x*s,a.y*s);}
static float dot(Point a,Point b) {return a.x*b.x+a.y*b.y;}
static float cross(Point a,Point b) {return a.x*b.y-a.y*b.x;}
static Point unit(Point a) {float l=hypotf(a.x,a.y);return l>0?mul(a,1/l):point(0,0);}
static Point normal(Point a) {return point(-a.y,a.x);}

static int append(Points *points,Point p) {
    if(!isfinite(p.x) || !isfinite(p.y) || fabsf(p.x)>TESS_MAX_VALID_INPUT_VALUE || fabsf(p.y)>TESS_MAX_VALID_INPUT_VALUE)return 0;
    if (points->len && dot(sub(p,points->p[points->len-1]),sub(p,points->p[points->len-1])) < 1e-12f) return 1;
    if (!reserve((void**)&points->p,&points->cap,points->len+1,sizeof(Point))) return 0;
    points->p[points->len++]=p;
    return 1;
}
static float chord_error(Point p,Point a,Point b) {
    Point d=sub(b,a), v=sub(p,a);
    float length=dot(d,d);
    float t=length?fmaxf(0,fminf(1,dot(v,d)/length)):0;
    Point e=sub(v,mul(d,t));
    return dot(e,e);
}
static int flatten(Points *points,Point a,Point b,Point c,Point d,float tolerance,int depth) {
    if (depth>=16 || fmaxf(chord_error(b,a,d),chord_error(c,a,d))<=tolerance*tolerance)
        return append(points,d);
    Point ab=mul(add(a,b),.5f), bc=mul(add(b,c),.5f), cd=mul(add(c,d),.5f);
    Point left=mul(add(ab,bc),.5f),right=mul(add(bc,cd),.5f),mid=mul(add(left,right),.5f);
    return flatten(points,a,ab,left,mid,tolerance,depth+1) && flatten(points,mid,right,cd,d,tolerance,depth+1);
}

/* Stroke outlines are unions of consistently wound segment rectangles and joins. */
static void polygon(TESStesselator *t,Point *p,int n) {
    float area=0;
    for (int i=0;i<n;i++) area+=cross(p[i],p[(i+1)%n]);
    if (area<0) for (int i=0;i<n/2;i++){Point a=p[i];p[i]=p[n-1-i];p[n-1-i]=a;}
    tessAddContour(t,2,p,sizeof(Point),n);
}
static void disk(TESStesselator *t,Point p,float radius,float tolerance) {
    Point pts[128];
    float delta=acosf(fmaxf(-1,fminf(1,1-tolerance/radius)));
    int count=(int)fmaxf(8,fminf(128,ceilf(pi/fmaxf(delta,.001f))));
    for (int i=0;i<count;i++){float a=2*pi*i/count;pts[i]=add(p,point(radius*cosf(a),radius*sinf(a)));}
    polygon(t,pts,count);
}
static void stroke_path(TESStesselator *t,Points *points,int closed,const NSVGshape *shape,float tolerance) {
    Point *p=points->p;
    int n=points->len;
    float r=shape->strokeWidth*.5f;
    if (n<2 || !(r>0)) return;
    int edges=closed?n:n-1;
    for (int i=0;i<edges;i++){
        Point a=p[i], b=p[(i+1)%n], d=unit(sub(b,a)), side=mul(normal(d),r);
        if (!closed && shape->strokeLineCap==NSVG_CAP_SQUARE){
            if (!i) a=sub(a,mul(d,r));
            if (i==edges-1) b=add(b,mul(d,r));
        }
        Point corners[]={add(a,side),sub(a,side),sub(b,side),add(b,side)};
        polygon(t,corners,4);
    }
    for (int i=closed?0:1;i<(closed?n:n-1);i++){
        Point c=p[i], a=unit(sub(c,p[(i+n-1)%n])), b=unit(sub(p[(i+1)%n],c));
        float turn=cross(a,b);
        if (fabsf(turn)<1e-6f) continue;
        if (shape->strokeLineJoin==NSVG_JOIN_ROUND){disk(t,c,r,tolerance);continue;}
        float outside=turn>0?-r:r;
        Point prev=mul(normal(a),outside),next=mul(normal(b),outside);
        Point corners[]={c,add(c,prev),add(c,next),c};
        int count=3;
        if (shape->strokeLineJoin==NSVG_JOIN_MITER) {
            Point bisector=unit(add(prev,next));
            float k=dot(bisector,next)/r;
            if (k>0 && 1/k<=shape->miterLimit) {
                corners[3]=corners[2];corners[2]=add(c,mul(bisector,r/k));count=4;
            }
        }
        polygon(t,corners,count);
    }
    if (!closed && shape->strokeLineCap==NSVG_CAP_ROUND){
        disk(t,p[0],r,tolerance);disk(t,p[n-1],r,tolerance);
    }
}
static Color rgba(unsigned value) {
    Color color={(value&255)/255.f,((value>>8)&255)/255.f,((value>>16)&255)/255.f,(value>>24)/255.f};
    return color;
}
static Sample mix(Sample a,Sample b,float f) {
    Sample out={a.x+(b.x-a.x)*f,a.y+(b.y-a.y)*f,a.coverage+(b.coverage-a.coverage)*f,a.t+(b.t-a.t)*f};
    return out;
}
static Sample sample(Point p,float coverage,const NSVGpaint *paint) {
    Sample v={p.x,p.y,coverage,0};
    if (paint->type==NSVG_PAINT_LINEAR_GRADIENT){
        const float *m=paint->gradient->xform;v.t=m[1]*p.x+m[3]*p.y+m[5];
    }
    return v;
}
static int clip_stop(const Sample *input,int count,Sample *output,float stop,int above) {
    int n=0;
    for(int i=0;i<count;i++){
        Sample a=input[(i+count-1)%count],b=input[i];
        int av=above?a.t>=stop:a.t<=stop, bv=above?b.t>=stop:b.t<=stop;
        if(av!=bv)output[n++]=mix(a,b,(stop-a.t)/(b.t-a.t));
        if(bv)output[n++]=b;
    }
    return n;
}
static int emit(Mesh *mesh,Sample *pts,int count,Color a,Color b,float lo,float hi,float opacity) {
    if(count<3)return 1;
    if(!reserve((void**)&mesh->v,&mesh->cap,mesh->len+3*(count-2),sizeof(Vertex)))return 0;
    for(int i=1;i<count-1;i++){
        int ids[3]={0,i,i+1};
        for(int j=0;j<3;j++){
            Sample p=pts[ids[j]];float f=hi>lo?fmaxf(0,fminf(1,(p.t-lo)/(hi-lo))):0;
            Vertex v={p.x,p.y,a.r+(b.r-a.r)*f,a.g+(b.g-a.g)*f,a.b+(b.b-a.b)*f,
                      (a.a+(b.a-a.a)*f)*p.coverage*opacity};
            mesh->v[mesh->len++]=v;
        }
    }
    return 1;
}
/* Split only triangles crossing a paint stop; hardware interpolation is exact within each interval. */
static int triangle(Mesh *mesh,Sample a,Sample b,Sample c,const NSVGpaint *paint,float opacity){
    Sample tri[]={a,b,c},tmp[8],clipped[8];
    if(paint->type==NSVG_PAINT_COLOR){Color flat=rgba(paint->color);return emit(mesh,tri,3,flat,flat,0,0,opacity);}
    const NSVGgradient *g=paint->gradient;
    if(!g || !g->nstops)return 1;
    float low=fminf(a.t,fminf(b.t,c.t)),high=fmaxf(a.t,fmaxf(b.t,c.t));
    for(int i=0;i<=g->nstops;i++){
        int p=i?i-1:0,q=i<g->nstops?i:i-1;
        float l=i?g->stops[p].offset:-FLT_MAX, h=i<g->nstops?g->stops[q].offset:FLT_MAX;
        if(low>h || high<l || h<=l)continue;
        int n=clip_stop(tri,3,tmp,l,1);n=clip_stop(tmp,n,clipped,h,0);
        if(!emit(mesh,clipped,n,rgba(g->stops[p].color),rgba(g->stops[q].color),
                 g->stops[p].offset,g->stops[q].offset,opacity))return 0;
        if(low==high && low<=h)break;
    }
    return 1;
}
static int paint_shape(Mesh *mesh,const NSVGshape *shape,int stroke,float scale){
    const NSVGpaint *paint=stroke?&shape->stroke:&shape->fill;
    if(paint->type!=NSVG_PAINT_COLOR && paint->type!=NSVG_PAINT_LINEAR_GRADIENT)return 1;
    if(stroke && shape->strokeWidth<=0)return 1;
    float opacity=shape->opacity;
    if(paint->type==NSVG_PAINT_LINEAR_GRADIENT)
        opacity*=stroke?shape->gradientStrokeOpacity:shape->gradientFillOpacity;
    TESStesselator *tess=tessNewTess(NULL);
    if(!tess)return 0;
    Points path={0};
    const float tolerance=.22f/scale;
    int ok=1,contours=0;
    for(const NSVGpath *it=shape->paths;it&&ok;it=it->next){
        path.len=0;
        if(!it->npts)continue;
        ok=append(&path,point(it->pts[0],it->pts[1]));
        for(int k=0;k<it->npts-1 && ok;k+=3){
            const float *p=it->pts+2*k;
            ok=flatten(&path,point(p[0],p[1]),point(p[2],p[3]),point(p[4],p[5]),point(p[6],p[7]),tolerance,0);
        }
        if(!ok)break;
        if(path.len>1){Point d=sub(path.p[0],path.p[path.len-1]);if(dot(d,d)<1e-12f)path.len--;}
        if(stroke && path.len>=2){stroke_path(tess,&path,it->closed,shape,tolerance);contours++;}
        if(!stroke && path.len>=3){tessAddContour(tess,2,path.p,sizeof(Point),path.len);contours++;}
    }
    free(path.p);
    float n[]={0,0,1};
    if(ok && contours)ok=tessTesselate(tess,!stroke && shape->fillRule==NSVG_FILLRULE_EVENODD?TESS_WINDING_ODD:TESS_WINDING_NONZERO,
                                        TESS_CONNECTED_POLYGONS,3,2,n);
    if(ok && contours){
        const float *verts=tessGetVertices(tess);
        const int *polys=tessGetElements(tess);
        for(int i=0;i<tessGetElementCount(tess)&&ok;i++){
            const int *poly=polys+i*6;
            Point p[3];Sample s[3];
            for(int j=0;j<3;j++){p[j]=point(verts[2*poly[j]],verts[2*poly[j]+1]);s[j]=sample(p[j],1,paint);}
            ok=triangle(mesh,s[0],s[1],s[2],paint,opacity);
            for(int j=0;j<3 && ok;j++)if(poly[3+j]==TESS_UNDEF){
                int k=(j+1)%3;
                Point edge=sub(p[k],p[j]);
                float sign=cross(edge,sub(p[(j+2)%3],p[j]))>0?-1:1;
                Point delta=mul(unit(normal(edge)),sign*.75f/scale);
                Sample a=sample(add(p[j],delta),0,paint),b=sample(add(p[k],delta),0,paint);
                ok=triangle(mesh,s[j],s[k],b,paint,opacity) && triangle(mesh,s[j],b,a,paint,opacity);
            }
        }
    }
    tessDeleteTess(tess);
    return ok;
}
EXPORT int lp_svg_mesh(const char *source,float scale,void **output,int *count){
    if(!source || !isfinite(scale) || scale<=0 || !output || !count)return 0;
    *output=NULL;*count=0;
    size_t length=strlen(source)+1;
    char *copy=(char*)malloc(length);
    if(!copy)return 0;
    memcpy(copy,source,length);
    NSVGimage *image=nsvgParse(copy,"px",96);
    free(copy);
    if(!image)return 0;
    Mesh mesh={0};int ok=1;
    for(const NSVGshape *s=image->shapes;s&&ok;s=s->next)if(s->flags&NSVG_FLAGS_VISIBLE){
        ok=paint_shape(&mesh,s,0,scale)&&paint_shape(&mesh,s,1,scale);
    }
    nsvgDelete(image);
    if(!ok){free(mesh.v);return 0;}
    *output=mesh.v;*count=mesh.len;return 1;
}
EXPORT void lp_svg_free(void *ptr){free(ptr);}

/* Sampler textures use the same painted triangles and AA fringes as geometry rendering. */
EXPORT int lp_svg_raster(const char *source,int width,int height,unsigned char *rgba) {
    if (!rgba || width < 1 || height < 1 || (size_t)width * height > 16777216) return 0;
    void *geometry = NULL;
    int count = 0;
    if (!lp_svg_mesh(source,1.f,&geometry,&count)) return 0;
    memset(rgba,0,(size_t)width*height*4);
    const Vertex *vertices = (const Vertex *)geometry;
    for (int i=0;i<count;i+=3) {
        Vertex a=vertices[i], b=vertices[i+1], d=vertices[i+2];
        float area=(b.x-a.x)*(d.y-a.y)-(b.y-a.y)*(d.x-a.x);
        if (fabsf(area)<1e-8f) continue;
        if (area<0) { Vertex temp=b; b=d; d=temp; area=-area; }
        int x0=(int)fmaxf(0,floorf(fminf(a.x,fminf(b.x,d.x))));
        int y0=(int)fmaxf(0,floorf(fminf(a.y,fminf(b.y,d.y))));
        int x1=(int)fminf((float)width,ceilf(fmaxf(a.x,fmaxf(b.x,d.x))));
        int y1=(int)fminf((float)height,ceilf(fmaxf(a.y,fmaxf(b.y,d.y))));
        for(int y=y0;y<y1;y++) for(int x=x0;x<x1;x++){
            float px=x+.5f,py=y+.5f;
            float u=((b.x-px)*(d.y-py)-(b.y-py)*(d.x-px))/area;
            float v=((d.x-px)*(a.y-py)-(d.y-py)*(a.x-px))/area;
            float w=1.f-u-v;
            if (u<0||v<0||w<0) continue;
            if ((u==0&&(b.y>d.y||(b.y==d.y&&b.x<d.x))) ||
                (v==0&&(d.y>a.y||(d.y==a.y&&d.x<a.x))) ||
                (w==0&&(a.y>b.y||(a.y==b.y&&a.x<b.x)))) continue;
            unsigned char *out=rgba+4*((size_t)y*width+x);
            float alpha=fminf(1,fmaxf(0,u*a.a+v*b.a+w*d.a));
            float old=(out[3]/255.f)*(1-alpha), total=alpha+old;
            if(total<=0) continue;
            float color[3]={u*a.r+v*b.r+w*d.r,u*a.g+v*b.g+w*d.g,u*a.b+v*b.b+w*d.b};
            for(int c=0;c<3;c++) out[c]=(unsigned char)roundf(fminf(255.f,fmaxf(0.f,(255.f*alpha*color[c]+out[c]*old)/total)));
            out[3]=(unsigned char)roundf(255.f*total);
        }
    }
    free(geometry);
    return 1;
}
