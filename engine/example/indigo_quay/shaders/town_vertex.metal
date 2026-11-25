#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 clip_matrix;
    float4 tint;
    float4 nx;
    float4 ny;
    float4 nz;
    float4 sun;
    float4x4 object_to_shadow;
};

struct type_Placement
{
    float4x4 placement;
};

struct type_Wind
{
    float4 breeze;
};

struct town_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float4 out_var_TEXCOORD1 [[user(locn1)]];
    float3 out_var_TEXCOORD2 [[user(locn2)]];
    float3 out_var_TEXCOORD3 [[user(locn3)]];
    float3 out_var_TEXCOORD4 [[user(locn4)]];
    float4 out_var_TEXCOORD5 [[user(locn5)]];
    float2 out_var_TEXCOORD6 [[user(locn6)]];
    float4 gl_Position [[position]];
};

struct town_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex town_vertex_out town_vertex(town_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_Placement& Placement [[buffer(1)]], constant type_Wind& Wind [[buffer(2)]])
{
    town_vertex_out out = {};
    float4 _100 = Placement.placement * float4(0.0, 0.0, 0.0, 1.0);
    float3 _204;
    do
    {
        if (Wind.breeze.x < 0.5)
        {
            _204 = float3(0.0);
            break;
        }
        int2 _112 = int2(floor(in.in_var_TEXCOORD2 * 4.0));
        int _116 = _112.x + (4 * _112.y);
        float _123 = ((Wind.breeze.y * 1.480000019073486328125) + (_100.z * 0.2700000107288360595703125)) + (_100.x * 0.430000007152557373046875);
        float _136 = sin((_123 + (in.in_var_TEXCOORD0.x * 1.2000000476837158203125)) + (in.in_var_TEXCOORD0.z * 0.7599999904632568359375)) + (0.3300000131130218505859375 * sin((_123 * 1.83000004291534423828125) - (in.in_var_TEXCOORD0.x * 0.670000016689300537109375)));
        bool _141;
        if (Wind.breeze.x < 1.5)
        {
            _141 = _116 == 13;
        }
        else
        {
            _141 = false;
        }
        if (_141)
        {
            float _152 = fast::clamp((2.86999988555908203125 - in.in_var_TEXCOORD0.y) * 3.3333332538604736328125, 0.0, 1.0);
            _204 = float3((0.0170000009238719940185546875 * _152) * _136, (0.034000001847743988037109375 * sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.z - 0.1599999964237213134765625) * 0.320512831211090087890625, 0.0, 1.0))) * _136, (0.056000001728534698486328125 * _152) * _136);
            break;
        }
        bool _164;
        if (Wind.breeze.x < 2.5)
        {
            _164 = Wind.breeze.x > 1.5;
        }
        else
        {
            _164 = false;
        }
        bool _168;
        if (_164)
        {
            _168 = _116 == 13;
        }
        else
        {
            _168 = false;
        }
        if (_168)
        {
            float _175 = sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.x + 7.69999980926513671875) * 0.099009893834590911865234375, 0.0, 1.0));
            _204 = float3(0.0, (0.071000002324581146240234375 * _175) * _136, (0.0320000015199184417724609375 * _175) * _136);
            break;
        }
        bool _189;
        if (Wind.breeze.x > 2.5)
        {
            bool _188;
            if (_116 != 8)
            {
                _188 = _116 == 10;
            }
            else
            {
                _188 = true;
            }
            _189 = _188;
        }
        else
        {
            _189 = false;
        }
        if (_189)
        {
            float _196 = powr(fast::clamp((2.5099999904632568359375 - in.in_var_TEXCOORD0.y) * 0.65789473056793212890625, 0.0, 1.0), 1.60000002384185791015625);
            _204 = float3((0.02300000004470348358154296875 * _196) * _136, (0.006000000052154064178466796875 * _196) * _136, (0.085000000894069671630859375 * _196) * _136);
            break;
        }
        _204 = float3(0.0);
        break;
    } while(false);
    float4 _209 = float4(in.in_var_TEXCOORD0 + _204, 1.0);
    out.gl_Position = ObjectData.clip_matrix * _209;
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = float4(in.in_var_TEXCOORD1 * ObjectData.tint.xyz, 1.0);
    out.out_var_TEXCOORD2 = (Placement.placement * _209).xyz;
    out.out_var_TEXCOORD3 = ((ObjectData.nx.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.ny.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.nz.xyz * in.in_var_TEXCOORD3.z);
    out.out_var_TEXCOORD4 = (ObjectData.object_to_shadow * _209).xyz;
    out.out_var_TEXCOORD5 = ObjectData.sun;
    out.out_var_TEXCOORD6 = float2(0.5, 1.0);
    return out;
}

