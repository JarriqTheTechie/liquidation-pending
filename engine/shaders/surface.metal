#include <metal_stdlib>
using namespace metal;
struct Vertex {
    float3 position [[attribute(0)]];
    float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]];
    float3 normal [[attribute(3)]];
    float alpha [[attribute(4)]];
#ifdef SKINNED
    float4 joints [[attribute(5)]];
    float4 weights [[attribute(6)]];
#endif
};
struct Surface {
    float4 position [[position]];
    float2 uv;
    float4 color;
    float3 world;
    float3 normal;
    float3 shadow;
    float4 sun;
    float2 flags;
};
struct ObjectData { float4x4 clip_matrix, model, shadow_matrix; float4 tint, nx, ny, nz, sun, settings;
#ifdef SKINNED
    float4x4 palette[64];
#endif
};
vertex Surface vertex_main(Vertex v [[stage_in]], constant ObjectData& o [[buffer(0)]]) {
    Surface s;
    float4 p = float4(v.position, 1);
#ifdef SKINNED
    float4x4 skin = o.palette[int(v.joints.x)]*v.weights.x + o.palette[int(v.joints.y)]*v.weights.y
                  + o.palette[int(v.joints.z)]*v.weights.z + o.palette[int(v.joints.w)]*v.weights.w;
    p = skin * p;
#endif
    s.position = (o.clip_matrix * p);
    s.world = (o.model * p).xyz;
    s.shadow = (o.shadow_matrix * p).xyz;
    s.color = float4(v.color * o.tint.rgb, v.alpha * (o.tint.w < 0 ? o.settings.y : 1));
    s.flags = float2(o.tint.w, o.settings.x);
    float3 n = v.normal;
#ifdef SKINNED
    float3 x = skin[0].xyz, y = skin[1].xyz, z = skin[2].xyz;
    n = (cross(y,z)*n.x + cross(z,x)*n.y + cross(x,y)*n.z) * sign(dot(x,cross(y,z)));
#endif
    s.normal = o.nx.xyz*n.x + o.ny.xyz*n.y + o.nz.xyz*n.z;
    s.uv = v.uv;
    s.sun = o.sun;
    return s;
}
struct Lamp { float4 position_range, color_power, axis_outer, inner; };
struct Lights { float4 count; Lamp lamps[8]; };
fragment float4 fragment_main(Surface s [[stage_in]], texture2d<float> image [[texture(0)]], sampler tex [[sampler(0)]],
        texture2d<float> shadow_map [[texture(1)]], sampler shadow_sampler [[sampler(1)]], constant Lights& lighting [[buffer(0)]]) {
    float4 albedo = image.sample(tex, s.uv);
    if (albedo.a * s.color.a < s.flags.x) discard_fragment();
    float3 normal = s.normal * rsqrt(max(dot(s.normal,s.normal), 1e-16f));
    float diffuse = saturate(dot(normal,normalize(s.sun.xyz)));
    float sunlit = 1;
    if (s.flags.y > 0 && all(abs(s.shadow.xy)<1) && s.shadow.z>0 && s.shadow.z<1) {
        float2 uv = s.shadow.xy*float2(.5,-.5)+.5;
        float2 packed = shadow_map.sample(shadow_sampler, uv, level(0.f)).rg;
        float depth = dot(packed, float2(65280.,255.)/65535.);
        sunlit = step(s.shadow.z-.00035f-.001f*(1-diffuse),depth);
    }
    float3 light = float3(mix(diffuse*sunlit,1.f,s.sun.w));
    for (int i=0; i<int(lighting.count.x); ++i) {
        Lamp lamp = lighting.lamps[i];
        float3 offset = lamp.position_range.xyz - s.world;
        float distance = length(offset);
        float3 toward = offset / max(distance,1e-8f);
        float attenuation = saturate(1-distance/lamp.position_range.w);
        float cone = lamp.axis_outer.w < -1 ? 1 : smoothstep(lamp.axis_outer.w,lamp.inner.x,dot(-toward,lamp.axis_outer.xyz));
        light += lamp.color_power.rgb * (lamp.color_power.w * attenuation*attenuation * cone * saturate(dot(normal,toward)));
    }
    return float4(s.color.rgb * albedo.rgb * light, s.flags.x < 0 ? albedo.a * s.color.a : 1);
}
