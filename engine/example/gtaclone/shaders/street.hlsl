// Port Calder's world and shadow passes use the same metre-space light projection.
cbuffer ObjectData : register(b0, space1) {
    column_major float4x4 world;
    float4 normal_x, normal_y, normal_z;
    float4 tint_kind;
};
cbuffer ViewData : register(b1, space1) {
    column_major float4x4 projection_view;
    float4 eye;
};

static const float3 sun = float3(-.90, .91, -.44);
float3 shadow_clip(float3 p) {
    return float3((p.xz - p.y * (sun.xz / sun.y)) / 76., (55. - p.y) / 60.);
}

struct Vertex {
    float3 p : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 n : TEXCOORD3;
};
struct Surface {
    float4 pos : SV_Position;
    float2 uv : TEXCOORD0;
    float3 color : TEXCOORD1;
    float3 normal : TEXCOORD2;
    float3 p : TEXCOORD3;
    float3 view : TEXCOORD4;
    nointerpolation float kind : TEXCOORD5;
};
Surface street_vertex(Vertex v) {
    Surface o;
    o.p = mul(world, float4(v.p, 1)).xyz;
    o.pos = mul(projection_view, float4(o.p, 1));
    o.uv = v.uv;
    o.color = v.color * tint_kind.rgb;
    o.normal = normal_x.xyz * v.n.x + normal_y.xyz * v.n.y + normal_z.xyz * v.n.z;
    o.view = eye.xyz - o.p;
    o.kind = tint_kind.w;
    return o;
}
struct CoronaVertex {
    float4 pos : SV_Position;
    float2 radial : TEXCOORD0;
    nointerpolation float3 color : TEXCOORD1;
};
CoronaVertex corona_vertex(Vertex v) {
    CoronaVertex o;
    float3 local_center = v.p - float3(v.uv.x, v.uv.y, v.uv.x);
    float3 center = mul(world, float4(local_center, 1)).xyz;
    float3 toward_eye = eye.xyz - center;
    float3 n = normalize(normal_x.xyz*v.n.x + normal_y.xyz*v.n.y + normal_z.xyz*v.n.z);
    float facing = dot(n, normalize(toward_eye));
    // The lantern diffuser scatters sideways while the signal hood limits its cone.
    float intensity = n.y < -.5 ? smoothstep(-.12, .14, facing) : smoothstep(.03, .52, facing);
    intensity *= 1. - smoothstep(65., 130., length(toward_eye));
    o.pos = mul(projection_view, float4(center, 1));
    float2 focal = float2(length(projection_view[0].xyz), length(projection_view[1].xyz));
    // Offset in metres before the perspective divide. Depth belongs to the emitter.
    o.pos.xy += focal * v.uv;
    o.radial = v.uv / abs(v.uv.x);
    o.color = v.color * intensity;
    return o;
}

float4 corona_fragment(CoronaVertex s) : SV_Target0 {
    float r2 = dot(s.radial, s.radial);
    float skirt = saturate(1. - r2);
    float glow = skirt * skirt * (.18 * skirt + .38 * exp2(-26. * r2));
    return float4(s.color * glow, 0);
}

#ifdef __spirv__
#define TEX [[vk::combinedImageSampler]]
#else
#define TEX
#endif
TEX Texture2D<float4> albedo : register(t0, space2);
TEX SamplerState linear_sampler : register(s0, space2);
TEX Texture2D<float4> shadow_map : register(t1, space2);
TEX SamplerState shadow_sampler : register(s1, space2);
cbuffer ContactData : register(b0, space3) {
    float4 contact_count;
    float4 centers[16];  // XZ, root height, strength
    float4 axes[16];     // Scaled right and forward axes of the footprint.
};

