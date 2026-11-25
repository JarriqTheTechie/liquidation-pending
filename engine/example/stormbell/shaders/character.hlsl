// Reuse the engine's linear-blend skinning and glTF vertex ABI.
#define SKINNED 1
#define fragment_main stock_fragment
#include "../../../shaders/surface.hlsl"
#undef fragment_main

cbuffer Film : register(b1, space3) { float4 eye_quality; };
cbuffer Ink : register(b1, space1) { float4x4 view_projection; float4 pixel_width; float4 ink_eye; };

float4 anime_fragment(Surface s) : SV_Target0 {
    float4 texel = image.Sample(tex, s.uv);
    if (texel.a * s.color.a < s.flags.x) discard;
    float3 paint = saturate(texel.rgb * s.color.rgb);
    float3 n = normalize(s.normal + float3(0,0.00001,0));
    float3 toward = normalize(eye_quality.xyz - s.world);
    float3 light = normalize(s.sun.xyz);
    float nl = dot(n, light);
    float shadow = 1;
    if (s.flags.y > 0 && all(abs(s.shadow.xy)<1) && s.shadow.z>0 && s.shadow.z<1) {
        float2 uv = s.shadow.xy * float2(.5,-.5) + .5;
        float bias = .0007 + .0016*(1.-saturate(nl));
        float2 packed = shadow_map.SampleLevel(shadow_sampler,uv,0).rg;
        shadow = step(s.shadow.z-bias,dot(packed,float2(65280.,255.)/65535.));
    }
    // Painted flesh keeps its warm half-tones; blue cloth and hair carry deep cool shadows.
    float flesh = smoothstep(.035,.16,paint.r-paint.b) * smoothstep(.39,.70,paint.g) * smoothstep(.52,.82,paint.r);
    float key = smoothstep(-.16,-.055,nl)*lerp(.24,1.,shadow);
    float3 shade = lerp(float3(.58,.62,.78),float3(.86,.70,.74),flesh);
    float3 col = paint * lerp(shade,float3(1.05,1.02,.98),key);
    float value = max(paint.r,max(paint.g,paint.b));
    float specular = dot(n,normalize(light+toward));
    float metal = smoothstep(.04,.18,paint.r-paint.b)*smoothstep(.36,.75,value)*(1.-flesh);
    float hair = 1.-smoothstep(.09,.27,value);
    float band = smoothstep(.83,.865,specular) * (1.-smoothstep(.92,.96,specular));
    col += band * hair * float3(.080,.087,.121);
    col += smoothstep(.924,.946,specular)*metal * float3(.27,.21,.11);
    float rim = 1.-saturate(abs(dot(n,toward)));
    col += smoothstep(.65,.91,rim)*(.35+.65*saturate(n.y))*(1.-.8*flesh)*float3(.115,.14,.19);
    return float4(col,s.flags.x < 0 ? texel.a*s.color.a : 1);
}

struct InkPixel { float4 clip : SV_Position; float facing : TEXCOORD0; };
InkPixel ink_vertex(Vertex v) {
    Surface s = vertex_main(v);
    float4 clip = s.position;
    float2 d = mul(view_projection,float4(normalize(s.normal + .000001),0)).xy;
    d *= pixel_width.zw;
    float2 unit = d * rsqrt(max(.0001,dot(d,d)));
    clip.xy += unit * pixel_width.xy * clip.w;
    // Move the hull behind the painted surface in view space. A constant
    // depth-buffer bias bleeds ink over steep facets in a facial close-up.
    clip.z += .011 / max(.15,clip.w);
    InkPixel result;
    result.clip=clip;
    result.facing=dot(normalize(s.normal+.000001),normalize(ink_eye.xyz-s.world));
    return result;
}
float4 ink_fragment(InkPixel p) : SV_Target0 {
    if(p.facing>.23) discard;
    return float4(.076,.078,.113,1.);
}
