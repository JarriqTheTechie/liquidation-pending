#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_CameraData
{
    float4 camera;
};

struct vertex_main_out
{
    float4 out_var_TEXCOORD0 [[user(locn0)]];
    float2 out_var_TEXCOORD1 [[user(locn1)]];
    float4 out_var_TEXCOORD2 [[user(locn2)]];
    float out_var_TEXCOORD3 [[user(locn3)]];
    float2 out_var_TEXCOORD4 [[user(locn4)]];
    float4 gl_Position [[position]];
};

struct vertex_main_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float4 in_var_TEXCOORD4 [[attribute(4)]];
    float4 in_var_TEXCOORD5 [[attribute(5)]];
    float4 in_var_TEXCOORD6 [[attribute(6)]];
    float4 in_var_TEXCOORD7 [[attribute(7)]];
};

vertex vertex_main_out vertex_main(vertex_main_in in [[stage_in]], constant type_CameraData& CameraData [[buffer(0)]])
{
    vertex_main_out out = {};
    float2 _54;
    if (in.in_var_TEXCOORD5.w != 0.0)
    {
        _54 = in.in_var_TEXCOORD0.xy;
    }
    else
    {
        _54 = in.in_var_TEXCOORD2;
    }
    float3 _57 = float3(_54, 1.0);
    float2 _66 = float2(dot(in.in_var_TEXCOORD4.xyz, _57), dot(in.in_var_TEXCOORD5.xyz, _57)) - CameraData.camera.xy;
    out.gl_Position = float4((_66 * CameraData.camera.zw) + float2(-1.0, 1.0), 0.0, 1.0);
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD7;
    out.out_var_TEXCOORD1 = mix(in.in_var_TEXCOORD6.xy, in.in_var_TEXCOORD6.zw, in.in_var_TEXCOORD2);
    out.out_var_TEXCOORD2 = float4(precise::min(in.in_var_TEXCOORD6.xy, in.in_var_TEXCOORD6.zw), precise::max(in.in_var_TEXCOORD6.xy, in.in_var_TEXCOORD6.zw));
    out.out_var_TEXCOORD3 = in.in_var_TEXCOORD4.w;
    out.out_var_TEXCOORD4 = _66;
    return out;
}

