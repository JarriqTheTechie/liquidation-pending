cbuffer CameraData : register(b0, space1) {
    float4 camera; // Top-left world position and world-to-clip scale.
};
#include "lighting2d.hlsl"
#ifdef __spirv__
#define LOCATION(n) [[vk::location(n)]]
#else
#define LOCATION(n)
#endif
struct Vertex {
    LOCATION(0) float3 mesh_position : TEXCOORD0;
    LOCATION(2) float2 uv : TEXCOORD2;
    LOCATION(4) float4 row_x : TEXCOORD4;
    LOCATION(5) float4 row_y : TEXCOORD5;
    LOCATION(6) float4 atlas : TEXCOORD6;
    LOCATION(7) float4 tint : TEXCOORD7;
};
struct Surface {
    float4 position : SV_Position;
    float4 color : TEXCOORD0;
    float2 uv : TEXCOORD1;
    nointerpolation float4 bounds : TEXCOORD2;
    nointerpolation float linear_filter : TEXCOORD3;
    float2 light_point : TEXCOORD4;
};
Surface vertex_main(Vertex input) {
    float3 corner = float3(input.row_y.w != 0 ? input.mesh_position.xy : input.uv, 1);
    float2 world = float2(dot(input.row_x.xyz, corner), dot(input.row_y.xyz, corner));
    Surface output;
    output.position = float4((world - camera.xy) * camera.zw + float2(-1, 1), 0, 1);
    output.light_point = world - camera.xy;
    output.uv = lerp(input.atlas.xy, input.atlas.zw, input.uv);
    output.bounds = float4(min(input.atlas.xy, input.atlas.zw), max(input.atlas.xy, input.atlas.zw));
    output.linear_filter = input.row_x.w;
    output.color = input.tint;
    return output;
}
#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState image_sampler : register(s0, space2);
COMBINED Texture2D<float4> normal_image : register(t1, space2);
COMBINED SamplerState normal_sampler : register(s1, space2);
float4 premultiplied_sample(float2 center_uv) {
    float4 pixel = image.SampleLevel(image_sampler, center_uv, 0);
    return float4(pixel.rgb * pixel.a, pixel.a);
}
float4 fragment_main(Surface input) : SV_Target0 {
    float4 mapped = normal_image.SampleLevel(normal_sampler, input.uv, 0);
    float3 normal = mapped.rgb * 2.0 - 1.0;
    float2 du = ddx(input.uv), dv = ddy(input.uv), dx = ddx(input.light_point), dy = ddy(input.light_point);
    float determinant = du.x*dv.y - du.y*dv.x;
    if (abs(determinant) > 1e-12) {
        float2 tangent = normalize((dx*dv.y - dy*du.y)/determinant);
        float2 bitangent = normalize((dy*du.x - dx*dv.x)/determinant);
        normal.xy = tangent*normal.x + bitangent*normal.y;
    }
    normal *= rsqrt(max(dot(normal,normal),1e-12));
    float4 lit_tint = float4(input.color.rgb * illumination_normal(input.light_point, normal, mapped.a), input.color.a);
    if (input.linear_filter == 0)
        return image.SampleLevel(image_sampler, input.uv, 0) * lit_tint;
    uint w, h;
    image.GetDimensions(w, h);
    float2 texel = 1.0 / float2(w, h);
    // Clamp the filter footprint to the authored frame. Preserve its full pixel-to-world mapping.
    float2 uv = clamp(input.uv, input.bounds.xy + 0.5 * texel, input.bounds.zw - 0.5 * texel);
    float4 pixel = image.SampleLevel(image_sampler, uv, 0);
    if (pixel.a > 0 && pixel.a < 1) {
        // PNGs contain straight alpha. Interpolate premultiplied colours to keep transparent
        // texels from introducing black fringes, then return straight alpha for scene blending.
        float2 pos = uv * float2(w, h) - 0.5;
        float2 base = (floor(pos) + 0.5) * texel;
        float2 f = frac(pos);
        float4 top = lerp(premultiplied_sample(base), premultiplied_sample(base + float2(texel.x, 0)), f.x);
        float4 bottom = lerp(premultiplied_sample(base + float2(0, texel.y)), premultiplied_sample(base + texel), f.x);
        pixel = lerp(top, bottom, f.y);
        pixel.rgb /= max(pixel.a, 0.000001);
    }
    return pixel * lit_tint;
}
