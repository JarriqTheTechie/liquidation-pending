#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct bank_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct bank_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float3 in_var_TEXCOORD1 [[user(locn1)]];
    float in_var_TEXCOORD2 [[user(locn2)]];
    float in_var_TEXCOORD3 [[user(locn3)]];
};

fragment bank_fragment_out bank_fragment(bank_fragment_in in [[stage_in]], texture2d<float> albedo [[texture(0)]], sampler albedoSmplr [[sampler(0)]])
{
    bank_fragment_out out = {};
    float4 _60;
    do
    {
        if ((in.in_var_TEXCOORD2 + 0.0350000001490116119384765625) < 0.0)
        {
            discard_fragment();
        }
        if (in.in_var_TEXCOORD3 >= 0.0)
        {
            _60 = float4(in.in_var_TEXCOORD1 * in.in_var_TEXCOORD3, in.in_var_TEXCOORD3);
            break;
        }
        float4 _48 = albedo.sample(albedoSmplr, in.in_var_TEXCOORD0);
        if ((_48.w - 0.4900000095367431640625) < 0.0)
        {
            discard_fragment();
        }
        _60 = float4(in.in_var_TEXCOORD1 * _48.xyz, 1.0);
        break;
    } while(false);
    out.out_var_SV_Target0 = _60;
    return out;
}

