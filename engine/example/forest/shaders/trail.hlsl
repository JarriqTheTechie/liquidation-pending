// Close-up surfaces share the playable forest's irradiance, fog and shadow model.
#include "forest.hlsl"

COMBINED Texture2D<float4> surface_detail : register(t2, space2);
COMBINED SamplerState detail_sampler : register(s2, space2);
COMBINED Texture2DArray<float4> floor_color : register(t3, space2);
COMBINED SamplerState floor_sampler : register(s3, space2);
COMBINED Texture2DArray<float4> floor_detail : register(t4, space2);
COMBINED SamplerState floor_detail_sampler : register(s4, space2);

struct TrailPixel {
    ForestPixel p;
    float2 ground_xz : TEXCOORD7;
};

TrailPixel trail_vertex(Vertex source) {
    TrailPixel result;
    result.p = forest_vertex(source);
    result.ground_xz = mul(model,float4(source.position,1.)).xz + haze_domain.yz;
    return result;
}

float3 mapped_normal(ForestPixel p, float3 n, float2 uv, float2 xy) {
    float3 px = -ddx(p.towards_eye), py = -ddy(p.towards_eye);
    float2 tx = ddx(uv), ty = ddy(uv);
    float determinant = tx.x * ty.y - tx.y * ty.x;
    float3 t = (px * ty.y - py * tx.y) * sign(determinant);
    t -= n * dot(t, n);
    if (abs(determinant) < 1e-12 || dot(t,t) < 1e-20) return n;
    t = normalize(t);
    float3 v_axis = (py * tx.x - px * ty.x) * sign(determinant);
    float3 b = cross(n,t);
    // Green in the source normal maps points toward decreasing PNG row.
    b *= -sign(dot(b,v_axis));
    return normalize(t * xy.x + b * xy.y + n * sqrt(saturate(1.0 - dot(xy,xy))));
}

// A sheared triangular lattice provides three overlapping samples. Each site
// owns a rotation, scale and offset. Project relative to the site so the same
// patch survives negative coordinates and a floating-origin shift exactly.
uint site_hash(int2 cell) {
    uint2 q = uint2(cell) & 2047u;
    uint h = q.x * 1597334677u ^ q.y * 3812015801u;
    h = (h ^ (h >> 16)) * 2246822519u;
    return h ^ (h >> 13);
}

struct FloorSample {
    float3 color;
    float4 detail; // signed normal in ground X/Z, roughness, relative height
};

FloorSample read_floor(int kind, float2 uv, float2 dx, float2 dy, float2 parallax, float relief) {
    FloorSample s;
    s.detail = float4(.5,.5,.85,.5);
    // Color and detail share the texture gradients. Close detail shifts by a
    // few millimetres with viewing direction where roots and moss stand proud.
    [branch] if (relief > 0.) {
        s.detail = floor_detail.SampleGrad(floor_detail_sampler,float3(uv,kind),dx,dy);
        float height_m = (kind == 1 ? .048f : kind == 2 ? .038f : kind == 0 ? .026f : .024f);
        uv += parallax * (s.detail.a-.47) * height_m;
    }
    s.color = floor_color.SampleGrad(floor_sampler,float3(uv,kind),dx,dy).rgb;
    return s;
}

