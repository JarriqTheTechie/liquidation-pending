cbuffer ObjectData : register(b0, space1) {
    column_major float4x4 object_to_clip;
    float4 tint;
    float4 normal_x, normal_y, normal_z;
    float4 light;
};

struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 normal : TEXCOORD3;
};

struct Surface {
    float4 position : SV_Position;
    float3 color : TEXCOORD0;
    float2 uv : TEXCOORD1;
};

Surface vertex_main(Vertex input) {
    Surface output;
    output.position = mul(object_to_clip, float4(input.position, 1.0));
    float3 n = normal_x.xyz * input.normal.x + normal_y.xyz * input.normal.y + normal_z.xyz * input.normal.z;
    float diffuse = saturate(dot(n, normalize(light.xyz)) * rsqrt(max(dot(n, n), 1e-16)));
    output.color = input.color * tint.rgb * lerp(diffuse, 1.0, light.w);
    output.uv = input.uv;
    return output;
}

#ifdef __spirv__
#define COMBINED [[vk::combinedImageSampler]]
#else
#define COMBINED
#endif
COMBINED Texture2D<float4> image : register(t0, space2);
COMBINED SamplerState image_sampler : register(s0, space2);

float4 fragment_main(Surface input) : SV_Target0 {
    float4 pixel = image.Sample(image_sampler, input.uv);
    clip(pixel.a - 0.5);
    return float4(input.color * pixel.rgb, 1.0);
}
