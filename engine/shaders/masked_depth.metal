#include <metal_stdlib>
using namespace metal;
struct Vertex {
    float3 position [[attribute(0)]];
    float3 color [[attribute(1)]];
    float2 uv [[attribute(2)]];
    float3 normal [[attribute(3)]];
    float alpha [[attribute(4)]];
#ifdef SKINNED
    float4 joints [[attribute(5)]];
    float4 weights [[attribute(6)]];
#endif
};
struct Surface {
    float4 position [[position]];
    float2 uv;
    float alpha;
    float cutoff;
};
struct ObjectData { float4x4 model; float4 mask;
#ifdef SKINNED
    float4x4 palette[64];
#endif
};
vertex Surface vertex_main(Vertex v [[stage_in]], constant ObjectData& o [[buffer(0)]], constant float4x4& light_view [[buffer(1)]]) {
    Surface s;
    float4 p = float4(v.position, 1);
#ifdef SKINNED
    float4x4 skin = o.palette[int(v.joints.x)]*v.weights.x + o.palette[int(v.joints.y)]*v.weights.y
                  + o.palette[int(v.joints.z)]*v.weights.z + o.palette[int(v.joints.w)]*v.weights.w;
    p = skin * p;
#endif
    s.position = (light_view * (o.model * p));
    s.uv = v.uv;
    s.alpha = v.alpha;
    s.cutoff = o.mask.x;
    return s;
}
fragment float4 fragment_main(Surface s [[stage_in]], texture2d<float> image [[texture(0)]], sampler tex [[sampler(0)]]) {
    if (image.sample(tex, s.uv).a * s.alpha < s.cutoff) discard_fragment();
    float depth = round(saturate(s.position.z)*65535);
    float high = floor(depth/256);
    return float4(high/255, (depth-256*high)/255, 0, 1);
}
