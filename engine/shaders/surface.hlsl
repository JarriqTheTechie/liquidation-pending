struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 normal : TEXCOORD3;
    float alpha : TEXCOORD4;
#ifdef SKINNED
    float4 joints : TEXCOORD5;
    float4 weights : TEXCOORD6;
#endif
};
struct Surface {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float4 color : TEXCOORD1;
    float3 world : TEXCOORD2;
    float3 normal : TEXCOORD3;
    float3 shadow : TEXCOORD4;
    float4 sun : TEXCOORD5;
    float2 flags : TEXCOORD6;
};
cbuffer ObjectData : register(b0, space1) { float4x4 clip_matrix, model, shadow_matrix; float4 tint, nx, ny, nz, sun, settings;
#ifdef SKINNED
    float4x4 palette[64];
#endif
};
Surface vertex_main(Vertex v) {
    Surface s;
    float4 p = float4(v.position, 1);
#ifdef SKINNED
    float4x4 skin = palette[int(v.joints.x)]*v.weights.x + palette[int(v.joints.y)]*v.weights.y
                  + palette[int(v.joints.z)]*v.weights.z + palette[int(v.joints.w)]*v.weights.w;
    p = mul(skin, p);
#endif
    s.position = mul(clip_matrix, p);
    s.world = mul(model, p).xyz;
    s.shadow = mul(shadow_matrix, p).xyz;
    s.color = float4(v.color * tint.rgb, v.alpha * (tint.w < 0 ? settings.y : 1));
    s.flags = float2(tint.w, settings.x);
    float3 n = v.normal;
#ifdef SKINNED
    float3 x = mul(skin,float4(1,0,0,0)).xyz, y = mul(skin,float4(0,1,0,0)).xyz, z = mul(skin,float4(0,0,1,0)).xyz;
    n = (cross(y,z)*n.x + cross(z,x)*n.y + cross(x,y)*n.z) * sign(dot(x,cross(y,z)));
#endif
    s.normal = nx.xyz*n.x + ny.xyz*n.y + nz.xyz*n.z;
    s.uv = v.uv;
    s.sun = sun;
    return s;
}
#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState tex : register(s0, space2);
struct Lamp { float4 position_range, color_power, axis_outer, inner; };
COMBINED Texture2D<float4> shadow_map : register(t1, space2);
COMBINED SamplerState shadow_sampler : register(s1, space2);
cbuffer Lights : register(b0, space3) { float4 count; Lamp lamps[8]; };
float4 fragment_main(Surface s) : SV_Target0 {
    float4 albedo = image.Sample(tex, s.uv);
    if (albedo.a * s.color.a < s.flags.x) discard;
    float3 normal = s.normal * rsqrt(max(dot(s.normal,s.normal), 1e-16f));
    float diffuse = saturate(dot(normal,normalize(s.sun.xyz)));
    float sunlit = 1;
    if (s.flags.y > 0 && all(abs(s.shadow.xy)<1) && s.shadow.z>0 && s.shadow.z<1) {
        float2 uv = s.shadow.xy*float2(.5,-.5)+.5;
        float2 packed = shadow_map.SampleLevel(shadow_sampler, uv, 0).rg;
        float depth = dot(packed, float2(65280.,255.)/65535.);
        sunlit = step(s.shadow.z-.00035f-.001f*(1-diffuse),depth);
    }
    float3 light = float3(lerp(diffuse*sunlit,1.f,s.sun.w).xxx);
    for (int i=0; i<int(count.x); ++i) {
        Lamp lamp = lamps[i];
        float3 offset = lamp.position_range.xyz - s.world;
        float distance = length(offset);
        float3 toward = offset / max(distance,1e-8f);
        float attenuation = saturate(1-distance/lamp.position_range.w);
        float cone = lamp.axis_outer.w < -1 ? 1 : smoothstep(lamp.axis_outer.w,lamp.inner.x,dot(-toward,lamp.axis_outer.xyz));
        light += lamp.color_power.rgb * (lamp.color_power.w * attenuation*attenuation * cone * saturate(dot(normal,toward)));
    }
    return float4(s.color.rgb * albedo.rgb * light, s.flags.x < 0 ? albedo.a * s.color.a : 1);
}
