struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 normal : TEXCOORD3;
    float alpha : TEXCOORD4;
#ifdef SKINNED
    float4 joints : TEXCOORD5;
    float4 weights : TEXCOORD6;
#endif
};
struct Surface {
    float4 position : SV_Position;
    float2 uv : TEXCOORD0;
    float alpha : TEXCOORD1;
    float cutoff : TEXCOORD2;
};
cbuffer ObjectData : register(b0, space1) { float4x4 model; float4 mask;
#ifdef SKINNED
    float4x4 palette[64];
#endif
};
cbuffer LightView : register(b1, space1) { float4x4 light_view; };
Surface vertex_main(Vertex v) {
    Surface s;
    float4 p = float4(v.position, 1);
#ifdef SKINNED
    float4x4 skin = palette[int(v.joints.x)]*v.weights.x + palette[int(v.joints.y)]*v.weights.y
                  + palette[int(v.joints.z)]*v.weights.z + palette[int(v.joints.w)]*v.weights.w;
    p = mul(skin, p);
#endif
    s.position = mul(light_view, mul(model, p));
    s.uv = v.uv;
    s.alpha = v.alpha;
    s.cutoff = mask.x;
    return s;
}
#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState tex : register(s0, space2);
float4 fragment_main(Surface s) : SV_Target0 {
    if (image.Sample(tex, s.uv).a * s.alpha < s.cutoff) discard;
    float depth = round(saturate(s.position.z)*65535);
    float high = floor(depth/256);
    return float4(high/255, (depth-256*high)/255, 0, 1);
}
