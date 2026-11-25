#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 model;
    float4 mask;
};

struct type_LightView
{
    float4x4 light_view;
};

struct wind_shadow_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float out_var_TEXCOORD1 [[user(locn1)]];
    float out_var_TEXCOORD2 [[user(locn2)]];
    float4 gl_Position [[position]];
};

struct wind_shadow_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float in_var_TEXCOORD4 [[attribute(4)]];
};

vertex wind_shadow_out wind_shadow(wind_shadow_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_LightView& LightView [[buffer(1)]])
{
    wind_shadow_out out = {};
    float4 _85 = ObjectData.model * float4(0.0, 0.0, 0.0, 1.0);
    float3 _193;
    do
    {
        if (ObjectData.mask.y < 0.5)
        {
            _193 = float3(0.0);
            break;
        }
        int2 _97 = int2(floor(in.in_var_TEXCOORD2 * 4.0));
        int _101 = _97.x + (4 * _97.y);
        float _108 = ((ObjectData.mask.z * 1.480000019073486328125) + (_85.z * 0.2700000107288360595703125)) + (_85.x * 0.430000007152557373046875);
        float _123 = sin((_108 + (in.in_var_TEXCOORD0.x * 1.2000000476837158203125)) + (in.in_var_TEXCOORD0.z * 0.7599999904632568359375)) + (0.3300000131130218505859375 * sin((_108 * 1.83000004291534423828125) - (in.in_var_TEXCOORD0.x * 0.670000016689300537109375)));
        bool _128;
        if (ObjectData.mask.y < 1.5)
        {
            _128 = _101 == 13;
        }
        else
        {
            _128 = false;
        }
        if (_128)
        {
            float _140 = fast::clamp((2.86999988555908203125 - in.in_var_TEXCOORD0.y) * 3.3333332538604736328125, 0.0, 1.0);
            _193 = float3((0.0170000009238719940185546875 * _140) * _123, (0.034000001847743988037109375 * sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.z - 0.1599999964237213134765625) * 0.320512831211090087890625, 0.0, 1.0))) * _123, (0.056000001728534698486328125 * _140) * _123);
            break;
        }
        bool _152;
        if (ObjectData.mask.y < 2.5)
        {
            _152 = ObjectData.mask.y > 1.5;
        }
        else
        {
            _152 = false;
        }
        bool _156;
        if (_152)
        {
            _156 = _101 == 13;
        }
        else
        {
            _156 = false;
        }
        if (_156)
        {
            float _163 = sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.x + 7.69999980926513671875) * 0.099009893834590911865234375, 0.0, 1.0));
            _193 = float3(0.0, (0.071000002324581146240234375 * _163) * _123, (0.0320000015199184417724609375 * _163) * _123);
            break;
        }
        bool _177;
        if (ObjectData.mask.y > 2.5)
        {
            bool _176;
            if (_101 != 8)
            {
                _176 = _101 == 10;
            }
            else
            {
                _176 = true;
            }
            _177 = _176;
        }
        else
        {
            _177 = false;
        }
        if (_177)
        {
            float _185 = powr(fast::clamp((2.5099999904632568359375 - in.in_var_TEXCOORD0.y) * 0.65789473056793212890625, 0.0, 1.0), 1.60000002384185791015625);
            _193 = float3((0.02300000004470348358154296875 * _185) * _123, (0.006000000052154064178466796875 * _185) * _123, (0.085000000894069671630859375 * _185) * _123);
            break;
        }
        _193 = float3(0.0);
        break;
    } while(false);
    out.gl_Position = LightView.light_view * (ObjectData.model * float4(in.in_var_TEXCOORD0 + _193, 1.0));
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = in.in_var_TEXCOORD4;
    out.out_var_TEXCOORD2 = ObjectData.mask.x;
    return out;
}

