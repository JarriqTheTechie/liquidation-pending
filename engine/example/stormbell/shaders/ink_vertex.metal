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

struct type_Ink
{
    float4x4 view_projection;
    float4 pixel_width;
    float4 ink_eye;
};

struct ink_vertex_out
{
    float out_var_TEXCOORD0 [[user(locn0)]];
    float4 gl_Position [[position]];
};

struct ink_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
    float4 in_var_TEXCOORD5 [[attribute(5)]];
    float4 in_var_TEXCOORD6 [[attribute(6)]];
};

vertex ink_vertex_out ink_vertex(ink_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_Ink& Ink [[buffer(1)]])
{
    ink_vertex_out out = {};
    float4x4 _65 = ObjectData.palette[int(in.in_var_TEXCOORD5.x)] * in.in_var_TEXCOORD6.x;
    float4x4 _73 = ObjectData.palette[int(in.in_var_TEXCOORD5.y)] * in.in_var_TEXCOORD6.y;
    float4x4 _93 = ObjectData.palette[int(in.in_var_TEXCOORD5.z)] * in.in_var_TEXCOORD6.z;
    float4x4 _109 = ObjectData.palette[int(in.in_var_TEXCOORD5.w)] * in.in_var_TEXCOORD6.w;
    float4x4 _118 = float4x4(((float4(_65[0][0], _65[1][0], _65[2][0], _65[3][0]) + float4(_73[0][0], _73[1][0], _73[2][0], _73[3][0])) + float4(_93[0][0], _93[1][0], _93[2][0], _93[3][0])) + float4(_109[0][0], _109[1][0], _109[2][0], _109[3][0]), ((float4(_65[0][1], _65[1][1], _65[2][1], _65[3][1]) + float4(_73[0][1], _73[1][1], _73[2][1], _73[3][1])) + float4(_93[0][1], _93[1][1], _93[2][1], _93[3][1])) + float4(_109[0][1], _109[1][1], _109[2][1], _109[3][1]), ((float4(_65[0][2], _65[1][2], _65[2][2], _65[3][2]) + float4(_73[0][2], _73[1][2], _73[2][2], _73[3][2])) + float4(_93[0][2], _93[1][2], _93[2][2], _93[3][2])) + float4(_109[0][2], _109[1][2], _109[2][2], _109[3][2]), ((float4(_65[0][3], _65[1][3], _65[2][3], _65[3][3]) + float4(_73[0][3], _73[1][3], _73[2][3], _73[3][3])) + float4(_93[0][3], _93[1][3], _93[2][3], _93[3][3])) + float4(_109[0][3], _109[1][3], _109[2][3], _109[3][3]));
    float4 _119 = float4(in.in_var_TEXCOORD0, 1.0) * _118;
    float4 _122 = ObjectData.clip_matrix * _119;
    float3 _128 = (float4(1.0, 0.0, 0.0, 0.0) * _118).xyz;
    float3 _130 = (float4(0.0, 1.0, 0.0, 0.0) * _118).xyz;
    float3 _132 = (float4(0.0, 0.0, 1.0, 0.0) * _118).xyz;
    float3 _133 = cross(_130, _132);
    float3 _148 = (((_133 * in.in_var_TEXCOORD3.x) + (cross(_132, _128) * in.in_var_TEXCOORD3.y)) + (cross(_128, _130) * in.in_var_TEXCOORD3.z)) * float(int(sign(dot(_128, _133))));
    float3 _169 = fast::normalize((((ObjectData.nx.xyz * _148.x) + (ObjectData.ny.xyz * _148.y)) + (ObjectData.nz.xyz * _148.z)) + float3(9.9999999747524270787835121154785e-07));
    float2 _179 = (Ink.view_projection * float4(_169, 0.0)).xy * Ink.pixel_width.zw;
    float _186 = _122.w;
    float2 _189 = _122.xy + (((_179 * rsqrt(precise::max(9.9999997473787516355514526367188e-05, dot(_179, _179)))) * Ink.pixel_width.xy) * _186);
    float4 _190 = float4(_189.x, _189.y, _122.z, _122.w);
    _190.z = _122.z + (0.010999999940395355224609375 / precise::max(0.1500000059604644775390625, _186));
    out.gl_Position = _190;
    out.out_var_TEXCOORD0 = dot(_169, fast::normalize(Ink.ink_eye.xyz - (ObjectData.model * _119).xyz));
    return out;
}