float read_shadow(float2 uv, float depth) {
    float2 rg = shadow_map.SampleLevel(shadow_sampler, uv, 0).rg;
    return step(depth, dot(rg, float2(65280., 255.) / 65535.));
}
float sunlight(float3 p, float n_dot_l) {
    float3 sc = shadow_clip(p);
    if (max(abs(sc.x), abs(sc.y)) >= .998 || sc.z <= 0. || sc.z >= 1.) return 1.;
    float2 uv = sc.xy * float2(.5, -.5) + .5;
    float2 dx = ddx(uv), dy = ddy(uv);
    float det = dx.x * dy.y - dx.y * dy.x;
    float2 slope = (ddx(sc.z) * float2(dy.y, -dy.x) + ddy(sc.z) * float2(-dx.y, dx.x))
                 / (abs(det) > 1.e-12 ? det : 1.);
    float depth = sc.z - .00035 - min(.006, (abs(slope.x) + abs(slope.y)) / 2048.) - .0003 * (1. - n_dot_l);
    // Bilinearly filter depth comparisons, keeping moving silhouettes stable between texels.
    float2 grid = uv * 2048. - .5, f = frac(grid);
    float2 c = (floor(grid) + .5) / 2048.;
    float2 step_uv = float2(1. / 2048., 0.);
    return lerp(lerp(read_shadow(c, depth), read_shadow(c + step_uv, depth), f.x),
                lerp(read_shadow(c + step_uv.yx, depth), read_shadow(c + step_uv + step_uv.yx, depth), f.x), f.y);
}
float contact_shade(float3 p) {
    float shade = 0.;
    for (int i = 0; i < (int)contact_count.x; ++i) {
        float2 d = p.xz - centers[i].xy;
        float2 local = float2(dot(d, axes[i].xy), dot(d,axes[i].zw));
        float weight = saturate(1. - dot(local,local));
        float gap = saturate(1. - max(0., centers[i].z - p.y) * 1.8);
        shade = max(shade, weight * weight * gap * centers[i].w);
    }
    return 1. - shade;
}

float3 sky_reflection(float3 r) {
    float towards_sun = pow(saturate(dot(normalize(r.xz + .0001), normalize(sun.xz))), 3.);
    float3 horizon = lerp(float3(.44,.46,.65), float3(.98,.60,.40), towards_sun);
    float3 sky = lerp(horizon, float3(.20,.34,.57), saturate(r.y * 1.75));
    // Reflected horizon darkens below the roof line. The texture supplies the local surroundings.
    return lerp(float3(.085,.10,.15), sky, smoothstep(-.08,.18,r.y));
}

float4 street_fragment(Surface s) : SV_Target0 {
    float4 texel = albedo.Sample(linear_sampler, s.uv);
    clip(texel.a - .5);
    float3 base = s.color * texel.rgb;
    if (s.kind < .5) return float4(base, 1);  // Painted sky dome.
    float3 n = normalize(s.normal + .000001);
    float distance_to_eye = max(length(s.view), .001);
    float3 v = s.view / distance_to_eye;
    float3 l = normalize(sun);
    float nl = saturate(dot(n,l));
    float3 rgb = base;
    if (s.kind != 6 && s.kind != 7) {
        float shadow = sunlight(s.p, nl);
        float sky_fill = saturate(n.y * .5 + .5);
        float3 ambient = lerp(float3(.37,.35,.44), float3(.62,.67,.84), sky_fill);
        rgb = base * (ambient + nl * shadow * float3(.81,.61,.45));
        // Each of the sixteen sidewalk lanterns casts amber light onto nearby surfaces.
        float2 first_lamp = float2(-43.75,-41.79);
        float2 lamp_xz = first_lamp + 24. * clamp(round((s.p.xz - first_lamp) / 24.), 0., 3.);
        float3 lamp = float3(lamp_xz.x, 5.04, lamp_xz.y) - s.p;
        float d2 = max(dot(lamp,lamp), .01);
        float pool = saturate(1. - d2 / 93.);
        rgb += base * float3(1.,.60,.29) * min(.95,26. / (d2 + 3.)) * pool * saturate(dot(n,lamp * rsqrt(d2)));
        float3 r = reflect(-v,n);
        float nv = saturate(dot(n,v));
        float fresnel = pow(1. - nv, 4.);
        float highlight = saturate(dot(n,normalize(l + v)));
        if (s.kind >= 2. && s.kind <= 4.) {
            float gloss = s.kind == 2. ? .10 : s.kind == 3. ? .36 : .57;
            rgb = lerp(rgb, sky_reflection(r), gloss * (.32 + .68 * fresnel));
            rgb += float3(1.,.82,.65) * pow(highlight, s.kind == 4. ? 95. : 48.) * shadow * (.32 + gloss);
        } else if (s.kind == 5.) {
            rgb += sky_reflection(r) * (.045 * fresnel) + float3(.10,.068,.04) * pow(highlight,20.) * shadow;
        } else if (s.kind == 8.) {
            rgb = lerp(rgb, sky_reflection(r), .26 + .37 * fresnel);
        }
        if (s.p.y < .18 && n.y > .65 && distance_to_eye < 38.) rgb *= contact_shade(s.p);
    }
    float fog = 1. - exp(-max(distance_to_eye - 15., 0.) * .0052);
    float warm = pow(saturate(dot(-v.xz, normalize(sun.xz))), 3.);
    float3 haze = lerp(float3(.49,.49,.64), float3(.83,.57,.55), warm);
    return float4(lerp(rgb,haze,min(.83,fog)), 1);
}
