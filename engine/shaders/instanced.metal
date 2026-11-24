#include <metal_stdlib>
using namespace metal;

struct Vertex {
    float3 position [[attribute(0)]];
    float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]];
    float3 normal [[attribute(3)]];
    float4 axis_x [[attribute(4)]];
    float4 axis_y [[attribute(5)]];
    float4 axis_z [[attribute(6)]];
    float4 origin [[attribute(7)]];
    float4 tint [[attribute(8)]];
};

struct Surface {
    float4 position [[position]];
    float3 color;
    float2 uv;
};

struct ObjectData {
    float4x4 view_projection;
    float4 light;
};

vertex Surface vertex_main(Vertex input [[stage_in]], constant ObjectData& object [[buffer(0)]]) {
    float3 x = input.axis_x.xyz, y = input.axis_y.xyz, z = input.axis_z.xyz;
    float3 world = x*input.position.x + y*input.position.y + z*input.position.z + input.origin.xyz;
    float3 n = (cross(y,z)*input.normal.x + cross(z,x)*input.normal.y + cross(x,y)*input.normal.z)
             * sign(dot(x,cross(y,z)));
    float diffuse = saturate(dot(n, normalize(object.light.xyz)) * rsqrt(max(dot(n, n), 1e-16f)));
    return {object.view_projection * float4(world, 1.0), input.color * input.tint.rgb * mix(diffuse, 1.0f, object.light.w), input.uv};
}

fragment float4 fragment_main(Surface input [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler image_sampler [[sampler(0)]]) {
    float4 pixel = image.sample(image_sampler, input.uv);
    if (pixel.a < 0.5) discard_fragment();
    return float4(input.color * pixel.rgb, 1.0);
}
