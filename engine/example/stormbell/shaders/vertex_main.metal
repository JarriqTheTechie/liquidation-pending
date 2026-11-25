#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 clip_matrix;
    float4x4 model;
    float4x4 shadow_matrix;
    float4 tint;
    float4 nx;
    float4 ny;
    float4 nz;
    float4 sun;
    float4 settings;
    float4x4 palette[64];
};

struct vertex_main_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float4 out_var_TEXCOORD1 [[user(locn1)]];
    float3 out_var_TEXCOORD2 [[user(locn2)]];
    float3 out_var_TEXCOORD3 [[user(locn3)]];
    float3 out_var_TEXCOORD4 [[user(locn4)]];
    float4 out_var_TEXCOORD5 [[user(locn5)]];
    float2 out_var_TEXCOORD6 [[user(locn6)]];
    float4 gl_Position [[position]];
};

struct vertex_main_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
    float in_var_TEXCOORD4 [[attribute(4)]];
    float4 in_var_TEXCOORD5 [[attribute(5)]];
    float4 in_var_TEXCOORD6 [[attribute(6)]];
};

vertex vertex_main_out vertex_main(vertex_main_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]])
{
    vertex_main_out out = {};
    float4x4 _75 = ObjectData.palette[int(in.in_var_TEXCOORD5.x)] * in.in_var_TEXCOORD6.x;
    float4x4 _83 = ObjectData.palette[int(in.in_var_TEXCOORD5.y)] * in.in_var_TEXCOORD6.y;
    float4x4 _103 = ObjectData.palette[int(in.in_var_TEXCOORD5.z)] * in.in_var_TEXCOORD6.z;
    float4x4 _119 = ObjectData.palette[int(in.in_var_TEXCOORD5.w)] * in.in_var_TEXCOORD6.w;
    float4x4 _128 = float4x4(((float4(_75[0][0], _75[1][0], _75[2][0], _75[3][0]) + float4(_83[0][0], _83[1][0], _83[2][0], _83[3][0])) + float4(_103[0][0], _103[1][0], _103[2][0], _103[3][0])) + float4(_119[0][0], _119[1][0], _119[2][0], _119[3][0]), ((float4(_75[0][1], _75[1][1], _75[2][1], _75[3][1]) + float4(_83[0][1], _83[1][1], _83[2][1], _83[3][1])) + float4(_103[0][1], _103[1][1], _103[2][1], _103[3][1])) + float4(_119[0][1], _119[1][1], _119[2][1], _119[3][1]), ((float4(_75[0][2], _75[1][2], _75[2][2], _75[3][2]) + float4(_83[0][2], _83[1][2], _83[2][2], _83[3][2])) + float4(_103[0][2], _103[1][2], _103[2][2], _103[3][2])) + float4(_119[0][2], _119[1][2], _119[2][2], _119[3][2]), ((float4(_75[0][3], _75[1][3], _75[2][3], _75[3][3]) + float4(_83[0][3], _83[1][3], _83[2][3], _83[3][3])) + float4(_103[0][3], _103[1][3], _103[2][3], _103[3][3])) + float4(_119[0][3], _119[1][3], _119[2][3], _119[3][3]));
    float4 _129 = float4(in.in_var_TEXCOORD0, 1.0) * _128;
    float _153;
    if (ObjectData.tint.w < 0.0)
    {
        _153 = ObjectData.settings.y;
    }
    else
    {
        _153 = 1.0;
    }
    float3 _163 = (float4(1.0, 0.0, 0.0, 0.0) * _128).xyz;
    float3 _165 = (float4(0.0, 1.0, 0.0, 0.0) * _128).xyz;
    float3 _167 = (float4(0.0, 0.0, 1.0, 0.0) * _128).xyz;
    float3 _168 = cross(_165, _167);
    float3 _183 = (((_168 * in.in_var_TEXCOORD3.x) + (cross(_167, _163) * in.in_var_TEXCOORD3.y)) + (cross(_163, _165) * in.in_var_TEXCOORD3.z)) * float(int(sign(dot(_163, _168))));
    out.gl_Position = ObjectData.clip_matrix * _129;
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = float4(in.in_var_TEXCOORD1 * ObjectData.tint.xyz, in.in_var_TEXCOORD4 * _153);
    out.out_var_TEXCOORD2 = (ObjectData.model * _129).xyz;
    out.out_var_TEXCOORD3 = ((ObjectData.nx.xyz * _183.x) + (ObjectData.ny.xyz * _183.y)) + (ObjectData.nz.xyz * _183.z);
    out.out_var_TEXCOORD4 = (ObjectData.shadow_matrix * _129).xyz;
    out.out_var_TEXCOORD5 = ObjectData.sun;
    out.out_var_TEXCOORD6 = float2(ObjectData.tint.w, ObjectData.settings.x);
    return out;
}

