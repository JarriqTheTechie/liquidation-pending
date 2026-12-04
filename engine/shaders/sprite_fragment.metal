#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct PointLight2D
{
    float4 center_radius;
    float4 color;
};

struct type_Lighting2DData
{
    float4 ambient_count;
    PointLight2D lights[8];
    float4 shadow_count;
    float4 shadow_edges[32];
    float4 directional_count;
    float4 directional_lights[8];
};

constant bool _63 = {};

struct fragment_main_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct fragment_main_in
{
    float4 in_var_TEXCOORD0 [[user(locn0)]];
    float2 in_var_TEXCOORD1 [[user(locn1)]];
    float4 in_var_TEXCOORD2 [[user(locn2), flat]];
    float in_var_TEXCOORD3 [[user(locn3), flat]];
    float2 in_var_TEXCOORD4 [[user(locn4)]];
};

fragment fragment_main_out fragment_main(fragment_main_in in [[stage_in]], constant type_Lighting2DData& Lighting2DData [[buffer(0)]], texture2d<float> image [[texture(0)]], texture2d<float> normal_image [[texture(1)]], sampler imageSmplr [[sampler(0)]], sampler normal_imageSmplr [[sampler(1)]])
{
    fragment_main_out out = {};
    float4 _419;
    do
    {
        float4 _74 = normal_image.sample(normal_imageSmplr, in.in_var_TEXCOORD1, level(0.0));
        float3 _77 = (_74.xyz * 2.0) - float3(1.0);
        float2 _78 = dfdx(in.in_var_TEXCOORD1);
        float2 _79 = dfdy(in.in_var_TEXCOORD1);
        float2 _80 = dfdx(in.in_var_TEXCOORD4);
        float2 _81 = dfdy(in.in_var_TEXCOORD4);
        float _82 = _78.x;
        float _83 = _79.y;
        float _85 = _78.y;
        float _86 = _79.x;
        float _88 = (_82 * _83) - (_85 * _86);
        float3 _110;
        if (abs(_88) > 9.9999999600419720025001879548654e-13)
        {
            float2 _96 = float2(_88);
            float2 _108 = (fast::normalize(((_80 * _83) - (_81 * _85)) / _96) * _77.x) + (fast::normalize(((_81 * _82) - (_80 * _86)) / _96) * _77.y);
            _110 = float3(_108.x, _108.y, _77.z);
        }
        else
        {
            _110 = _77;
        }
        float3 _114 = _110 * rsqrt(precise::max(dot(_110, _110), 9.9999999600419720025001879548654e-13));
        float _116 = _74.w;
        float3 _124;
        _124 = Lighting2DData.ambient_count.xyz;
        bool _122;
        float3 _125;
        bool _121;
        for (uint _126 = 0u; _126 < uint(Lighting2DData.ambient_count.w); _121 = _122, _124 = _125, _126++)
        {
            float _142 = fast::clamp(1.0 - (distance(in.in_var_TEXCOORD4, Lighting2DData.lights[_126].center_radius.xy) * Lighting2DData.lights[_126].center_radius.z), 0.0, 1.0);
            bool _205;
            if (_142 > 0.0)
            {
                bool _204;
                do
                {
                    float2 _148 = in.in_var_TEXCOORD4 - Lighting2DData.lights[_126].center_radius.xy;
                    bool _201;
                    bool _202;
                    uint _150 = 0u;
                    for (;;)
                    {
                        if (_150 < uint(Lighting2DData.shadow_count.x))
                        {
                            float2 _163 = Lighting2DData.shadow_edges[_150].zw - Lighting2DData.shadow_edges[_150].xy;
                            float _164 = _148.x;
                            float _165 = _163.y;
                            float _167 = _148.y;
                            float _168 = _163.x;
                            float _170 = (_164 * _165) - (_167 * _168);
                            if (abs(_170) < 9.9999997473787516355514526367188e-06)
                            {
                                uint _151 = _150 + 1u;
                                _150 = _151;
                                continue;
                            }
                            float2 _175 = Lighting2DData.shadow_edges[_150].xy - Lighting2DData.lights[_126].center_radius.xy;
                            float _176 = _175.x;
                            float _178 = _175.y;
                            float _181 = ((_176 * _165) - (_178 * _168)) / _170;
                            float _185 = ((_176 * _167) - (_178 * _164)) / _170;
                            bool _190;
                            if (_181 > 9.9999997473787516355514526367188e-05)
                            {
                                _190 = _181 < 0.99989998340606689453125;
                            }
                            else
                            {
                                _190 = false;
                            }
                            bool _194;
                            if (_190)
                            {
                                _194 = _185 >= 0.0;
                            }
                            else
                            {
                                _194 = false;
                            }
                            bool _198;
                            if (_194)
                            {
                                _198 = _185 <= 1.0;
                            }
                            else
                            {
                                _198 = false;
                            }
                            if (_198)
                            {
                                _201 = true;
                                _202 = true;
                                break;
                            }
                            uint _151 = _150 + 1u;
                            _150 = _151;
                            continue;
                        }
                        else
                        {
                            _201 = _121;
                            _202 = false;
                            break;
                        }
                    }
                    if (_202)
                    {
                        _204 = _201;
                        break;
                    }
                    _204 = false;
                    break;
                } while(false);
                _122 = _204;
                _205 = _204;
            }
            else
            {
                _122 = _121;
                _205 = false;
            }
            if (_205)
            {
                _125 = _124;
                continue;
            }
            _125 = _124 + (((Lighting2DData.lights[_126].color.xyz * _142) * _142) * mix(1.0, fast::clamp(dot(_114, fast::normalize(float3(Lighting2DData.lights[_126].center_radius.xy - in.in_var_TEXCOORD4, Lighting2DData.lights[_126].center_radius.w))), 0.0, 1.0), _116));
        }
        float3 _229;
        _229 = _124;
        bool _227;
        float3 _230;
        bool _226;
        for (uint _231 = 0u; _231 < uint(Lighting2DData.directional_count.x); _226 = _227, _229 = _230, _231++)
        {
            uint _239 = _231 * 2u;
            float3 _243 = fast::normalize(Lighting2DData.directional_lights[_239].xyz);
            do
            {
                float2 _249 = (in.in_var_TEXCOORD4 + (_243.xy * 100000.0)) - in.in_var_TEXCOORD4;
                bool _302;
                bool _303;
                uint _251 = 0u;
                for (;;)
                {
                    if (_251 < uint(Lighting2DData.shadow_count.x))
                    {
                        float2 _264 = Lighting2DData.shadow_edges[_251].zw - Lighting2DData.shadow_edges[_251].xy;
                        float _265 = _249.x;
                        float _266 = _264.y;
                        float _268 = _249.y;
                        float _269 = _264.x;
                        float _271 = (_265 * _266) - (_268 * _269);
                        if (abs(_271) < 9.9999997473787516355514526367188e-06)
                        {
                            uint _252 = _251 + 1u;
                            _251 = _252;
                            continue;
                        }
                        float2 _276 = Lighting2DData.shadow_edges[_251].xy - in.in_var_TEXCOORD4;
                        float _277 = _276.x;
                        float _279 = _276.y;
                        float _282 = ((_277 * _266) - (_279 * _269)) / _271;
                        float _286 = ((_277 * _268) - (_279 * _265)) / _271;
                        bool _291;
                        if (_282 > 9.9999997473787516355514526367188e-05)
                        {
                            _291 = _282 < 0.99989998340606689453125;
                        }
                        else
                        {
                            _291 = false;
                        }
                        bool _295;
                        if (_291)
                        {
                            _295 = _286 >= 0.0;
                        }
                        else
                        {
                            _295 = false;
                        }
                        bool _299;
                        if (_295)
                        {
                            _299 = _286 <= 1.0;
                        }
                        else
                        {
                            _299 = false;
                        }
                        if (_299)
                        {
                            _302 = true;
                            _303 = true;
                            break;
                        }
                        uint _252 = _251 + 1u;
                        _251 = _252;
                        continue;
                    }
                    else
                    {
                        _302 = _226;
                        _303 = false;
                        break;
                    }
                }
                if (_303)
                {
                    _227 = _302;
                    break;
                }
                _227 = false;
                break;
            } while(false);
            if (_227)
            {
                _230 = _229;
                continue;
            }
            _230 = _229 + (Lighting2DData.directional_lights[_239 + 1u].xyz * mix(1.0, fast::clamp(dot(_114, _243), 0.0, 1.0), _116));
        }
        float4 _323 = float4(in.in_var_TEXCOORD0.xyz * fast::clamp(_229, float3(0.0), float3(1.0)), in.in_var_TEXCOORD0.w);
        if (in.in_var_TEXCOORD3 == 0.0)
        {
            _419 = image.sample(imageSmplr, in.in_var_TEXCOORD1, level(0.0)) * _323;
            break;
        }
        uint2 _332 = uint2(image.get_width(), image.get_height());
        float2 _337 = float2(float(_332.x), float(_332.y));
        float2 _338 = float2(1.0) / _337;
        float2 _340 = _338 * 0.5;
        float2 _344 = fast::clamp(in.in_var_TEXCOORD1, in.in_var_TEXCOORD2.xy + _340, in.in_var_TEXCOORD2.zw - _340);
        float4 _346 = image.sample(imageSmplr, _344, level(0.0));
        float _347 = _346.w;
        bool _352;
        if (_347 > 0.0)
        {
            _352 = _347 < 1.0;
        }
        else
        {
            _352 = false;
        }
        float4 _417;
        if (_352)
        {
            float2 _356 = (_344 * _337) - float2(0.5);
            float2 _359 = (floor(_356) + float2(0.5)) * _338;
            float2 _360 = fract(_356);
            float4 _362 = image.sample(imageSmplr, _359, level(0.0));
            float _364 = _362.w;
            float4 _374 = image.sample(imageSmplr, (_359 + float2(_338.x, 0.0)), level(0.0));
            float _376 = _374.w;
            float4 _383 = float4(_360.x);
            float4 _389 = image.sample(imageSmplr, (_359 + float2(0.0, _338.y)), level(0.0));
            float _391 = _389.w;
            float4 _399 = image.sample(imageSmplr, (_359 + _338), level(0.0));
            float _401 = _399.w;
            float4 _410 = mix(mix(float4(_362.xyz * _364, _364), float4(_374.xyz * _376, _376), _383), mix(float4(_389.xyz * _391, _391), float4(_399.xyz * _401, _401), _383), float4(_360.y));
            float3 _415 = _410.xyz / float3(precise::max(_410.w, 9.9999999747524270787835121154785e-07));
            _417 = float4(_415.x, _415.y, _415.z, _410.w);
        }
        else
        {
            _417 = _346;
        }
        _419 = _417 * _323;
        break;
    } while(false);
    out.out_var_SV_Target0 = _419;
    return out;
}

