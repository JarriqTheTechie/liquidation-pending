#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_FrameData
{
    float4x4 view_projection;
    float4x4 light_projection;
    float4 eye_ambient;
    float4 sun_texel;
    float4 conditions;
    float4 weather_place;
    float4 floor_phase;
    float4 haze_domain;
    float4x4 bank_projection;
    float4 bank_plane;
    float4 camera_light;
};

struct rain_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float out_var_TEXCOORD1 [[user(locn1)]];
    float4 gl_Position [[position]];
};

struct rain_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
};

vertex rain_vertex_out rain_vertex(rain_vertex_in in [[stage_in]], constant type_FrameData& FrameData [[buffer(1)]])
{
    rain_vertex_out out = {};
    float3 _89 = (fract((((in.in_var_TEXCOORD0 + (float3(0.875, -8.0, 0.375) * FrameData.weather_place.w)) - (FrameData.eye_ambient.xyz + float3(FrameData.weather_place.y, 0.0, FrameData.weather_place.z))) * float3(0.03125, 0.0625, 0.03125)) + float3(0.5)) - float3(0.5)) * float3(32.0, 16.0, 32.0);
    float _90 = length(_89);
    float3 _110 = (FrameData.eye_ambient.xyz + _89) + (float3(-0.10999999940395355224609375, 1.0, -0.046999998390674591064453125) * (in.in_var_TEXCOORD2.y * (0.17000000178813934326171875 + (0.20999999344348907470703125 * in.in_var_TEXCOORD1.y))));
    float2 _118 = _110.xz + (FrameData.floor_phase.zw * (((in.in_var_TEXCOORD2.x * 2.0) - 1.0) * (precise::max(0.006000000052154064178466796875, _90 * 0.00046000001020729541778564453125) * (0.800000011920928955078125 + (0.4000000059604644775390625 * in.in_var_TEXCOORD1.x)))));
    float4 _125 = FrameData.view_projection * float4(_118.x, _110.y, _118.y, 1.0);
    _125.z = _125.z * 0.99500000476837158203125;
    out.gl_Position = _125;
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = (((0.23999999463558197021484375 + (0.20000000298023223876953125 * in.in_var_TEXCOORD1.z)) * (1.0 - smoothstep(10.0, 15.5, length(_89.xz)))) * (1.0 - smoothstep(6.0, 7.900000095367431640625, abs(_89.y)))) * smoothstep(0.4199999868869781494140625, 1.2999999523162841796875, _90);
    return out;
}

