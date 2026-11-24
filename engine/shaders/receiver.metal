#include <metal_stdlib>
using namespace metal;
struct Vertex {
    float3 position [[attribute(0)]]; float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]]; float3 normal [[attribute(3)]];
};
struct ObjectData {
    float4x4 object_to_clip;
    float4 tint, normal_x, normal_y, normal_z, light;
    float4x4 object_to_light;
};
struct Surface {
    float4 position [[position]]; float2 uv; float3 color, shadow_position; float2 lighting;
};
vertex Surface vertex_main(Vertex v [[stage_in]], constant ObjectData& o [[buffer(0)]]) {
    float4 p = float4(v.position, 1);
    float3 n = o.normal_x.xyz*v.normal.x + o.normal_y.xyz*v.normal.y + o.normal_z.xyz*v.normal.z;
    float diffuse = saturate(dot(n, normalize(o.light.xyz)) * rsqrt(max(dot(n,n),1e-16f)));
    return {o.object_to_clip*p, v.uv, v.color*o.tint.rgb, (o.object_to_light*p).xyz, float2(diffuse,o.light.w)};
}
fragment float4 fragment_main(Surface s [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler image_sampler [[sampler(0)]], texture2d<float> shadows [[texture(1)]],
                              sampler shadow_sampler [[sampler(1)]]) {
    float4 pixel = image.sample(image_sampler, s.uv);
    if (pixel.a < .5f) discard_fragment();
    float3 sc = s.shadow_position;
    float sun = 1;
    if (all(abs(sc.xy) < 1.f) && sc.z > 0 && sc.z < 1) {
        float2 packed = shadows.sample(shadow_sampler, sc.xy*float2(.5f,-.5f)+.5f, level(0.f)).rg;
        float depth = dot(packed,float2(65280.f,255.f)/65535.f);
        sun = step(sc.z - .00035f - .001f*(1.f-s.lighting.x), depth);
    }
    return float4(pixel.rgb*s.color*mix(s.lighting.x*sun,1.f,s.lighting.y),1);
}