FloorSample site_material(int2 id, float2 local, float2 gx, float2 gy,
                          float2 view_shift, float moss, float mineral, float bank, float leaves, float relief) {
    uint hash = site_hash(id);
    float variation = float((hash >> 8) & 255u) / 255.;
    float scale = (.84 + .30 * float((hash >> 16) & 255u)/255.) / 1.45;
    // A bank of eight normalized rotations avoids per-fragment trigonometry.
    static const float2 axes[8] = {
        float2(1,0),float2(.8,.6),float2(0,1),float2(-.6,.8),
        float2(-1,0),float2(-.8,-.6),float2(0,-1),float2(.6,-.8)};
    float2 u = axes[hash & 7u], v = float2(-u.y,u.x);
    float2x2 uv_axes = float2x2(u,-v) * scale;
    float2 uv = mul(uv_axes,local) + float2(variation,float(hash >> 24)/255.);
    float2 dx = mul(uv_axes,gx), dy = mul(uv_axes,gy);
    float2 parallax = mul(uv_axes,view_shift);
    // Smooth thresholds keep cells continuous where the ecological masks vary.
    float scatter = (variation - .5) * .78;
    float vegetation = moss + scatter - mineral * .12;
    int litter = ((hash >> 22) & 255u) / 255.f < leaves ? 4 : 0;
    int a, b;
    float blend;
    if (vegetation < .18) {
        a=2; b=litter; blend=smoothstep(-.11,.18,vegetation);
    } else {
        a=litter; b=1; blend=smoothstep(.30,.65,vegetation);
    }
    float alluvial = smoothstep(.23,.78,bank + .35*scatter);
    if (alluvial >= .999) {a=b=3;blend=0.;}
    if (blend > .999) {a=b;blend=0.;}
    FloorSample s = read_floor(a,uv,dx,dy,parallax,relief);
    [branch] if (blend>.001) {
        FloorSample t = read_floor(b,uv,dx,dy,parallax,relief);
        float m=saturate(blend+(t.detail.a-s.detail.a)*blend*(1.-blend)*1.15);
        s.color=lerp(s.color,t.color,m); s.detail=lerp(s.detail,t.detail,m);
    }
    [branch] if (alluvial>.001 && alluvial<.999) {
        FloorSample silt = read_floor(3,uv,dx,dy,parallax,relief);
        s.color=lerp(s.color,silt.color,alluvial); s.detail=lerp(s.detail,silt.detail,alluvial);
    }
    float2 xy = (s.detail.rg*255.-128.)/127.;
    s.detail.rg = u*xy.x + v*xy.y;
    s.color *= .91 + .16 * float((hash >> 3) & 31u)/31.;
    return s;
}

FloorSample ground_layers(float2 xz, float2 towards, float moss, float mineral, float bank, float leaves, float relief) {
    float2 grid = float2(xz.x*.5+xz.y*.25,xz.y*.5);
    int2 base = int2(floor(grid));
    float2 f=frac(grid);
    int2 mid = f.x>f.y ? int2(1,0) : int2(0,1);
    float3 weights = float3(1.-max(f.x,f.y), abs(f.x-f.y), min(f.x,f.y));
    // Concentrate coverage around the strongest sample to retain sharp needles.
    weights = max(0.,weights-.055);
    weights *= weights;
    float2 gx=ddx(xz), gy=ddy(xz);
    FloorSample result=(FloorSample)0;
    float sum=0.;
    [loop] for (int i=0;i<3;++i) {
        float w=weights[i];
        [branch] if (w>.0008) {
            int2 corner = i==0 ? int2(0,0) : i==1 ? mid : int2(1,1);
            float2 delta=f-float2(corner);
            float2 local=2.*float2(delta.x-.5*delta.y,delta.y);
            FloorSample s=site_material(base+corner,local,gx,gy,towards,moss,mineral,bank,leaves,relief);
            w *= .58 + s.detail.a;
            sum+=w;result.color+=w*s.color;result.detail+=w*s.detail;
        }
    }
    result.color/=sum; result.detail/=sum;
    return result;
}

// Beyond walking distance individual needles subtend a fraction of a pixel.
// Filter the same surfaces through their real mip chains with two continuous
// world-space warps, keeping the broad mineral, moss and silt patches visible.
float3 middle_ground(float2 xz, float moss, float mineral, float bank, float leaves) {
    const float radians_per_m = 6.2831853 / 256.;
    float3 phase = float3(dot(xz,float2(11.,3.)), dot(xz,float2(-5.,17.)),
                          dot(xz,float2(2.,-7.))) * radians_per_m;
    float3 wave = sin(phase + sin(phase.zxy)*1.9);
    float2 uv=float2(dot(xz,float2(.625,.375)),dot(xz,float2(.375,-.625))) + .58*wave.xy;
    float2 dx=ddx(uv),dy=ddy(uv);
    float habitat=moss+.24*wave.z+.18*wave.x-mineral*.12;
    float sediment=smoothstep(.20,.80,bank+.10*wave.y);
    float3 c=0;
    [branch] if (sediment<.999) {
        float root=1.-smoothstep(-.11,.17,habitat);
        float green=smoothstep(.28,.65,habitat);
        [branch] if (root<.999 && green<.999) {
            float3 litter=floor_color.SampleGrad(floor_sampler,float3(uv,0),dx,dy).rgb;
            float broad=smoothstep(.22,.72,leaves+.30*wave.y);
            [branch] if (broad>.002)
                litter=lerp(litter,floor_color.SampleGrad(floor_sampler,float3(uv,4),dx,dy).rgb,broad);
            c+=(1.-root-green)*litter;
        }
        [branch] if (green>.001)
            c+=green*floor_color.SampleGrad(floor_sampler,float3(uv.yx+.21,1),dx.yx,dy.yx).rgb;
        [branch] if (root>.001)
            c+=root*floor_color.SampleGrad(floor_sampler,float3(uv+.71,2),dx,dy).rgb;
    }
    [branch] if (sediment>.001)
        c=lerp(c,floor_color.SampleGrad(floor_sampler,float3(uv,3),dx,dy).rgb,sediment);
    return c*(.98+.055*wave.z);
}

