#include <metal_stdlib>
using namespace metal;

struct Vertex {
    float3 position [[attribute(0)]];
    float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]];
    float3 normal [[attribute(3)]];
};

struct Surface {
    float4 position [[position]];
    float3 color;
    float2 uv;
};

struct ObjectData {
    float4x4 object_to_clip;
    float4 tint;
    float4 normal_x, normal_y, normal_z;
    float4 light;
};

vertex Surface vertex_main(Vertex input [[stage_in]], constant ObjectData& object [[buffer(0)]]) {
    float3 n = object.normal_x.xyz * input.normal.x + object.normal_y.xyz * input.normal.y + object.normal_z.xyz * input.normal.z;
    float diffuse = saturate(dot(n, normalize(object.light.xyz)) * rsqrt(max(dot(n, n), 1e-16f)));
    return {object.object_to_clip * float4(input.position, 1.0), input.color * object.tint.rgb * mix(diffuse, 1.0f, object.light.w), input.uv};
}

fragment float4 fragment_main(Surface input [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler image_sampler [[sampler(0)]]) {
    float4 pixel = image.sample(image_sampler, input.uv);
    if (pixel.a < 0.5) discard_fragment();
    return float4(input.color * pixel.rgb, 1.0);
}
