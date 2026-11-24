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

struct water_vertex_out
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
    float4 out_var_TEXCOORD7 [[user(locn10)]];
    float2 out_var_TEXCOORD10 [[user(locn11)]];
    float out_var_TEXCOORD11 [[user(locn12)]];
    float4 gl_Position [[position]];
};

struct water_vertex_in
{
    float3 in_var_TEXCOORD0 [[attribute(0)]];
    float3 in_var_TEXCOORD1 [[attribute(1)]];
    float2 in_var_TEXCOORD2 [[attribute(2)]];
    float3 in_var_TEXCOORD3 [[attribute(3)]];
};

vertex water_vertex_out water_vertex(water_vertex_in in [[stage_in]], constant type_ObjectData& ObjectData [[buffer(0)]], constant type_FrameData& FrameData [[buffer(1)]])
{
    water_vertex_out out = {};
    float2 _108 = in.in_var_TEXCOORD2;
    float4 _115 = ObjectData.model * float4(in.in_var_TEXCOORD0, 1.0);
    float4 _118 = FrameData.view_projection * _115;
    float3 _122 = in.in_var_TEXCOORD1 * ObjectData.tint_mode.xyz;
    float3 _131 = _115.xyz;
    float4 _244;
    float2 _245;
    float3 _246;
    if (FrameData.conditions.x >= 0.0)
    {
        float4 _241;
        float2 _242;
        float3 _243;
        if (ObjectData.tint_mode.w == (-2.0))
        {
            float _153 = _118.w;
            float4 _160 = _118;
            _160.z = _153 * (0.9951000213623046875 + (0.0047200000844895839691162109375 * fast::clamp((_153 - 1500.0) * 0.00010526315600145608186721801757812, 0.0, 1.0)));
            float _197 = length((ObjectData.model * float4(0.0, 0.0, 0.0, 1.0)).xz - FrameData.eye_ambient.xz);
            float _223 = (smoothstep(2550.0, 4350.0, _197) * (1.0 - smoothstep(8600.0, 12000.0, _197))) * exp2((-length(_131 - FrameData.eye_ambient.xyz)) * (((9.9999997473787516355514526367188e-05 + (0.00033999999868683516979217529296875 * FrameData.conditions.x)) + (0.0007600000244565308094024658203125 * FrameData.conditions.y)) + ((0.000959999975748360157012939453125 * FrameData.conditions.w) * exp2(precise::max(0.0, FrameData.eye_ambient.y - FrameData.weather_place.x) * (-0.098999999463558197021484375)))));
            float2 _229 = _108;
            _229.x = _223;
            _241 = _160;
            _242 = _229;
            _243 = float4(_122 * sqrt(mix(float3(0.36000001430511474609375, 0.439999997615814208984375, 0.569999992847442626953125) + (float3(1.190000057220458984375, 1.03999996185302734375, 0.800000011920928955078125) * fast::clamp(dot(fast::normalize(((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z)), FrameData.sun_texel.xyz), 0.0, 1.0)), float3(0.62000000476837158203125, 0.689999997615814208984375, 0.7599999904632568359375), float3(FrameData.conditions.x))), _223).xyz;
        }
        else
        {
            float4 _240;
            if (ObjectData.tint_mode.w == (-1.0))
            {
                float4 _236 = _118;
                _236.z = _118.w * 0.99997997283935546875;
                _240 = _236;
            }
            else
            {
                float4 _239 = _118;
                _239.z = _118.z * 0.99500000476837158203125;
                _240 = _239;
            }
            _241 = _240;
            _242 = _108;
            _243 = _122;
        }
        _244 = _241;
        _245 = _242;
        _246 = _243;
    }
    else
    {
        _244 = _118;
        _245 = _108;
        _246 = _122;
    }
    float _249 = _115.y;
    float2 _254 = float2(FrameData.eye_ambient.y, _249) - float2(FrameData.weather_place.x);
    float2 _292;
    if (FrameData.conditions.w > 0.00999999977648258209228515625)
    {
        float2 _270 = float2(dot(FrameData.eye_ambient.xz + FrameData.weather_place.yz, float2(3.0, -2.0)), dot(_115.xz + FrameData.weather_place.yz, float2(3.0, -2.0))) * 0.012271846644580364227294921875;
        float2 _278 = float2(FrameData.haze_domain.x);
        _292 = _254 - (((sin((_270 + float2(FrameData.weather_place.w * 0.0306796170771121978759765625)) + _278) * 3.099999904632568359375) + (sin(((_270 * 2.0) - float2(FrameData.weather_place.w * 0.018407769501209259033203125)) - _278) * 1.39999997615814208984375)) * FrameData.conditions.w);
    }
    else
    {
        _292 = _254;
    }
    float3 _331;
    if (ObjectData.tint_mode.w >= 0.5)
    {
        float3 _330;
        if (ObjectData.tint_mode.w == 7.0)
        {
            _330 = float3(_115.x + FrameData.weather_place.y, FrameData.weather_place.w, _115.z + FrameData.weather_place.z);
        }
        else
        {
            _330 = ((ObjectData.normal_x.xyz * in.in_var_TEXCOORD3.x) + (ObjectData.normal_y.xyz * in.in_var_TEXCOORD3.y)) + (ObjectData.normal_z.xyz * in.in_var_TEXCOORD3.z);
        }
        _331 = _330;
    }
    else
    {
        _331 = float3(0.0);
    }
    out.gl_Position = _244;
    out.out_var_TEXCOORD0 = _245;
    out.out_var_TEXCOORD1 = _246;
    out.out_var_TEXCOORD2 = _331;
    out.out_var_TEXCOORD3 = FrameData.eye_ambient.xyz - _131;
    out.out_var_TEXCOORD4 = (FrameData.light_projection * _115).xyz;
    out.out_var_TEXCOORD5 = FrameData.sun_texel;
    out.out_var_TEXCOORD6 = float2(ObjectData.tint_mode.w, FrameData.eye_ambient.w);
    out.out_var_TEXCOORD8 = FrameData.conditions;
    out.out_var_TEXCOORD9 = _292;
    out.out_var_TEXCOORD12 = FrameData.camera_light.xyz;
    out.out_var_TEXCOORD7 = FrameData.bank_projection * _115;
    out.out_var_TEXCOORD10 = (_115.xz + FrameData.floor_phase.xy) * float2(0.833333313465118408203125, -0.833333313465118408203125);
    out.out_var_TEXCOORD11 = fast::clamp(1.0 - (abs(_249 - FrameData.bank_plane.x) * 0.64999997615814208984375), 0.0, 1.0) * FrameData.bank_plane.y;
    return out;
}

