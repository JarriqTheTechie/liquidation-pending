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
};

struct cutout_vertex_out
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

struct cutout_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
    float in_var_TEXCOORD4 [[attribute(4)]];
};

vertex cutout_vertex_out cutout_vertex(cutout_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]])
{
    cutout_vertex_out out = {};
    float4 _55 = float4(in.in_var_TEXCOORD0, 1.0);
    float _79;
    if (ObjectData.tint.w < 0.0)
    {
        _79 = ObjectData.settings.y;
    }
    else
    {
        _79 = 1.0;
    }
    out.gl_Position = ObjectData.clip_matrix * _55;
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = float4(in.in_var_TEXCOORD1 * ObjectData.tint.xyz, in.in_var_TEXCOORD4 * _79);
    out.out_var_TEXCOORD2 = (ObjectData.model * _55).xyz;
    out.out_var_TEXCOORD3 = ((ObjectData.nx.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.ny.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.nz.xyz * in.in_var_TEXCOORD3.z);
    out.out_var_TEXCOORD4 = (ObjectData.shadow_matrix * _55).xyz;
    out.out_var_TEXCOORD5 = ObjectData.sun;
    out.out_var_TEXCOORD6 = float2(ObjectData.tint.w, ObjectData.settings.x);
    return out;
}

