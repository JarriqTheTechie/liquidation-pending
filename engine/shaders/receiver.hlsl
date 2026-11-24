cbuffer ObjectData : register(b0, space1) {
    column_major float4x4 object_to_clip;
    float4 tint;
    float4 normal_x, normal_y, normal_z;
    float4 light;
    column_major float4x4 object_to_light;
};
struct Vertex {
    float3 position : TEXCOORD0; float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2; float3 normal : TEXCOORD3;
};
struct Surface {
    float4 position : SV_Position; float2 uv : TEXCOORD0; float3 color : TEXCOORD1;
    float3 shadow_position : TEXCOORD2; float2 lighting : TEXCOORD3;
};
Surface vertex_main(Vertex v) {
    Surface s;
    float4 p = float4(v.position, 1);
    float3 n = normal_x.xyz * v.normal.x + normal_y.xyz * v.normal.y + normal_z.xyz * v.normal.z;
    s.position = mul(object_to_clip, p);
    s.shadow_position = mul(object_to_light, p).xyz;
    s.color = v.color * tint.rgb;
    s.uv = v.uv;
    s.lighting = float2(saturate(dot(n, normalize(light.xyz)) * rsqrt(max(dot(n,n),1e-16))), light.w);
    return s;
}
#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState image_sampler : register(s0, space2);
COMBINED Texture2D<float4> shadow_map : register(t1, space2);
COMBINED SamplerState shadow_sampler : register(s1, space2);

float4 fragment_main(Surface s) : SV_Target0 {
    float4 albedo = image.Sample(image_sampler, s.uv);
    clip(albedo.a - .5);
    float3 sc = s.shadow_position;
    float sun = 1;
    if (all(abs(sc.xy) < 1) && sc.z > 0 && sc.z < 1) {
        float2 uv = sc.xy * float2(.5, -.5) + .5;
        float2 packed = shadow_map.SampleLevel(shadow_sampler, uv, 0).rg;
        float depth = dot(packed, float2(65280.,255.) / 65535.);
        float bias = .00035 + .001 * (1. - s.lighting.x);
        sun = step(sc.z - bias, depth);
    }
    return float4(albedo.rgb * s.color * lerp(s.lighting.x * sun, 1., s.lighting.y), 1);
}
