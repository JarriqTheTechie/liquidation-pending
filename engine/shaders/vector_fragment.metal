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

constant bool _52 = {};

struct fragment_main_out
{
    float4 out_var_SV_Target0 [[color(0)]];
};

struct fragment_main_in
{
    float4 in_var_TEXCOORD0 [[user(locn0)]];
    float2 in_var_TEXCOORD1 [[user(locn1)]];
    float2 in_var_TEXCOORD2 [[user(locn2)]];
};

fragment fragment_main_out fragment_main(fragment_main_in in [[stage_in]], constant type_Lighting2DData& Lighting2DData [[buffer(0)]])
{
    fragment_main_out out = {};
    if (any(precise::min(in.in_var_TEXCOORD1, float2(1.0) - in.in_var_TEXCOORD1) < float2(0.0)))
    {
        discard_fragment();
    }
    float3 _71;
    _71 = Lighting2DData.ambient_count.xyz;
    bool _69;
    float3 _72;
    bool _68;
    for (uint _73 = 0u; _73 < uint(Lighting2DData.ambient_count.w); _68 = _69, _71 = _72, _73++)
    {
        float _89 = fast::clamp(1.0 - (distance(in.in_var_TEXCOORD2, Lighting2DData.lights[_73].center_radius.xy) * Lighting2DData.lights[_73].center_radius.z), 0.0, 1.0);
        bool _152;
        if (_89 > 0.0)
        {
            bool _151;
            do
            {
                float2 _95 = in.in_var_TEXCOORD2 - Lighting2DData.lights[_73].center_radius.xy;
                bool _148;
                bool _149;
                uint _97 = 0u;
                for (;;)
                {
                    if (_97 < uint(Lighting2DData.shadow_count.x))
                    {
                        float2 _110 = Lighting2DData.shadow_edges[_97].zw - Lighting2DData.shadow_edges[_97].xy;
                        float _111 = _95.x;
                        float _112 = _110.y;
                        float _114 = _95.y;
                        float _115 = _110.x;
                        float _117 = (_111 * _112) - (_114 * _115);
                        if (abs(_117) < 9.9999997473787516355514526367188e-06)
                        {
                            uint _98 = _97 + 1u;
                            _97 = _98;
                            continue;
                        }
                        float2 _122 = Lighting2DData.shadow_edges[_97].xy - Lighting2DData.lights[_73].center_radius.xy;
                        float _123 = _122.x;
                        float _125 = _122.y;
                        float _128 = ((_123 * _112) - (_125 * _115)) / _117;
                        float _132 = ((_123 * _114) - (_125 * _111)) / _117;
                        bool _137;
                        if (_128 > 9.9999997473787516355514526367188e-05)
                        {
                            _137 = _128 < 0.99989998340606689453125;
                        }
                        else
                        {
                            _137 = false;
                        }
                        bool _141;
                        if (_137)
                        {
                            _141 = _132 >= 0.0;
                        }
                        else
                        {
                            _141 = false;
                        }
                        bool _145;
                        if (_141)
                        {
                            _145 = _132 <= 1.0;
                        }
                        else
                        {
                            _145 = false;
                        }
                        if (_145)
                        {
                            _148 = true;
                            _149 = true;
                            break;
                        }
                        uint _98 = _97 + 1u;
                        _97 = _98;
                        continue;
                    }
                    else
                    {
                        _148 = _68;
                        _149 = false;
                        break;
                    }
                }
                if (_149)
                {
                    _151 = _148;
                    break;
                }
                _151 = false;
                break;
            } while(false);
            _69 = _151;
            _152 = _151;
        }
        else
        {
            _69 = _68;
            _152 = false;
        }
        if (_152)
        {
            _72 = _71;
            continue;
        }
        _72 = _71 + (((Lighting2DData.lights[_73].color.xyz * _89) * _89) * 1.0);
    }
    float3 _166;
    _166 = _71;
    bool _164;
    float3 _167;
    bool _163;
    for (uint _168 = 0u; _168 < uint(Lighting2DData.directional_count.x); _163 = _164, _166 = _167, _168++)
    {
        uint _176 = _168 * 2u;
        do
        {
            float2 _186 = (in.in_var_TEXCOORD2 + (fast::normalize(Lighting2DData.directional_lights[_176].xyz).xy * 100000.0)) - in.in_var_TEXCOORD2;
            bool _239;
            bool _240;
            uint _188 = 0u;
            for (;;)
            {
                if (_188 < uint(Lighting2DData.shadow_count.x))
                {
                    float2 _201 = Lighting2DData.shadow_edges[_188].zw - Lighting2DData.shadow_edges[_188].xy;
                    float _202 = _186.x;
                    float _203 = _201.y;
                    float _205 = _186.y;
                    float _206 = _201.x;
                    float _208 = (_202 * _203) - (_205 * _206);
                    if (abs(_208) < 9.9999997473787516355514526367188e-06)
                    {
                        uint _189 = _188 + 1u;
                        _188 = _189;
                        continue;
                    }
                    float2 _213 = Lighting2DData.shadow_edges[_188].xy - in.in_var_TEXCOORD2;
                    float _214 = _213.x;
                    float _216 = _213.y;
                    float _219 = ((_214 * _203) - (_216 * _206)) / _208;
                    float _223 = ((_214 * _205) - (_216 * _202)) / _208;
                    bool _228;
                    if (_219 > 9.9999997473787516355514526367188e-05)
                    {
                        _228 = _219 < 0.99989998340606689453125;
                    }
                    else
                    {
                        _228 = false;
                    }
                    bool _232;
                    if (_228)
                    {
                        _232 = _223 >= 0.0;
                    }
                    else
                    {
                        _232 = false;
                    }
                    bool _236;
                    if (_232)
                    {
                        _236 = _223 <= 1.0;
                    }
                    else
                    {
                        _236 = false;
                    }
                    if (_236)
                    {
                        _239 = true;
                        _240 = true;
                        break;
                    }
                    uint _189 = _188 + 1u;
                    _188 = _189;
                    continue;
                }
                else
                {
                    _239 = _163;
                    _240 = false;
                    break;
                }
            }
            if (_240)
            {
                _164 = _239;
                break;
            }
            _164 = false;
            break;
        } while(false);
        if (_164)
        {
            _167 = _166;
            continue;
        }
        _167 = _166 + (Lighting2DData.directional_lights[_176 + 1u].xyz * 1.0);
    }
    out.out_var_SV_Target0 = float4(in.in_var_TEXCOORD0.xyz * fast::clamp(_166, float3(0.0), float3(1.0)), in.in_var_TEXCOORD0.w);
    return out;
}

