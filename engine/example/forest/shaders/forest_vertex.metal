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

struct forest_vertex_out
{
    float2 out_var_TEXCOORD0 [[user(locn0)]];
    float3 out_var_TEXCOORD1 [[user(locn1)]];
    float3 out_var_TEXCOORD2 [[user(locn2)]];
    float3 out_var_TEXCOORD3 [[user(locn3)]];
    float3 out_var_TEXCOORD4 [[user(locn4)]];
    float4 out_var_TEXCOORD5 [[user(locn5)]];
    float2 out_var_TEXCOORD6 [[user(locn6)]];
    float4 out_var_TEXCOORD8 [[user(locn7)]];
    float2 out_var_TEXCOORD9 [[user(locn8)]];
    float3 out_var_TEXCOORD12 [[user(locn9)]];
    float4 gl_Position [[position]];
};

struct forest_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex forest_vertex_out forest_vertex(forest_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_FrameData& FrameData [[buffer(1)]])
{
    forest_vertex_out out = {};
    float2 _97 = in.in_var_TEXCOORD2;
    float4 _104 = ObjectData.model * float4(in.in_var_TEXCOORD0, 1.0);
    float4 _107 = FrameData.view_projection * _104;
    float3 _111 = in.in_var_TEXCOORD1 * ObjectData.tint_mode.xyz;
    float3 _120 = _104.xyz;
    float4 _233;
    float2 _234;
    float3 _235;
    if (FrameData.conditions.x >= 0.0)
    {
        float4 _230;
        float2 _231;
        float3 _232;
        if (ObjectData.tint_mode.w == (-2.0))
        {
            float _142 = _107.w;
            float4 _149 = _107;
            _149.z = _142 * (0.9951000213623046875 + (0.0047200000844895839691162109375 * fast::clamp((_142 - 1500.0) * 0.00010526315600145608186721801757812, 0.0, 1.0)));
            float _186 = length((ObjectData.model * float4(0.0, 0.0, 0.0, 1.0)).xz - FrameData.eye_ambient.xz);
            float _212 = (smoothstep(2550.0, 4350.0, _186) * (1.0 - smoothstep(8600.0, 12000.0, _186))) * exp2((-length(_120 - FrameData.eye_ambient.xyz)) * (((9.9999997473787516355514526367188e-05 + (0.00033999999868683516979217529296875 * FrameData.conditions.x)) + (0.0007600000244565308094024658203125 * FrameData.conditions.y)) + ((0.000959999975748360157012939453125 * FrameData.conditions.w) * exp2(precise::max(0.0, FrameData.eye_ambient.y - FrameData.weather_place.x) * (-0.098999999463558197021484375)))));
            float2 _218 = _97;
            _218.x = _212;
            _230 = _149;
            _231 = _218;
            _232 = float4(_111 * sqrt(mix(float3(0.36000001430511474609375, 0.439999997615814208984375, 0.569999992847442626953125) + (float3(1.190000057220458984375, 1.03999996185302734375, 0.800000011920928955078125) * fast::clamp(dot(fast::normalize(((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z)), FrameData.sun_texel.xyz), 0.0, 1.0)), float3(0.62000000476837158203125, 0.689999997615814208984375, 0.7599999904632568359375), float3(FrameData.conditions.x))), _212).xyz;
        }
        else
        {
            float4 _229;
            if (ObjectData.tint_mode.w == (-1.0))
            {
                float4 _225 = _107;
                _225.z = _107.w * 0.99997997283935546875;
                _229 = _225;
            }
            else
            {
                float4 _228 = _107;
                _228.z = _107.z * 0.99500000476837158203125;
                _229 = _228;
            }
            _230 = _229;
            _231 = _97;
            _232 = _111;
        }
        _233 = _230;
        _234 = _231;
        _235 = _232;
    }
    else
    {
        _233 = _107;
        _234 = _97;
        _235 = _111;
    }
    float2 _243 = float2(FrameData.eye_ambient.y, _104.y) - float2(FrameData.weather_place.x);
    float2 _281;
    if (FrameData.conditions.w > 0.00999999977648258209228515625)
    {
        float2 _259 = float2(dot(FrameData.eye_ambient.xz + FrameData.weather_place.yz, float2(3.0, -2.0)), dot(_104.xz + FrameData.weather_place.yz, float2(3.0, -2.0))) * 0.012271846644580364227294921875;
        float2 _267 = float2(FrameData.haze_domain.x);
        _281 = _243 - (((sin((_259 + float2(FrameData.weather_place.w * 0.0306796170771121978759765625)) + _267) * 3.099999904632568359375) + (sin(((_259 * 2.0) - float2(FrameData.weather_place.w * 0.018407769501209259033203125)) - _267) * 1.39999997615814208984375)) * FrameData.conditions.w);
    }
    else
    {
        _281 = _243;
    }
    float3 _320;
    if (ObjectData.tint_mode.w >= 0.5)
    {
        float3 _319;
        if (ObjectData.tint_mode.w == 7.0)
        {
            _319 = float3(_104.x + FrameData.weather_place.y, FrameData.weather_place.w, _104.z + FrameData.weather_place.z);
        }
        else
        {
            _319 = ((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z);
        }
        _320 = _319;
    }
    else
    {
        _320 = float3(0.0);
    }
    out.gl_Position = _233;
    out.out_var_TEXCOORD0 = _234;
    out.out_var_TEXCOORD1 = _235;
    out.out_var_TEXCOORD2 = _320;
    out.out_var_TEXCOORD3 = FrameData.eye_ambient.xyz - _120;
    out.out_var_TEXCOORD4 = (FrameData.light_projection * _104).xyz;
    out.out_var_TEXCOORD5 = FrameData.sun_texel;
    out.out_var_TEXCOORD6 = float2(ObjectData.tint_mode.w, FrameData.eye_ambient.w);
    out.out_var_TEXCOORD8 = FrameData.conditions;
    out.out_var_TEXCOORD9 = _281;
    out.out_var_TEXCOORD12 = FrameData.camera_light.xyz;
    return out;
}

