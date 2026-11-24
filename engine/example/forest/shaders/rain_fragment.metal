#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct rain_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct rain_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float in_var_TEXCOORD1 [[user(locn1)]];
};

fragment rain_fragment_out rain_fragment(rain_fragment_in in [[stage_in]])
{
    rain_fragment_out out = {};
    out.out_var_SV_Target0 = float4(0.709999978542327880859375, 0.7799999713897705078125, 0.810000002384185791015625, (in.in_var_TEXCOORD1 * (1.0 - abs((in.in_var_TEXCOORD0.y * 2.0) - 1.0))) * (1.0 - abs((in.in_var_TEXCOORD0.x * 2.0) - 1.0)));
    return out;
}

