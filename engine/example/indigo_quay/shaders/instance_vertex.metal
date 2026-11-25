#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 clip_matrix;
    float4 sun;
};

struct type_Placement
{
    float4x4 placement;
};

struct type_Wind
{
    float4 breeze;
};

struct instance_vertex_out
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

struct instance_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
    float4 in_var_TEXCOORD4 [[attribute(4)]];
    float4 in_var_TEXCOORD5 [[attribute(5)]];
    float4 in_var_TEXCOORD6 [[attribute(6)]];
    float4 in_var_TEXCOORD7 [[attribute(7)]];
    float4 in_var_TEXCOORD8 [[attribute(8)]];
};

vertex instance_vertex_out instance_vertex(instance_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_Placement& Placement [[buffer(1)]], constant type_Wind& Wind [[buffer(2)]])
{
    instance_vertex_out out = {};
    float3 _211;
    do
    {
        if (Wind.breeze.x < 0.5)
        {
            _211 = float3(0.0);
            break;
        }
        int2 _119 = int2(floor(in.in_var_TEXCOORD2 * 4.0));
        int _123 = _119.x + (4 * _119.y);
        float _130 = ((Wind.breeze.y * 1.480000019073486328125) + (in.in_var_TEXCOORD7.z * 0.2700000107288360595703125)) + (in.in_var_TEXCOORD7.x * 0.430000007152557373046875);
        float _143 = sin((_130 + (in.in_var_TEXCOORD0.x * 1.2000000476837158203125)) + (in.in_var_TEXCOORD0.z * 0.7599999904632568359375)) + (0.3300000131130218505859375 * sin((_130 * 1.83000004291534423828125) - (in.in_var_TEXCOORD0.x * 0.670000016689300537109375)));
        bool _148;
        if (Wind.breeze.x < 1.5)
        {
            _148 = _123 == 13;
        }
        else
        {
            _148 = false;
        }
        if (_148)
        {
            float _159 = fast::clamp((2.86999988555908203125 - in.in_var_TEXCOORD0.y) * 3.3333332538604736328125, 0.0, 1.0);
            _211 = float3((0.0170000009238719940185546875 * _159) * _143, (0.034000001847743988037109375 * sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.z - 0.1599999964237213134765625) * 0.320512831211090087890625, 0.0, 1.0))) * _143, (0.056000001728534698486328125 * _159) * _143);
            break;
        }
        bool _171;
        if (Wind.breeze.x < 2.5)
        {
            _171 = Wind.breeze.x > 1.5;
        }
        else
        {
            _171 = false;
        }
        bool _175;
        if (_171)
        {
            _175 = _123 == 13;
        }
        else
        {
            _175 = false;
        }
        if (_175)
        {
            float _182 = sin(3.1415927410125732421875 * fast::clamp((in.in_var_TEXCOORD0.x + 7.69999980926513671875) * 0.099009893834590911865234375, 0.0, 1.0));
            _211 = float3(0.0, (0.071000002324581146240234375 * _182) * _143, (0.0320000015199184417724609375 * _182) * _143);
            break;
        }
        bool _196;
        if (Wind.breeze.x > 2.5)
        {
            bool _195;
            if (_123 != 8)
            {
                _195 = _123 == 10;
            }
            else
            {
                _195 = true;
            }
            _196 = _195;
        }
        else
        {
            _196 = false;
        }
        if (_196)
        {
            float _203 = powr(fast::clamp((2.5099999904632568359375 - in.in_var_TEXCOORD0.y) * 0.65789473056793212890625, 0.0, 1.0), 1.60000002384185791015625);
            _211 = float3((0.02300000004470348358154296875 * _203) * _143, (0.006000000052154064178466796875 * _203) * _143, (0.085000000894069671630859375 * _203) * _143);
            break;
        }
        _211 = float3(0.0);
        break;
    } while(false);
    float3 _212 = in.in_var_TEXCOORD0 + _211;
    float3 _221 = (((in.in_var_TEXCOORD4.xyz * _212.x) + (in.in_var_TEXCOORD5.xyz * _212.y)) + (in.in_var_TEXCOORD6.xyz * _212.z)) + in.in_var_TEXCOORD7.xyz;
    float4 _227 = float4(_221, 1.0);
    float3 _233 = cross(in.in_var_TEXCOORD5.xyz, in.in_var_TEXCOORD6.xyz);
    out.gl_Position = ObjectData.clip_matrix * _227;
    out.out_var_TEXCOORD0 = in.in_var_TEXCOORD2;
    out.out_var_TEXCOORD1 = float4(in.in_var_TEXCOORD1 * in.in_var_TEXCOORD8.xyz, 1.0);
    out.out_var_TEXCOORD2 = _221;
    out.out_var_TEXCOORD3 = (((_233 * in.in_var_TEXCOORD3.x) + (cross(in.in_var_TEXCOORD6.xyz, in.in_var_TEXCOORD4.xyz) * in.in_var_TEXCOORD3.y)) + (cross(in.in_var_TEXCOORD4.xyz, in.in_var_TEXCOORD5.xyz) * in.in_var_TEXCOORD3.z)) * float(int(sign(dot(in.in_var_TEXCOORD4.xyz, _233))));
    out.out_var_TEXCOORD4 = (Placement.placement * _227).xyz;
    out.out_var_TEXCOORD5 = ObjectData.sun;
    out.out_var_TEXCOORD6 = float2(0.5, 1.0);
    return out;
}

