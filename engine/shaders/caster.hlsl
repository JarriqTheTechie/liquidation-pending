cbuffer ObjectData : register(b0, space1) { column_major float4x4 model; };
cbuffer LightView : register(b1, space1) { column_major float4x4 light_view; };

struct Vertex {
    float3 position : TEXCOORD0; float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2; float3 normal : TEXCOORD3;
};
struct Surface { float4 position : SV_Position; float2 uv : TEXCOORD0; };

Surface vertex_main(Vertex v) {
    Surface s;
    s.position = mul(light_view, mul(model, float4(v.position, 1)));
    s.uv = v.uv;
    return s;
}

#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState image_sampler : register(s0, space2);

float4 fragment_main(Surface s) : SV_Target0 {
    clip(image.Sample(image_sampler, s.uv).a - .5);
    float d = round(saturate(s.position.z) * 65535.);
    float high = floor(d / 256.);
    return float4(high / 255., (d - high * 256.) / 255., 0, 1);
}