float4 trail_fragment(TrailPixel input) : SV_Target0 {
    ForestPixel p = input.p;
    float coverage = 1.0;
    float2 uv = p.uv;
    float4 data;
    float3 base;
    float3 n = normalize(p.normal);
    float d = max(length(p.towards_eye), 0.001);
    float3 view = p.towards_eye / d;
    // At 4096 shadow texels the four-neighbour filtered test resolves individual
    // sprays on the ground. It needs two packed-channel gathers in place of nine taps.
    float visible = canopy_visibility(p.light_clip, p.light.w, abs(dot(n,p.light.xyz)), false, d, false);
    float fade = 1.0 - smoothstep(14.0, 38.0, d);
    [branch] if (p.mode_ambient.x == 6.0 || p.mode_ambient.x == 9.0) {
        bool reserve = p.mode_ambient.x == 6.;
        float bank = reserve ? p.color.r : 1. - p.uv.x;
        float mineral = max(reserve ? 1. - p.uv.x : 0., saturate((.92 - n.y) * 2.2));
        float relief = 1.-smoothstep(9.,15.,d);
        float2 shift = view.xz / max(.43,abs(dot(n,view))) * (1.-smoothstep(3.,11.,d));
        data=float4(0.,0.,.84,.5);
        base=0.;
        [branch] if (relief>.0001) {
            FloorSample floor_art = ground_layers(input.ground_xz,shift,p.uv.y,mineral,bank,p.color.g,relief);
            base=floor_art.color; data=floor_art.detail;
        }
        [branch] if (relief<.9999)
            base=lerp(middle_ground(input.ground_xz,p.uv.y,mineral,bank,p.color.g),base,relief);
        float3 t = normalize(float3(n.y,-n.x,0));
        float2 xy = data.rg * relief;
        n = normalize(t*xy.x + cross(t,n)*xy.y + n*sqrt(saturate(1.-dot(xy,xy))));
    } else {
        bool root_bark = p.mode_ambient.x == 10.;
        base = (root_bark ? p.color.rgg : p.color) * albedo.Sample(surface_sampler, uv).rgb;
        data = surface_detail.Sample(detail_sampler, uv);
        [branch] if (root_bark && p.color.b>.02) {
            float3 mantle=floor_color.Sample(floor_sampler,float3(uv,5)).rgb;
            float4 moss_data=floor_detail.Sample(floor_detail_sampler,float3(uv,5));
            float growth=smoothstep(.11,.85,p.color.b+.32*(moss_data.a-data.a)+.65*(mantle.g-mantle.r));
            base=lerp(base,p.color.rgg*mantle,growth);
            data=lerp(data,moss_data,growth);
        }
        n = mapped_normal(p, n, uv, (data.rg * 255.0 - 128.0) * (fade / 127.0));
    }
    float3 h = normalize(view + p.light.xyz);
    float rough = clamp(data.b, 0.22, 1.0);
    float specular = 0.016 * (1.0 - 0.74 * rough) * pow(saturate(dot(n,h)), lerp(90.0,5.0,rough*rough));
    specular *= coverage * fade * visible * saturate(dot(n, p.light.xyz));
    return woodland_light(p, base, n, view, d, visible, false, specular);
}
