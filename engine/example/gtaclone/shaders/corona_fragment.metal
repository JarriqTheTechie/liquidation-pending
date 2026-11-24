#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct corona_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct corona_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float3 in_var_TEXCOORD1 [[user(locn1), flat]];
};

fragment corona_fragment_out corona_fragment(corona_fragment_in in [[stage_in]])
{
    corona_fragment_out out = {};
    float _23 = dot(in.in_var_TEXCOORD0, in.in_var_TEXCOORD0);
    float _25 = fast::clamp(1.0 - _23, 0.0, 1.0);
    out.out_var_SV_Target0 = float4(in.in_var_TEXCOORD1 * ((_25 * _25) * ((0.180000007152557373046875 * _25) + (0.37999999523162841796875 * exp2((-26.0) * _23)))), 0.0);
    return out;
}

