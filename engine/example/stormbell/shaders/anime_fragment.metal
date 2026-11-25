#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_Film
{
    float4 eye_quality;
};

struct anime_fragment_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct anime_fragment_in
{
    float2 in_var_TEXCOORD0 [[user(locn0)]];
    float4 in_var_TEXCOORD1 [[user(locn1)]];
    float3 in_var_TEXCOORD2 [[user(locn2)]];
    float3 in_var_TEXCOORD3 [[user(locn3)]];
    float3 in_var_TEXCOORD4 [[user(locn4)]];
    float4 in_var_TEXCOORD5 [[user(locn5)]];
    float2 in_var_TEXCOORD6 [[user(locn6)]];
};

fragment anime_fragment_out anime_fragment(anime_fragment_in in [[stage_in]], constant type_Film& Film [[buffer(1)]], texture2d<float> image [[texture(0)]], texture2d<float> shadow_map [[texture(1)]], sampler imageSmplr [[sampler(0)]], sampler shadow_mapSmplr [[sampler(1)]])
{
    anime_fragment_out out = {};
    float4 _110 = image.sample(imageSmplr, in.in_var_TEXCOORD0);
    float _114 = _110.w * in.in_var_TEXCOORD1.w;
    if (_114 < in.in_var_TEXCOORD6.x)
    {
        discard_fragment();
    }
    float3 _123 = fast::clamp(_110.xyz * in.in_var_TEXCOORD1.xyz, float3(0.0), float3(1.0));
    float3 _125 = fast::normalize(in.in_var_TEXCOORD3 + float3(0.0, 9.9999997473787516355514526367188e-06, 0.0));
    float3 _130 = fast::normalize(Film.eye_quality.xyz - in.in_var_TEXCOORD2);
    float3 _132 = fast::normalize(in.in_var_TEXCOORD5.xyz);
    float _133 = dot(_125, _132);
    bool _143;
    if (in.in_var_TEXCOORD6.y > 0.0)
    {
        _143 = all(abs(in.in_var_TEXCOORD4.xy) < float2(1.0));
    }
    else
    {
        _143 = false;
    }
    bool _149;
    if (_143)
    {
        _149 = in.in_var_TEXCOORD4.z > 0.0;
    }
    else
    {
        _149 = false;
    }
    bool _155;
    if (_149)
    {
        _155 = in.in_var_TEXCOORD4.z < 1.0;
    }
    else
    {
        _155 = false;
    }
    float _173;
    if (_155)
    {
        _173 = step(in.in_var_TEXCOORD4.z - (0.00069999997504055500030517578125 + (0.001599999959580600261688232421875 * (1.0 - fast::clamp(_133, 0.0, 1.0)))), dot(shadow_map.sample(shadow_mapSmplr, ((in.in_var_TEXCOORD4.xy * float2(0.5, -0.5)) + float2(0.5)), level(0.0)).xy, float2(0.996108949184417724609375, 0.00389105058275163173675537109375)));
    }
    else
    {
        _173 = 1.0;
    }
    float _174 = _123.x;
    float _175 = _123.z;
    float _176 = _174 - _175;
    float _178 = _123.y;
    float _182 = (smoothstep(0.0350000001490116119384765625, 0.1599999964237213134765625, _176) * smoothstep(0.38999998569488525390625, 0.699999988079071044921875, _178)) * smoothstep(0.519999980926513671875, 0.819999992847442626953125, _174);
    float _192 = precise::max(_174, precise::max(_178, _175));
    float _195 = dot(_125, fast::normalize(_132 + _130));
    float3 _228 = (((_123 * mix(mix(float3(0.579999983310699462890625, 0.62000000476837158203125, 0.7799999713897705078125), float3(0.86000001430511474609375, 0.699999988079071044921875, 0.7400000095367431640625), float3(_182)), float3(1.0499999523162841796875, 1.019999980926513671875, 0.980000019073486328125), float3(smoothstep(-0.1599999964237213134765625, -0.054999999701976776123046875, _133) * mix(0.23999999463558197021484375, 1.0, _173)))) + (float3(0.07999999821186065673828125, 0.08699999749660491943359375, 0.120999999344348907470703125) * ((smoothstep(0.829999983310699462890625, 0.8650000095367431640625, _195) * (1.0 - smoothstep(0.920000016689300537109375, 0.959999978542327880859375, _195))) * (1.0 - smoothstep(0.0900000035762786865234375, 0.2700000107288360595703125, _192))))) + (float3(0.2700000107288360595703125, 0.20999999344348907470703125, 0.10999999940395355224609375) * (smoothstep(0.9240000247955322265625, 0.94599997997283935546875, _195) * ((smoothstep(0.039999999105930328369140625, 0.180000007152557373046875, _176) * smoothstep(0.36000001430511474609375, 0.75, _192)) * (1.0 - _182))))) + (float3(0.115000002086162567138671875, 0.14000000059604644775390625, 0.189999997615814208984375) * ((smoothstep(0.64999997615814208984375, 0.910000026226043701171875, 1.0 - fast::clamp(abs(dot(_125, _130)), 0.0, 1.0)) * (0.3499999940395355224609375 + (0.64999997615814208984375 * fast::clamp(_125.y, 0.0, 1.0)))) * (1.0 - (0.800000011920928955078125 * _182))));
    out.out_var_SV_Target0 = float4(_228, (in.in_var_TEXCOORD6.x < 0.0) ? _114 : 1.0);
    return out;
}

