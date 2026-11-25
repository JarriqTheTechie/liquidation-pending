#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct ink_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct ink_fragment_in
{
    float in_var_TEXCOORD0 [[user(locn0)]];
};

fragment ink_fragment_out ink_fragment(ink_fragment_in in [[stage_in]])
{
    ink_fragment_out out = {};
    if (in.in_var_TEXCOORD0 > 0.23000000417232513427734375)
    {
        discard_fragment();
    }
    out.out_var_SV_Target0 = float4(0.075999997556209564208984375, 0.078000001609325408935546875, 0.112999998033046722412109375, 1.0);
    return out;
}

