#include <metal_stdlib>
using namespace metal;

struct Vertex {
    float3 position [[attribute(0)]];
    float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]];
};
struct ScreenData { float4x4 to_clip; float4 tint; };
struct Surface { float4 position [[position]]; float4 color; float2 uv; };
vertex Surface vertex_main(Vertex input [[stage_in]], constant ScreenData& u [[buffer(0)]]) {
    return {u.to_clip * float4(input.position, 1), float4(input.color, 1) * u.tint, input.uv};
}
fragment float4 fragment_main(Surface input [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler s [[sampler(0)]]) {
    return image.sample(s, input.uv) * input.color;
}
