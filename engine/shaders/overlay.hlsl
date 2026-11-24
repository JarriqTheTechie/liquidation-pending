cbuffer ScreenData : register(b0, space1) {
    column_major float4x4 to_clip;
    float4 tint;
};

struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
};
struct Surface {
    float4 position : SV_Position;
    float4 color : TEXCOORD0;
    float2 uv : TEXCOORD1;
};
Surface vertex_main(Vertex input) {
    Surface outp;
    outp.position = mul(to_clip, float4(input.position, 1));
    outp.color = float4(input.color, 1) * tint;
    outp.uv = input.uv;
    return outp;
}
#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState image_sampler : register(s0, space2);
float4 fragment_main(Surface input) : SV_Target0 {
    return image.Sample(image_sampler, input.uv) * input.color;
}
