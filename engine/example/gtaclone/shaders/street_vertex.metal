#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 world;
    float4 normal_x;
    float4 normal_y;
    float4 normal_z;
    float4 tint_kind;
};

struct type_ViewData
{
    float4x4 projection_view;
    float4 eye;
};

struct street_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float3 out_var_TEXCOORD1 [[user(locn1)]];
    float3 out_var_TEXCOORD2 [[user(locn2)]];
    float3 out_var_TEXCOORD3 [[user(locn3)]];
    float3 out_var_TEXCOORD4 [[user(locn4)]];
    float out_var_TEXCOORD5 [[user(locn5)]];
    float4 gl_Position [[position]];
};

struct street_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex street_vertex_out street_vertex(street_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_ViewData& ViewData [[buffer(1)]])
{
    street_vertex_out out = {};
    float4 _53 = ObjectData.world * float4(in.in_var_TEXCOORD0, 1.0);
    float3 _54 = _53.xyz;
    out.gl_Position = ViewData.projection_view * float4(_53.xyz, 1.0);
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = in.in_var_TEXCOORD1 * ObjectData.tint_kind.xyz;
    out.out_var_TEXCOORD2 = ((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z);
    out.out_var_TEXCOORD3 = _54;
    out.out_var_TEXCOORD4 = ViewData.eye.xyz - _54;
    out.out_var_TEXCOORD5 = ObjectData.tint_kind.w;
    return out;
}

