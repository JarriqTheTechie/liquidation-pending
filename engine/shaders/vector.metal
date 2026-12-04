#include <metal_stdlib>
using namespace metal;
struct Vertex {
    float2 point [[attribute(0)]];
    float4 paint [[attribute(1)]];
    float4 row_x [[attribute(4)]];
    float4 row_y [[attribute(5)]];
    float4 source [[attribute(6)]];
    float4 tint [[attribute(7)]];
};
struct Surface { float4 position [[position]]; float4 color; float2 local; float2 light_point; };
struct Light { float4 center_radius; float4 color; };
struct Lighting { float4 ambient_count; Light lights[8]; float4 shadow_count; float4 shadow_edges[32]; };
float cross2(float2 a, float2 b) { return a.x * b.y - a.y * b.x; }
bool blocked(float2 source, float2 point, constant Lighting& lighting) {
    float2 ray = point - source;
    for (uint i = 0; i < uint(lighting.shadow_count.x); ++i) {
        float4 line = lighting.shadow_edges[i];
        float2 edge = line.zw - line.xy;
        float divisor = cross2(ray, edge);
        if (abs(divisor) < 0.00001) continue;
        float2 offset = line.xy - source;
        float t = cross2(offset, edge) / divisor;
        float u = cross2(offset, ray) / divisor;
        if (t > 0.0001 && t < 0.9999 && u >= 0 && u <= 1) return true;
    }
    return false;
}
float3 illumination(float2 point, constant Lighting& lighting) {
    float3 color = lighting.ambient_count.rgb;
    for (uint i = 0; i < uint(lighting.ambient_count.w); ++i) {
        constant Light& light = lighting.lights[i];
        float falloff = saturate(1 - distance(point, light.center_radius.xy) * light.center_radius.z);
        if (falloff > 0 && blocked(light.center_radius.xy, point, lighting)) continue;
        color += light.color.rgb * falloff * falloff;
    }
    return saturate(color);
}
vertex Surface vertex_main(Vertex input [[stage_in]],constant float4& camera [[buffer(0)]]) {
    float2 local=(input.point-input.source.xy)/(input.source.zw-input.source.xy);
    float3 p=float3(local,1);
    float2 world=float2(dot(input.row_x.xyz,p),dot(input.row_y.xyz,p));
    return {float4((world-camera.xy)*camera.zw+float2(-1,1),0,1),input.paint*input.tint,local,world-camera.xy};
}
fragment float4 fragment_main(Surface input [[stage_in]], constant Lighting& lighting [[buffer(0)]]) {
    if(any(input.local<0) || any(input.local>1)) discard_fragment();
    return float4(input.color.rgb * illumination(input.light_point, lighting), input.color.a);
}
