#include <metal_stdlib>
using namespace metal;
struct Vertex { float3 position [[attribute(0)]]; float2 uv [[attribute(2)]]; };
struct Surface { float4 position [[position]]; float2 uv; };
vertex Surface vertex_main(Vertex v [[stage_in]], constant float4x4& model [[buffer(0)]],
                           constant float4x4& light_view [[buffer(1)]]) {
    return {light_view * model * float4(v.position, 1), v.uv};
}
fragment float4 fragment_main(Surface s [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler image_sampler [[sampler(0)]]) {
    if (image.sample(image_sampler, s.uv).a < .5f) discard_fragment();
    float d = round(saturate(s.position.z) * 65535.f);
    float high = floor(d / 256.f);
    return float4(high / 255.f, (d - high * 256.f) / 255.f, 0, 1);
}
