#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct pigment_depth_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct pigment_depth_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float in_var_TEXCOORD1 [[user(locn1)]];
    float in_var_TEXCOORD2 [[user(locn2)]];
};

fragment pigment_depth_out pigment_depth(pigment_depth_in in [[stage_in]], texture2d<float> image [[texture(0)]], sampler imageSmplr [[sampler(0)]], float4 gl_FragCoord [[position]])
{
    pigment_depth_out out = {};
    if ((image.sample(imageSmplr, in.in_var_TEXCOORD0).w * in.in_var_TEXCOORD1) < in.in_var_TEXCOORD2)
    {
        discard_fragment();
    }
    float _45 = rint(fast::clamp(gl_FragCoord.z, 0.0, 1.0) * 65535.0);
    float _47 = floor(_45 * 0.00390625);
    out.out_var_SV_Target0 = float4(_47 * 0.0039215688593685626983642578125, (_45 - (256.0 * _47)) * 0.0039215688593685626983642578125, 0.0, 1.0);
    return out;
}

