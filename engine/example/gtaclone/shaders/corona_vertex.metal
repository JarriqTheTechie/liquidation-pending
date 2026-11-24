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

struct corona_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float3 out_var_TEXCOORD1 [[user(locn1)]];
    float4 gl_Position [[position]];
};

struct corona_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex corona_vertex_out corona_vertex(corona_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_ViewData& ViewData [[buffer(1)]])
{
    corona_vertex_out out = {};
    float4 _64 = ObjectData.world * float4(in.in_var_TEXCOORD0 - float3(in.in_var_TEXCOORD2.x, in.in_var_TEXCOORD2.y, in.in_var_TEXCOORD2.x), 1.0);
    float3 _69 = ViewData.eye.xyz - _64.xyz;
    float3 _90 = fast::normalize(((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z));
    float _92 = dot(_90, fast::normalize(_69));
    float _100;
    if (_90.y < (-0.5))
    {
        _100 = smoothstep(-0.119999997317790985107421875, 0.14000000059604644775390625, _92);
    }
    else
    {
        _100 = smoothstep(0.02999999932944774627685546875, 0.519999980926513671875, _92);
    }
    float4 _111 = ViewData.projection_view * float4(_64.xyz, 1.0);
    float2 _123 = _111.xy + (float2(length(float4(ViewData.projection_view[0][0u], ViewData.projection_view[1][0u], ViewData.projection_view[2][0u], ViewData.projection_view[3][0u]).xyz), length(float4(ViewData.projection_view[0][1u], ViewData.projection_view[1][1u], ViewData.projection_view[2][1u], ViewData.projection_view[3][1u]).xyz)) * in.in_var_TEXCOORD2);
    out.gl_Position = float4(_123.x, _123.y, _111.z, _111.w);
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2 / float2(abs(in.in_var_TEXCOORD2.x));
    out.out_var_TEXCOORD1 = in.in_var_TEXCOORD1 * (_100 * (1.0 - smoothstep(65.0, 130.0, length(_69))));
    return out;
}

