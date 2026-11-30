cbuffer CameraData : register(b0, space1) { float4 camera; };
#include "lighting2d.hlsl"
#ifdef __spirv__
#define LOCATION(n) [[vk::location(n)]]
#else
#define LOCATION(n)
#endif
struct Vertex {
    LOCATION(0) float2 coord : TEXCOORD0;
    LOCATION(1) float4 paint : TEXCOORD1;
    LOCATION(4) float4 row_x : TEXCOORD4;
    LOCATION(5) float4 row_y : TEXCOORD5;
    LOCATION(6) float4 source : TEXCOORD6;
    LOCATION(7) float4 tint : TEXCOORD7;
};
struct Surface {
    float4 position : SV_Position;
    float4 color : TEXCOORD0;
    float2 local : TEXCOORD1;
    float2 light_point : TEXCOORD2;
};
Surface vertex_main(Vertex input) {
    Surface output;
    output.local = (input.coord-input.source.xy)/(input.source.zw-input.source.xy);
    float3 p = float3(output.local,1);
    float2 world = float2(dot(input.row_x.xyz,p),dot(input.row_y.xyz,p));
    output.position=float4((world-camera.xy)*camera.zw + float2(-1,1),0,1);
    output.light_point=world-camera.xy;
    output.color=input.paint*input.tint;
    return output;
}
float4 fragment_main(Surface input) : SV_Target0 {
    clip(min(input.local,1-input.local));
    return float4(input.color.rgb * illumination(input.light_point), input.color.a);
}
