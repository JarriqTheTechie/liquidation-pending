#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct type_ObjectData
{
    float4x4 model;
    float4 normal_x;
    float4 normal_y;
    float4 normal_z;
    float4 tint_mode;
};

struct type_FrameData
{
    float4x4 view_projection;
    float4x4 light_projection;
    float4 eye_ambient;
    float4 sun_texel;
    float4 conditions;
    float4 weather_place;
    float4 floor_phase;
    float4 haze_domain;
    float4x4 bank_projection;
    float4 bank_plane;
    float4 camera_light;
};

struct bank_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float3 out_var_TEXCOORD1 [[user(locn1)]];
    float out_var_TEXCOORD2 [[user(locn2)]];
    float out_var_TEXCOORD3 [[user(locn3)]];
    float4 gl_Position [[position]];
};

struct bank_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex bank_vertex_out bank_vertex(bank_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_FrameData& FrameData [[buffer(1)]])
{
    bank_vertex_out out = {};
    float _126;
    float4 _274;
    float2 _275;
    float3 _276;
    float _277;
    do
    {
        float4 _119 = ObjectData.model * float4(in.in_var_TEXCOORD0, 1.0);
        float4 _122 = FrameData.bank_projection * _119;
        _126 = _119.y - FrameData.bank_plane.x;
        float3 _148 = fast::normalize((((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z)) + float3(0.0, 9.9999999747524270787835121154785e-07, 0.0));
        if (ObjectData.tint_mode.w == (-2.0))
        {
            float3 _156 = FrameData.eye_ambient.xyz;
            float _159 = (2.0 * FrameData.bank_plane.x) - FrameData.eye_ambient.y;
            _156.y = _159;
            float _185 = length((ObjectData.model * float4(0.0, 0.0, 0.0, 1.0)).xz - _156.xz);
            float _210 = (smoothstep(2550.0, 4350.0, _185) * (1.0 - smoothstep(8600.0, 12000.0, _185))) * exp2((-length(_119.xyz - _156)) * (((9.9999997473787516355514526367188e-05 + (0.00033999999868683516979217529296875 * FrameData.conditions.x)) + (0.0007600000244565308094024658203125 * FrameData.conditions.y)) + ((0.000959999975748360157012939453125 * FrameData.conditions.w) * exp2(precise::max(0.0, _159 - FrameData.weather_place.x) * (-0.098999999463558197021484375)))));
            float _215 = _122.w;
            float4 _222 = _122;
            _222.z = _215 * (0.9951000213623046875 + (0.0047200000844895839691162109375 * fast::clamp((_215 - 1500.0) * 0.00010526315600145608186721801757812, 0.0, 1.0)));
            _274 = _222;
            _275 = in.in_var_TEXCOORD2;
            _276 = float4((in.in_var_TEXCOORD1 * ObjectData.tint_mode.xyz) * sqrt(mix(float3(0.36000001430511474609375, 0.439999997615814208984375, 0.569999992847442626953125) + (float3(1.190000057220458984375, 1.03999996185302734375, 0.800000011920928955078125) * fast::clamp(dot(_148, FrameData.sun_texel.xyz), 0.0, 1.0)), float3(0.62000000476837158203125, 0.689999997615814208984375, 0.7599999904632568359375), float3(FrameData.conditions.x))), _210).xyz;
            _277 = _210;
            break;
        }
        float4 _226 = _122;
        _226.z = _122.z * 0.99500000476837158203125;
        float3 _238 = mix(float3(0.63999998569488525390625, 0.680000007152557373046875, 0.699999988079071044921875) + float3(0.300000011920928955078125 * fast::clamp(dot(_148, FrameData.sun_texel.xyz), 0.0, 1.0)), float3(0.699999988079071044921875, 0.7400000095367431640625, 0.75), float3(FrameData.conditions.x));
        float3 _253;
        if (ObjectData.tint_mode.w == 10.0)
        {
            _253 = (in.in_var_TEXCOORD1.xyy * ObjectData.tint_mode.xyz) * _238;
        }
        else
        {
            _253 = (in.in_var_TEXCOORD1 * ObjectData.tint_mode.xyz) * select(_238, float3(1.0), bool3(ObjectData.tint_mode.w < 0.5));
        }
        bool _258;
        if (ObjectData.tint_mode.w != 6.0)
        {
            _258 = ObjectData.tint_mode.w == 9.0;
        }
        else
        {
            _258 = true;
        }
        float2 _272;
        float3 _273;
        if (_258)
        {
            _272 = (_119.xz + FrameData.floor_phase.xy) * float2(0.833333313465118408203125, -0.833333313465118408203125);
            _273 = _238 * mix(float3(0.4600000083446502685546875, 0.4099999964237213134765625, 0.3300000131130218505859375), float3(0.2899999916553497314453125, 0.4099999964237213134765625, 0.2599999904632568359375), float3(in.in_var_TEXCOORD2.y));
        }
        else
        {
            _272 = in.in_var_TEXCOORD2;
            _273 = _253;
        }
        _274 = _226;
        _275 = _272;
        _276 = _273;
        _277 = -1.0;
        break;
    } while(false);
    out.gl_Position = _274;
    out.out_var_TEXCOORD0 = _275;
    out.out_var_TEXCOORD1 = _276;
    out.out_var_TEXCOORD2 = _126;
    out.out_var_TEXCOORD3 = _277;
    return out;
}

