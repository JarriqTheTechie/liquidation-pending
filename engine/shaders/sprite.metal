#include <metal_stdlib>
using namespace metal;
struct Vertex {
    float2 uv [[attribute(2)]];
    float4 row_x [[attribute(4)]];
    float4 row_y [[attribute(5)]];
    float4 atlas [[attribute(6)]];
    float4 tint [[attribute(7)]];
};
struct Surface {
    float4 position [[position]];
    float4 color;
    float2 uv;
    float4 bounds [[flat]];
    float linear_filter [[flat]];
    float2 light_point;
};
struct Light { float4 center_radius; float4 color; };
struct Lighting { float4 ambient_count; Light lights[8]; };
float3 illumination(float2 point, constant Lighting& lighting) {
    float3 color = lighting.ambient_count.rgb;
    for (uint i = 0; i < uint(lighting.ambient_count.w); ++i) {
        constant Light& light = lighting.lights[i];
        float falloff = saturate(1 - distance(point, light.center_radius.xy) * light.center_radius.z);
        color += light.color.rgb * falloff * falloff;
    }
    return saturate(color);
}
vertex Surface vertex_main(Vertex input [[stage_in]], constant float4& camera [[buffer(0)]]) {
    float3 corner = float3(input.uv, 1);
    float2 world = float2(dot(input.row_x.xyz, corner), dot(input.row_y.xyz, corner));
    return {float4((world - camera.xy) * camera.zw + float2(-1, 1), 0, 1), input.tint,
            mix(input.atlas.xy, input.atlas.zw, input.uv),
            float4(min(input.atlas.xy, input.atlas.zw), max(input.atlas.xy, input.atlas.zw)), input.row_x.w,
            world - camera.xy};
}
fragment float4 fragment_main(Surface input [[stage_in]], texture2d<float> image [[texture(0)]],
                              sampler image_sampler [[sampler(0)]], constant Lighting& lighting [[buffer(0)]]) {
    float4 lit_tint = float4(input.color.rgb * illumination(input.light_point, lighting), input.color.a);
    if (input.linear_filter == 0)
        return image.sample(image_sampler, input.uv, level(0)) * lit_tint;
    float2 dimensions = float2(image.get_width(), image.get_height());
    float2 texel = 1.0 / dimensions;
    float2 uv = clamp(input.uv, input.bounds.xy + 0.5 * texel, input.bounds.zw - 0.5 * texel);
    float4 pixel = image.sample(image_sampler, uv, level(0));
    if (pixel.a > 0 && pixel.a < 1) {
        float2 pos = uv * dimensions - 0.5;
        float2 base = (floor(pos) + 0.5) * texel;
        float2 f = fract(pos);
        float4 a = image.sample(image_sampler, base, level(0));
        float4 b = image.sample(image_sampler, base + float2(texel.x, 0), level(0));
        float4 c = image.sample(image_sampler, base + float2(0, texel.y), level(0));
        float4 d = image.sample(image_sampler, base + texel, level(0));
        a.rgb *= a.a; b.rgb *= b.a; c.rgb *= c.a; d.rgb *= d.a;
        pixel = mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
        pixel.rgb /= max(pixel.a, 0.000001f);
    }
    return pixel * lit_tint;
}
