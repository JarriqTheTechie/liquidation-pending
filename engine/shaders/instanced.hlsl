cbuffer ObjectData : register(b0, space1) {
    column_major float4x4 view_projection;
    float4 light;
};

struct Vertex {
    float3 position : TEXCOORD0;
    float3 color : TEXCOORD1;
    float2 uv : TEXCOORD2;
    float3 normal : TEXCOORD3;
    float4 axis_x : TEXCOORD4;
    float4 axis_y : TEXCOORD5;
    float4 axis_z : TEXCOORD6;
    float4 origin : TEXCOORD7;
    float4 tint : TEXCOORD8;
};

struct Surface {
    float4 position : SV_Position;
    float3 color : TEXCOORD0;
    float2 uv : TEXCOORD1;
};

Surface vertex_main(Vertex input) {
    Surface output;
    float3 x = input.axis_x.xyz, y = input.axis_y.xyz, z = input.axis_z.xyz;
    float3 world = x*input.position.x + y*input.position.y + z*input.position.z + input.origin.xyz;
    output.position = mul(view_projection, float4(world, 1.0));
    float3 n = (cross(y,z)*input.normal.x + cross(z,x)*input.normal.y + cross(x,y)*input.normal.z)
             * sign(dot(x,cross(y,z)));
    float diffuse = saturate(dot(n, normalize(light.xyz)) * rsqrt(max(dot(n, n), 1e-16)));
    output.color = input.color * input.tint.rgb * lerp(diffuse, 1.0, light.w);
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
